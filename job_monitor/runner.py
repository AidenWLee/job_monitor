from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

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
from .collectors.direct_board_collector import collect_direct_board_jobs
from .config import KST, MonitorConfig
from .dashboard_builder import build_dashboard
from .gemini_analyzer import analyze_job_with_gemini
from .ledger_sync import load_jobs, load_ledger, merge_and_sync, save_json_atomic
from .link_verifier import classify_link_type, verify_job_link
from .models import JobItem, RawJob, make_fingerprint
from .obsidian_exporter import export_obsidian_triage_note


def _process_research_queue(cfg: MonitorConfig) -> int:
    """'조사 대기' 상태(data/research_queue.json)에 쌓인 기관들을 다음 실행 때 자동 조사한다."""
    queue_path = cfg.data_dir / "research_queue.json"
    if not queue_path.exists():
        return 0
    try:
        payload = json.loads(queue_path.read_text(encoding="utf-8"))
        pending = payload.get("pending", [])
    except Exception:
        return 0
    if not pending:
        return 0

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from scripts.research_company import research_and_save_company

    remaining = []
    processed = 0
    for item in pending:
        cname = (item.get("company_name") or "").strip()
        ptitle = (item.get("position_title") or "").strip()
        if not cname:
            continue
        try:
            research_and_save_company(cfg, cname, ptitle)
            processed += 1
        except Exception as exc:
            item["last_error"] = exc.__class__.__name__
            remaining.append(item)

    save_json_atomic(
        queue_path,
        {
            "updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
            "pending": remaining,
        },
    )
    if processed:
        print(f"[research_queue] 조사 대기 기관 {processed}건 처리 완료 (잔여 {len(remaining)}건)")
    return processed


def run_daily(cfg: MonitorConfig, force_reanalyze: bool = False) -> None:
    now_kst = datetime.now(KST)
    today_str = now_kst.strftime("%Y-%m-%d")

    raw_jobs: list[RawJob] = []
    failed_channels: list[str] = []

    def _safe_collect(name: str, fn) -> None:
        try:
            items = fn()
            raw_jobs.extend(items)
        except Exception as exc:
            failed_channels.append(f"{name}({exc.__class__.__name__})")

    _safe_collect(
        "메일큐",
        lambda: collect_from_mail_queue(
            local_path=cfg.mail_queue_path,
            remote_url=cfg.mail_queue_url,
            github_token=cfg.mail_queue_github_token,
        ),
    )
    if cfg.naver_imap_enabled or (cfg.naver_account and cfg.naver_app_password):
        _safe_collect(
            "네이버메일",
            lambda: collect_naver_imap(
                account=cfg.naver_account,
                app_password=cfg.naver_app_password,
                host=cfg.naver_imap_host,
                port=cfg.naver_imap_port,
            ),
        )
    if cfg.gmail_direct_enabled or (cfg.gmail_client_id and cfg.gmail_client_secret and cfg.gmail_refresh_token):
        _safe_collect(
            "Gmail",
            lambda: collect_gmail_jobs(
                account=cfg.gmail_account,
                client_id=cfg.gmail_client_id,
                client_secret=cfg.gmail_client_secret,
                refresh_token=cfg.gmail_refresh_token,
            ),
        )
    if cfg.wanted_enabled:
        _safe_collect("원티드", collect_wanted_jobs)
    if cfg.saramin_api_key:
        _safe_collect("사람인", lambda: collect_saramin_jobs(cfg.saramin_api_key))
    if cfg.jobalio_enabled:
        _safe_collect("잡알리오", collect_jobalio_jobs)
    _safe_collect("공개게시판직접조회", collect_direct_board_jobs)
    _safe_collect(
        "채용사이트검색",
        lambda: collect_site_search_jobs(cfg.serper_api_key, cfg.google_cse_api_key, cfg.google_cse_cx),
    )

    jobs_path = cfg.data_dir / "jobs.json"
    ledger_path = cfg.data_dir / "ledger.json"
    existing_jobs = load_jobs(jobs_path)
    ledger = load_ledger(ledger_path)

    # 기존 캐시 중 v3 100점 세부점수(score_role 등)가 채워진 항목만 재사용
    known_by_url = {
        j.url.strip(): j
        for j in existing_jobs
        if j.url.strip() and not force_reanalyze and (j.score_role > 0 or j.qualification_met != "미확인")
    }
    known_by_title = {
        j.title.strip().lower(): j
        for j in existing_jobs
        if j.title.strip() and not force_reanalyze and (j.score_role > 0 or j.qualification_met != "미확인")
    }

    analyzed: list[JobItem] = []
    skipped = 0
    expired_early = 0
    blocked_count = 0

    for raw in raw_jobs:
        cached = known_by_url.get(raw.url.strip()) or known_by_title.get(raw.title.strip().lower())
        if cached is not None:
            if cfg.verify_links and cached.url:
                res = verify_job_link(cached.url, today_str=today_str)
                cached.link_type = res.link_type
                cached.link_blocked = res.is_blocked
                if res.is_blocked:
                    cached.link_status_note = "차단"
                    blocked_count += 1
                if res.appears_closed:
                    cached.is_expired = True
                    expired_early += 1
            skipped += 1
            analyzed.append(cached)
            continue

        page_text = ""
        company_clues_text = ""
        link_verified = False
        link_blocked = False
        link_type = classify_link_type(raw.url)
        link_note = "링크 없음" if link_type == "없음" else ""

        if cfg.verify_links and raw.url:
            res = verify_job_link(raw.url, today_str=today_str)
            raw.url = res.final_url
            link_verified = res.verified
            link_blocked = res.is_blocked
            link_type = res.link_type
            link_note = "차단" if res.is_blocked else res.note
            page_text = res.page_text
            company_clues_text = res.company_clues_text
            if res.is_blocked:
                blocked_count += 1
            if res.detected_deadline and not raw.deadline:
                raw.deadline = res.detected_deadline
            if res.appears_closed:
                expired_early += 1
                fp = make_fingerprint(raw.company or "미확인", raw.title, raw.url)
                analyzed.append(
                    JobItem(
                        id=f"job_{fp}",
                        fingerprint=fp,
                        company=raw.company or "미확인",
                        title=raw.title,
                        url=raw.url,
                        channels=[raw.source_channel],
                        deadline=res.detected_deadline or raw.deadline or "마감",
                        first_seen_date=today_str,
                        last_seen_date=today_str,
                        link_type=link_type,
                        link_verified=link_verified,
                        link_blocked=link_blocked,
                        link_status_note=link_note,
                        is_expired=True,
                    )
                )
                continue

        item = analyze_job_with_gemini(
            raw,
            api_key=cfg.gemini_api_key,
            model_name=cfg.gemini_model,
            today_str=today_str,
            page_text=page_text,
            company_clues_text=company_clues_text,
        )
        item.link_type = link_type
        item.link_verified = link_verified
        item.link_blocked = link_blocked
        item.link_status_note = link_note
        analyzed.append(item)

    if skipped or expired_early or blocked_count:
        print(
            f"[runner] 캐시 재사용 {skipped}건 / 신규 분석 {len(analyzed) - skipped - expired_early}건 / "
            f"원문 마감 제외 {expired_early}건 / 차단 {blocked_count}건"
        )

    # '조사 대기' 기관 큐 자동 처리
    _process_research_queue(cfg)

    active_jobs, updated_ledger, stats = merge_and_sync(existing_jobs, analyzed, ledger, today_str=today_str)

    run_status = "성공" if not failed_channels else "일부 실패"
    updated_label = now_kst.strftime("%Y-%m-%d %H:%M KST")
    save_json_atomic(
        jobs_path,
        {
            "updated_at_kst": updated_label,
            "run_status": run_status,
            "failed_channels": failed_channels,
            "blocked_count": blocked_count,
            "stats": stats,
            "jobs": [j.to_dict() for j in active_jobs],
        },
    )
    save_json_atomic(
        ledger_path,
        {"updated_at_kst": updated_label, "entries": {k: v.to_dict() for k, v in updated_ledger.items()}},
    )

    index_path = build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(
        f"[수집 완료] 상태={run_status} | 원시 {len(raw_jobs)}건 -> 활성 {stats.get('active_total', len(active_jobs))}건 "
        f"(오늘 신규 {stats.get('new_today', 0)}건, 마감 제외 {stats.get('auto_expired', 0)}건)"
    )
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
            source_channel="검색(unjobs)",
            company="국제과학기구(샘플)",
            title="Program Manager, Research Grants (Seoul)",
            url="https://unjobs.org/vacancies/sample-12345",
            location="서울",
            employment_type="정규직",
            experience_req="경력 8년 이상",
            deadline=d_plus_14,
            raw_text="국제 학술 연구비 심사 및 파트너십 관리.",
        ),
        RawJob(
            source_channel="메일(Naver)",
            company="",
            title="[포지션 제안] 글로벌 바이오텍 Medical Affairs / R&D BD 리드",
            url="https://example.org/jobs/bio-bd",
            location="서울 서초구 양재동",
            employment_type="정규직",
            experience_req="경력 10년 내외",
            deadline="상시채용",
            raw_text="서초구 양재동 본사, 코스닥 상장 바이오텍, 매출 800억 규모, 임직원 180명.",
            is_headhunter=True,
            headhunter_firm="샘플서치펌",
        ),
    ]

    analyzed = []
    for r in samples:
        item = analyze_job_with_gemini(r, api_key="", today_str=today_str)
        item.link_type = classify_link_type(r.url)
        analyzed.append(item)
    active_jobs, updated_ledger, stats = merge_and_sync([], analyzed, {}, today_str=today_str)
    updated_label = now_kst.strftime("%Y-%m-%d %H:%M KST")

    save_json_atomic(
        cfg.data_dir / "jobs.json",
        {
            "updated_at_kst": updated_label,
            "run_status": "성공",
            "failed_channels": [],
            "blocked_count": 0,
            "stats": stats,
            "jobs": [j.to_dict() for j in active_jobs],
        },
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
