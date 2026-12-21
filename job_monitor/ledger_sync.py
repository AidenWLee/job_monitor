from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .config import KST
from .models import JobItem, LedgerEntry

DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def is_deadline_expired(deadline: str, today_str: str) -> bool:
    """마감일(YYYY-MM-DD)이 오늘(KST)보다 이전이면 마감으로 판정한다."""
    m = DATE_RE.match((deadline or "").strip())
    if not m:
        return False
    return deadline.strip() < today_str


def load_jobs(path: Path) -> list[JobItem]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [JobItem.from_dict(x) for x in raw.get("jobs", [])]


def load_ledger(path: Path) -> dict[str, LedgerEntry]:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, LedgerEntry] = {}
    for k, v in raw.get("entries", {}).items():
        out[k] = LedgerEntry.from_dict(v)
    return out


def save_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def merge_and_sync(
    existing_jobs: list[JobItem],
    incoming_jobs: list[JobItem],
    ledger: dict[str, LedgerEntry],
    today_str: str | None = None,
) -> tuple[list[JobItem], dict[str, LedgerEntry], dict[str, int]]:
    """
    1) 동일 공고(fingerprint 기준) 1건으로 통합(복수 채널·링크 보존)
    2) 전일 '오늘 신규' 공고는 일반 목록으로 자동 강등(is_new_today = first_seen_date == today_str)
    3) 마감 기한 경과 또는 원문 마감 감지 공고는 자동으로 '마감' 처리해 활성 목록에서 제외
    4) 관리대장에서 '패스' 또는 '마감' 처리된 공고는 재등장 차단(동일 기관의 다른 포지션은 유지)
    """
    today_kst = today_str or datetime.now(KST).strftime("%Y-%m-%d")
    by_fp: dict[str, JobItem] = {}

    # 1. 기존 공고 로드 및 '오늘 신규' 태그 자동 강등
    for job in existing_jobs:
        job.is_new_today = (job.first_seen_date == today_kst)
        by_fp[job.fingerprint] = job

    # 2. 신규 수집 공고 병합
    new_count = 0
    merged_dup_count = 0
    for inc in incoming_jobs:
        fp = inc.fingerprint
        if fp in by_fp:
            merged_dup_count += 1
            cur = by_fp[fp]
            cur.last_seen_date = today_kst
            for ch in inc.channels:
                if ch and ch not in cur.channels:
                    cur.channels.append(ch)
            if inc.url and inc.url != cur.url and inc.url not in cur.extra_urls:
                cur.extra_urls.append(inc.url)
            if inc.is_headhunter and not cur.is_headhunter:
                cur.is_headhunter = True
                cur.headhunter_firm = inc.headhunter_firm or cur.headhunter_firm
                if inc.inferred_client:
                    cur.inferred_client = inc.inferred_client
                    cur.inferred_evidence = inc.inferred_evidence
            if inc.fit_score > cur.fit_score:
                cur.fit_score = inc.fit_score
                cur.fit_tier = inc.fit_tier
        else:
            inc.first_seen_date = inc.first_seen_date or today_kst
            inc.last_seen_date = today_kst
            inc.is_new_today = (inc.first_seen_date == today_kst)
            by_fp[fp] = inc
            new_count += 1

    # 3. 마감 자동 처리 및 패스/마감 필터링
    active_jobs: list[JobItem] = []
    expired_count = 0
    suppressed_count = 0

    for fp, job in by_fp.items():
        entry = ledger.get(job.id) or ledger.get(fp)
        expired = job.is_expired or is_deadline_expired(job.deadline, today_kst)

        if expired:
            job.is_expired = True
            expired_count += 1
            if entry is None:
                ledger[job.id] = LedgerEntry(
                    job_id=job.id,
                    fingerprint=fp,
                    company=job.company,
                    title=job.title,
                    status="마감",
                    status_updated_at=today_kst,
                )
            elif entry.status not in {"지원완료", "마감"}:
                entry.status = "마감"
                entry.status_updated_at = today_kst
            # 지원완료 공고는 이력 추적을 위해 유지, 그 외 마감 공고는 목록에서 제외
            if entry and entry.status == "지원완료":
                active_jobs.append(job)
            continue

        # 패스·마감 처리된 공고는 재등장 차단 (동일 기관의 다른 포지션은 fingerprint가 다르므로 유지됨)
        if entry and entry.status in {"패스", "마감"}:
            suppressed_count += 1
            continue

        active_jobs.append(job)

    # 기본 정렬: 적합도 점수 내림차순 -> 오늘 신규 우선
    active_jobs.sort(key=lambda j: (j.fit_score, 1 if j.is_new_today else 0), reverse=True)

    stats = {
        "active_total": len(active_jobs),
        "new_today": sum(1 for j in active_jobs if j.is_new_today),
        "new_discovered": new_count,
        "merged_duplicates": merged_dup_count,
        "auto_expired": expired_count,
        "suppressed_passed_or_closed": suppressed_count,
    }
    return active_jobs, ledger, stats
