from __future__ import annotations

import json
import re
from pathlib import Path

import requests

from ..models import RawJob
from ..security import sanitize_external_text

URL_RE = re.compile(r"https?://[^\s\)\]><']+")
HEADHUNT_HINTS = ("헤드헌", "서치펌", "포지션 제안", "스카웃", "headhunt", "job&headhunt", "인크루트 스마트매칭", "incruit")


def _extract_first_url(text: str) -> str:
    match = URL_RE.search(text or "")
    return match.group(0).rstrip(".,;") if match else ""


def _parse_queue_payload(payload: dict) -> list[RawJob]:
    jobs: list[RawJob] = []
    for item in payload.get("jobs", []):
        subject = sanitize_external_text(item.get("subject", ""))
        summary = sanitize_external_text(item.get("summary_ko", ""))
        sender = sanitize_external_text(item.get("sender_name", "") or item.get("sender_email", ""))
        folder = item.get("folder", "")
        provider = item.get("provider", "Mail")
        hay = f"{subject} {summary} {sender} {folder}".lower()

        is_hh = any(k in hay for k in HEADHUNT_HINTS)
        url = item.get("url") or _extract_first_url(f"{summary} {subject}")

        jobs.append(
            RawJob(
                source_channel=f"메일({provider})",
                title=subject or "제목 없음",
                company="" if is_hh else sender,
                url=url,
                posted_date=item.get("date", ""),
                raw_text=f"발신: {sender} | 폴더: {folder} | 제목: {subject} | 요약: {summary}",
                is_headhunter=is_hh,
                headhunter_firm=sender if is_hh else "",
            )
        )
    return jobs


def collect_from_mail_queue(
    local_path: str = "",
    remote_url: str = "",
    github_token: str = "",
) -> list[RawJob]:
    """hermes_mail_tracker가 생성한 docs/job_queue.json을 읽기 전용으로 수집한다."""
    if local_path:
        p = Path(local_path)
        if p.exists():
            try:
                payload = json.loads(p.read_text(encoding="utf-8"))
                return _parse_queue_payload(payload)
            except Exception as exc:
                print(f"[mail_queue] 로컬 파일 읽기 실패: {exc}")

    if remote_url:
        headers = {"Accept": "application/vnd.github.v3.raw"}
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"
        try:
            resp = requests.get(remote_url, headers=headers, timeout=15)
            resp.raise_for_status()
            return _parse_queue_payload(resp.json())
        except Exception as exc:
            print(f"[mail_queue] 원격 URL 읽기 실패: {exc}")

    return []
