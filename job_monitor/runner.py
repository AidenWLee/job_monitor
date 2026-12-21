from __future__ import annotations

import argparse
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
from .models import RawJob
from .obsidian_exporter import export_obsidian_triage_note


def cmd_daily(cfg: MonitorConfig) -> None:
    now_kst = datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")

    raw_jobs: list[RawJob] = []
    raw_jobs.extend(collect_from_mail_queue(cfg.mail_queue_path, cfg.mail_queue_url, cfg.mail_queue_github_token))

    if cfg.naver_imap_enabled:
        raw_jobs.extend(
            collect_naver_imap(
                cfg.naver_account,
                cfg.naver_app_password,
                cfg.naver_imap_host,
                cfg.naver_imap_port,
                cfg.naver_folders,
            )
        )
    if cfg.gmail_direct_enabled:
        raw_jobs.extend(
            collect_gmail_jobs(
                cfg.gmail_account,
                cfg.gmail_client_id,
                cfg.gmail_client_secret,
                cfg.gmail_refresh_token,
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

    known_by_url = {j.url.strip(): j for j in existing_jobs if j.url.strip()}
    known_by_title = {j.title.strip().lower(): j for j in existing_jobs if j.title.strip()}

    analyzed = []
    skipped = 0
    for raw in raw_jobs:
        cached = known_by_url.get(raw.url.strip()) or known_by_title.get(raw.title.strip().lower())
        if cached is not None:
            skipped += 1
            analyzed.append(cached)
            continue
        item = analyze_job_with_gemini(
            raw,
            api_key=cfg.gemini_api_key,
            model_name=cfg.gemini_model,
            today_str=today_str,
        )
        if cfg.verify_links and item.url:
            res = verify_job_link(item.url)
            item.url = res.final_url
            item.link_verified = res.verified
            item.link_status_note = res.note
            if res.appears_closed:
                item.is_expired = True
        analyzed.append(item)
    if skipped:
        print(f"[runner] 기존 분석 캐시 재사용 {skipped}건 / 신규 분석 {len(analyzed) - skipped}건")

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

    html_path = build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(f"[수집 완료] 원시 {len(raw_jobs)}건 -> 활성 {stats['active_total']}건 (오늘 신규 {stats['new_today']}건)")
    print(f"[대시보드 갱신] {html_path}")

    if cfg.export_obsidian:
        note_path = export_obsidian_triage_note(cfg.obsidian_job_dir, active_jobs, updated_ledger, now_kst)
        print(f"[Obsidian 1차판정 저장] {note_path}")


def cmd_demo(cfg: MonitorConfig) -> None:
    """API 키 없이도 대시보드 UI와 필터·상태 관리 동작을 확인할 수 있는 데모 데이터를 생성한다."""
    now_kst = datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")
    d_plus_5 = (now_kst + timedelta(days=5)).strftime("%Y-%m-%d")
    d_plus_14 = (now_kst + timedelta(days=14)).strftime("%Y-%m-%d")

    samples = [
        RawJob(
            source_channel="사람인",
            title="연구기획 및 국책과제 전략 담당 (경력 7~12년)",
            company="(주)인바디",
            url="https://www.saramin.co.kr/",
            location="서울 강남구",
            employment_type="정규직",
            experience_req="경력 7년 이상",
            deadline=d_plus_5,
            raw_text="중장기 R&D 전략 수립, 국가연구개발사업 전주기 관리, 오픈이노베이션 운영.",
        ),
        RawJob(
            source_channel="네이버메일(C. Job&Headhunt)",
            title="[포지션 제안] 글로벌 바이오 R&D 전략·사업개발(BD) 팀장급",
            company="",
            url="https://www.wanted.co.kr/",
            location="성남 분당구 판교",
            employment_type="정규직",
            experience_req="경력 8~12년",
            deadline=d_plus_14,
            raw_text="판교 소재 코스닥 상장 바이오텍, 연구개발 전략 및 라이선스 인/아웃 BD 총괄.",
            is_headhunter=True,
            headhunter_firm="바이오전문 서치펌",
        ),
        RawJob(
            source_channel="잡알리오",
            title="국제학술교류 및 연구지원 사업운영 (계약직)",
            company="한국과학기술지원재단(예시)",
            url="https://job.alio.go.kr/",
            location="서울 강남구 역삼동",
            employment_type="계약직",
            experience_req="경력 5년 이상",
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
    html_path = build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(f"[데모 빌드 완료] {html_path} ({len(active_jobs)}건)")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="개인 맞춤형 채용 모니터링 · 관리보드")
    parser.add_argument("command", choices=["daily", "demo"], help="실행 모드")
    args = parser.parse_args()

    cfg = MonitorConfig.from_env()
    if args.command == "daily":
        cmd_daily(cfg)
    elif args.command == "demo":
        cmd_demo(cfg)


if __name__ == "__main__":
    main()
