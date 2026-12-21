from __future__ import annotations

from datetime import datetime

import requests

from ..config import KST
from ..models import RawJob

WANTED_SEARCH_URL = "https://www.wanted.co.kr/api/v4/jobs"
WANTED_KEYWORDS = ("연구기획", "R&D 기획", "바이오 BD", "Medical Affairs", "학술", "기업문화", "CSR")


def collect_wanted_jobs(limit_per_query: int = 12) -> list[RawJob]:
    """원티드 공개 API(v4)에서 경력직(5~15년) 관련 포지션을 수집한다."""
    results: list[RawJob] = []
    seen_ids: set[int] = set()
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    }

    for kw in WANTED_KEYWORDS:
        try:
            resp = requests.get(
                WANTED_SEARCH_URL,
                headers=headers,
                params={
                    "country": "kr",
                    "years": 10,
                    "locations": "all",
                    "sort": "job.latest_order",
                    "limit": limit_per_query,
                    "query": kw,
                },
                timeout=12,
            )
            if resp.status_code != 200:
                continue
            for item in resp.json().get("data", []):
                jid = item.get("id")
                if not jid or jid in seen_ids:
                    continue
                seen_ids.add(jid)
                comp = (item.get("company") or {}).get("name", "")
                addr = (item.get("address") or {}).get("full_location", "")
                due = item.get("due_time") or "상시채용"
                if due and len(due) >= 10 and due[4] == "-":
                    due = due[:10]
                results.append(
                    RawJob(
                        source_channel="원티드",
                        title=item.get("position", ""),
                        company=comp,
                        url=f"https://www.wanted.co.kr/wd/{jid}",
                        location=addr or "미확인",
                        employment_type="정규직",
                        experience_req=f"경력 {item.get('annual_from', '')}~{item.get('annual_to', '')}년",
                        deadline=due,
                        posted_date=datetime.now(KST).strftime("%Y-%m-%d"),
                        raw_text=f"[원티드 검색어: {kw}] {comp} - {item.get('position', '')} ({addr})",
                    )
                )
        except Exception as exc:
            print(f"[wanted] '{kw}' 수집 실패: {exc}")
    return results
