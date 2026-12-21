from __future__ import annotations

from datetime import datetime

import requests

from ..config import KST, SITE_SEARCH_QUERIES
from ..models import RawJob


def _search_serper(api_key: str, query: str, num: int = 8) -> list[dict]:
    resp = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": query, "gl": "kr", "hl": "ko", "tbs": "qdr:w", "num": num},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("organic", [])


def _search_google_cse(api_key: str, cx: str, query: str, num: int = 8) -> list[dict]:
    resp = requests.get(
        "https://www.googleapis.com/customsearch/v1",
        params={"key": api_key, "cx": cx, "q": query, "dateRestrict": "w1", "num": num},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


def collect_site_search_jobs(
    serper_api_key: str = "",
    google_cse_api_key: str = "",
    google_cse_cx: str = "",
) -> list[RawJob]:
    """SK·삼성·LG·LinkedIn·ResearchGate 등 차단 위험이 큰 사이트를 site: 검색 API로 안정 수집한다."""
    if not serper_api_key and not (google_cse_api_key and google_cse_cx):
        return []

    results: list[RawJob] = []
    seen_urls: set[str] = set()
    for label, query in SITE_SEARCH_QUERIES:
        try:
            items = (
                _search_serper(serper_api_key, query)
                if serper_api_key
                else _search_google_cse(google_cse_api_key, google_cse_cx, query)
            )
            for item in items:
                link = item.get("link", "")
                if not link or link in seen_urls:
                    continue
                seen_urls.add(link)
                title = item.get("title", "")
                snippet = item.get("snippet", "")
                results.append(
                    RawJob(
                        source_channel=f"검색({label})",
                        title=title,
                        company=label,
                        url=link,
                        posted_date=datetime.now(KST).strftime("%Y-%m-%d"),
                        raw_text=f"[{label}] {title}\n{snippet}",
                    )
                )
        except Exception as exc:
            print(f"[search_collector] {label} 실패: {exc}")
    return results
