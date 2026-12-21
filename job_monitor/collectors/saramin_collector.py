from __future__ import annotations

from datetime import datetime

import requests

from ..config import KST, SEARCH_KEYWORDS_KR
from ..models import RawJob

SARAMIN_API_URL = "https://oapi.saramin.co.kr/job-search"


def collect_saramin_jobs(api_key: str, count_per_kw: int = 10) -> list[RawJob]:
    """사람인 공식 Open API로 키워드별 경력 채용 공고를 수집한다."""
    if not api_key:
        return []

    results: list[RawJob] = []
    seen_ids: set[str] = set()
    for kw in SEARCH_KEYWORDS_KR:
        try:
            resp = requests.get(
                SARAMIN_API_URL,
                params={
                    "access-key": api_key,
                    "keywords": kw,
                    "sort": "pd",
                    "count": count_per_kw,
                },
                headers={"Accept": "application/json"},
                timeout=12,
            )
            if resp.status_code != 200:
                continue
            jobs_list = (resp.json().get("jobs") or {}).get("job", [])
            for item in jobs_list:
                jid = str(item.get("id", ""))
                if not jid or jid in seen_ids:
                    continue
                seen_ids.add(jid)
                pos = item.get("position") or {}
                comp = ((item.get("company") or {}).get("detail") or {}).get("name", "")
                title = pos.get("title", "")
                loc = (pos.get("location") or {}).get("name", "").replace("&gt;", " ")
                emp_type = (pos.get("job-type") or {}).get("name", "정규직")
                exp_req = (pos.get("experience-level") or {}).get("name", "미확인")
                exp_ts = item.get("expiration-timestamp")
                deadline = "상시채용"
                if exp_ts:
                    try:
                        deadline = datetime.fromtimestamp(int(exp_ts), tz=KST).strftime("%Y-%m-%d")
                    except Exception:
                        pass
                results.append(
                    RawJob(
                        source_channel="사람인",
                        title=title,
                        company=comp,
                        url=item.get("url", ""),
                        location=loc or "미확인",
                        employment_type=emp_type,
                        experience_req=exp_req,
                        deadline=deadline,
                        posted_date=datetime.now(KST).strftime("%Y-%m-%d"),
                        raw_text=f"[사람인:{kw}] {comp} | {title} | {loc} | {emp_type} | {exp_req}",
                    )
                )
        except Exception as exc:
            print(f"[saramin] '{kw}' 수집 실패: {exc}")
    return results
