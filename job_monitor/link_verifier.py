from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

import requests
from .page_parser import parse_job_html

CLOSED_MARKERS = (
    "마감된 공고",
    "종료된 채용",
    "접수가 마감",
    "no longer accepting applications",
    "this job is closed",
    "삭제된 공고",
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8",
}


@dataclass
class LinkCheckResult:
    final_url: str
    verified: bool
    appears_closed: bool
    note: str
    page_text: str = ""
    company_clues_text: str = ""
    detected_deadline: str = ""


def verify_job_link(url: str, timeout: int = 10, today_str: str | None = None) -> LinkCheckResult:
    """트래킹 URL 리다이렉트를 추적하고, 원문 페이지 접속 가능 여부와 마감 문구를 확인한다."""
    raw = (url or "").strip()
    if not raw or not raw.startswith(("http://", "https://")):
        return LinkCheckResult(raw, False, False, "유효한 URL 없음")

    parsed = urlparse(raw)
    if not parsed.netloc:
        return LinkCheckResult(raw, False, False, "도메인 누락")

    try:
        resp = requests.get(raw, headers=HEADERS, timeout=timeout, allow_redirects=True)
        final_url = resp.url or raw
        if resp.status_code == 404 or resp.status_code == 410:
            return LinkCheckResult(final_url, False, True, f"HTTP {resp.status_code} (삭제/마감)")
        if resp.status_code >= 400:
            # 로그인 벽(LinkedIn 등 403/999)은 링크 자체는 보존하되 미검증 표기
            return LinkCheckResult(final_url, False, False, f"접근 제한(HTTP {resp.status_code})")

        resp.encoding = resp.apparent_encoding or resp.encoding or "utf-8"
        parsed_page = parse_job_html(resp.text or "", today_str=today_str)
        return LinkCheckResult(
            final_url,
            True,
            bool(parsed_page["appears_closed"]),
            parsed_page["reason"],
            page_text=parsed_page["page_text"],
            company_clues_text=parsed_page["company_clues_text"],
            detected_deadline=parsed_page["detected_deadline"],
        )
    except requests.RequestException as exc:
        return LinkCheckResult(raw, False, False, f"연결 확인 실패({exc.__class__.__name__})")
