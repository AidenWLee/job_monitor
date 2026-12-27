from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv() -> None:
        pass

from .collectors.gmail_collector import collect_gmail_jobs
from .collectors.jobalio_collector import collect_jobalio_jobs
from .collectors.mail_queue_collector import collect_from_mail_queue
from .collectors.naver_imap_collector import collect_naver_imap
from .collectors.saramin_collector import collect_saramin_jobs
from .collectors.search_collector import collect_site_search_jobs
from .collectors.wanted_collector import collect_wanted_jobs
from .config import KST, MonitorConfig
from .dashboard_builder import build_dashboard
from .gemini_analyzer import analyze_job_with_gemini
from .ledger_sync import load_jobs, load_ledger, merge_and_sync, save_json_atomic
from .link_verifier import verify_job_link
from .models import RawJob, make_fingerprint
from .obsidian_exporter import export_obsidian_triage_note


def run_daily(cfg: MonitorConfig, force_reanalyze: bool = False) -> None:
    now_kst = datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")

    raw_jobs: list[RawJob] = []
    raw_jobs.extend(
        collect_from_mail_queue(
            local_path=cfg.mail_queue_path,
            remote_url=cfg.mail_queue_url,
            github_token=cfg.mail_queue_github_token,
        )
    )
    if cfg.naver_imap_enabled:
        raw_jobs.extend(
            collect_naver_imap(
                account=cfg.naver_account,
                app_password=cfg.naver_app_password,
                host=cfg.naver_imap_host,
                port=cfg.naver_imap_port,
            )
        )
    if cfg.gmail_direct_enabled:
        raw_jobs.extend(
            collect_gmail_jobs(
                account=cfg.gmail_account,
                client_id=cfg.gmail_client_id,
                client_secret=cfg.gmail_client_secret,
                refresh_token=cfg.gmail_refresh_token,
            )
        )
    if cfg.wanted_enabled:
        raw_jobs.extend(collect_wanted_jobs())
    if cfg.saramin_api_key:
        raw_jobs.extend(collect_saramin_jobs(cfg.saramin_api_key))
    if cfg.jobalio_enabled:
        raw_jobs.extend(collect_jobalio_jobs())
    raw_jobs.extend(
        collect_site_search_jobs(cfg.serper_api_key, cfg.google_cse_api_key, cfg.google_cse_cx)
    )

    jobs_path = cfg.data_dir / "jobs.json"
    ledger_path = cfg.data_dir / "ledger.json"
    existing_jobs = load_jobs(jobs_path)
    ledger = load_ledger(ledger_path)

    # 기존 캐시 중 v2 메타(estimated_salary_10y 등)가 채워진 항목만 재사용
    known_by_url = {
        j.url.strip(): j
        for j in existing_jobs
        if j.url.strip() and not force_reanalyze and j.salary_confidence != "MISSING"
    }
    known_by_title = {
        j.title.strip().lower(): j
        for j in existing_jobs
        if j.title.strip() and not force_reanalyze and j.salary_confidence != "MISSING"
    }

    analyzed = []
    skipped = 0
    expired_early = 0
    for raw in raw_jobs:
        cached = known_by_url.get(raw.url.strip()) or known_by_title.get(raw.title.strip().lower())
        if cached is not None:
            # 캐시된 공고도 링크 마감 여부만 가볍게 재확인
            if cfg.verify_links and cached.url:
                res = verify_job_link(cached.url, today_str=today_str)
                if res.appears_closed:
                    cached.is_expired = True
                    expired_early += 1
            skipped += 1
            analyzed.append(cached)
            continue

        # 1단계: 원문 페이지 먼저 열어서 마감 여부 + 본문 + 하단 기업정보 단서 추출
        page_text = ""
        company_clues_text = ""
        link_verified = False
        link_note = ""
        if cfg.verify_links and raw.url:
            res = verify_job_link(raw.url, today_str=today_str)
            raw.url = res.final_url
            link_verified = res.verified
            link_note = res.note
            page_text = res.page_text
            company_clues_text = res.company_clues_text
            if res.detected_deadline and not raw.deadline:
                raw.deadline = res.detected_deadline
            if res.appears_closed:
                expired_early += 1
                fp = make_fingerprint(raw.company or "미확인", raw.title, raw.url)
                from .models import JobItem
                analyzed.append(
                    JobItem(
                        id=f"job_{fp}",
                        fingerprint=fp,
                        company=raw.company or "기업명 미확인",
                        title=raw.title,
                        url=raw.url,
                        channels=[raw.source_channel],
                        deadline=res.detected_deadline or raw.deadline or "마감",
                        first_seen_date=today_str,
                        last_seen_date=today_str,
                        link_verified=link_verified,
                        link_status_note=link_note,
                        is_expired=True,
                    )
                )
                continue

        # 2단계: 원문 본문 + 하단 기업단서를 통째로 Gemini에 전달해 정밀 분석
        item = analyze_job_with_gemini(
            raw,
            api_key=cfg.gemini_api_key,
            model_name=cfg.gemini_model,
            today_str=today_str,
            page_text=page_text,
            company_clues_text=company_clues_text,
        )
        item.link_verified = link_verified
        item.link_status_note = link_note
        analyzed.append(item)

    if skipped or expired_early:
        print(
            f"[runner] 캐시 재사용 {skipped}건 / 신규 분석 {len(analyzed) - skipped - expired_early}건 / 원문 마감 자동제외 {expired_early}건"
        )

    active_jobs, updated_ledger, stats = merge_and_sync(existing_jobs, analyzed, ledger, today_str=today_str)

    updated_label = now_kst.strftime("%Y-%m-%d %H:%M KST")
    save_json_atomic(
        jobs_path,
        {"updated_at_kst": updated_label, "stats": stats, "jobs": [j.to_dict() for j in active_jobs]},
    )
    save_json_atomic(
        ledger_path,
        {"updated_at_kst": updated_label, "entries": {k: v.to_dict() for k, v in updated_ledger.items()}},
    )

    index_path = build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(f"[수집 완료] 원시 {len(raw_jobs)}건 -> 활성 {stats.get('active_total', len(active_jobs))}건 (오늘 신규 {stats.get('new_today', 0)}건, 마감 제외 {stats.get('auto_expired', 0)}건)")
    print(f"[대시보드 갱신] {index_path}")

    if cfg.export_obsidian:
        note_path = export_obsidian_triage_note(active_jobs, cfg.obsidian_job_dir, today_str)
        print(f"[옵시디언 내보내기] {note_path}")


def run_demo(cfg: MonitorConfig) -> None:
    """외부 API 키 없이도 대시보드 UI와 상태 저장 로직을 즉시 검증할 수 있는 샘플 데이터를 생성한다."""
    now_kst = datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")
    d_plus_5 = (now_kst + timedelta(days=5)).strftime("%Y-%m-%d")
    d_plus_14 = (now_kst + timedelta(days=14)).strftime("%Y-%m-%d")

    samples = [
        RawJob(
            source_channel="메일(Gmail)",
            company="한국과학연구재단(샘플)",
            title="연구기획 및 R&D 전략기획 팀장급 (경력 10년 이상)",
            url="https://example.org/jobs/rnd-strategy",
            location="서울 강남구 역삼동",
            employment_type="정규직",
            experience_req="경력 8~12년",
            deadline=d_plus_5,
            raw_text="기초과학 연구지원 사업 기획, 심사위원회·이사회 운영, 연봉 8,500만~1억원.",
        ),
        RawJob(
            source_channel="메일(Naver-C. Job&Headhunt)",
            company="",
            title="[포지션 제안] 글로벌 바이오텍 Medical Affairs / R&D BD 리드",
            url="https://example.org/jobs/bio-bd",
            location="서울 서초구 양재동",
            employment_type="정규직",
            experience_req="경력 10년 내외",
            deadline="상시채용",
            raw_text="서초구 양재동 본사, 코스닥 상장 바이오텍, 매출 800억 규모, 임직원 180명, 신약 파이프라인 BD 및 학술자문위원회 운영.",
            is_headhunter=True,
            headhunter_firm="샘플서치펌",
        ),
        RawJob(
            source_channel="원티드",
            company="샘플바이오재단",
            title="국제 학술 컨퍼런스 및 연구지원 프로그램 매니저 (계약직)",
            url="https://example.org/jobs/conference-pm",
            location="서울 송파구",
            employment_type="계약직(1년)",
            experience_req="경력 7년 이상",
            deadline=d_plus_14,
            raw_text="해외 석학 초청 포럼 기획, 연구비 심사 및 협약 관리.",
        ),
    ]

    analyzed = [analyze_job_with_gemini(r, api_key="", today_str=today_str) for r in samples]
    active_jobs, updated_ledger, stats = merge_and_sync([], analyzed, {}, today_str=today_str)
    updated_label = now_kst.strftime("%Y-%m-%d %H:%M KST")

    save_json_atomic(
        cfg.data_dir / "jobs.json",
        {"updated_at_kst": updated_label, "stats": stats, "jobs": [j.to_dict() for j in active_jobs]},
    )
    save_json_atomic(
        cfg.data_dir / "ledger.json",
        {"updated_at_kst": updated_label, "entries": {k: v.to_dict() for k, v in updated_ledger.items()}},
    )
    index_path = build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(f"[데모 생성 완료] {index_path} (샘플 {len(active_jobs)}건)")


def main(argv: list[str] | None = None) -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="개인 맞춤형 채용 공고 자동 수집·분류 파이프라인")
    parser.add_argument("command", choices=["daily", "demo", "build-ui"], help="실행 모드")
    parser.add_argument("--force-reanalyze", action="store_true", help="기존 캐시를 무시하고 전체 공고 원문을 다시 분석")
    args = parser.parse_args(argv)

    cfg = MonitorConfig.from_env()
    if args.command == "daily":
        run_daily(cfg, force_reanalyze=args.force_reanalyze)
    elif args.command == "demo":
        run_demo(cfg)
    elif args.command == "build-ui":
        index_path = build_dashboard(cfg.data_dir, cfg.docs_dir)
        print(f"[대시보드 재생성] {index_path}")


if __name__ == "__main__":
    main(sys.argv[1:])
