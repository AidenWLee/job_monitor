from __future__ import annotations

import os
import re
from datetime import datetime

import requests

from ..config import KST, SITE_SEARCH_QUERIES
from ..models import RawJob
from .direct_board_collector import load_watchlist_config
from .email_digest_parser import extract_best_deadline, is_blocked_url

TAG_RE = re.compile(r"<[^>]+>")


def _search_serper(api_key: str, query: str, num: int = 8, tbs: str = "qdr:w") -> list[dict]:
    resp = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": query, "gl": "kr", "hl": "ko", "tbs": tbs, "num": num},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("organic", [])


def _search_google_cse(api_key: str, cx: str, query: str, num: int = 8, date_restrict: str = "w1") -> list[dict]:
    resp = requests.get(
        "https://www.googleapis.com/customsearch/v1",
        params={"key": api_key, "cx": cx, "q": query, "dateRestrict": date_restrict, "num": num},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


def _search_naver_web(client_id: str, client_secret: str, query: str, display: int = 10) -> list[dict]:
    """네이버 검색 API(웹문서)로 구글 인덱스에 누락된 국내 채용 공고를 보완한다."""
    resp = requests.get(
        "https://openapi.naver.com/v1/search/webkr.json",
        headers={
            "X-Naver-Client-Id": client_id,
            "X-Naver-Client-Secret": client_secret,
        },
        params={"query": query, "display": display},
        timeout=12,
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


def build_watchlist_queries() -> list[tuple[str, str]]:
    """관심 기업·기관의 30일(qdr:m) 집중 검색 쿼리를 생성해 7일 이후 수정/연장 공고 누락을 막는다."""
    cfg = load_watchlist_config()
    companies: list[str] = cfg.get("companies") or []
    queries: list[tuple[str, str]] = []
    # Group companies in chunks of 3 to stay economical on Serper credits
    for i in range(0, len(companies), 3):
        chunk = companies[i : i + 3]
        or_expr = " OR ".join(f'"{c}"' for c in chunk)
        label = "/".join(chunk[:2]) + (" 외" if len(chunk) > 2 else "")
        q = (
            f"({or_expr}) (채용 OR 경력 OR 공고) "
            "(R&D OR 연구기획 OR 전략 OR 사업개발 OR HRM OR 기업문화 OR 학술지원 OR CSR) "
            "(site:saramin.co.kr OR site:jobkorea.co.kr OR site:wanted.co.kr OR site:skcareers.com OR site:samsungcareers.com OR site:careers.lg.com)"
        )
        queries.append((f"관심기업({label})", q))
    return queries


def collect_site_search_jobs(
    serper_api_key: str = "",
    google_cse_api_key: str = "",
    google_cse_cx: str = "",
) -> list[RawJob]:
    """기존 주간(qdr:w) site: 검색 + 관심기업 월간(qdr:m) 검색 + (선택) 네이버 검색 API로 누락을 최소화한다."""
    naver_id = os.getenv("NAVER_SEARCH_CLIENT_ID", "").strip()
    naver_secret = os.getenv("NAVER_SEARCH_CLIENT_SECRET", "").strip()

    if not serper_api_key and not (google_cse_api_key and google_cse_cx) and not (naver_id and naver_secret):
        return []

    now_kst = datetime.now(KST)
    posted_date = now_kst.strftime("%Y-%m-%d")
    results: list[RawJob] = []
    seen_urls: set[str] = set()

    # 1) Existing weekly site search queries (qdr:w)
    if serper_api_key or (google_cse_api_key and google_cse_cx):
        for label, query in SITE_SEARCH_QUERIES:
            try:
                items = (
                    _search_serper(serper_api_key, query, tbs="qdr:w")
                    if serper_api_key
                    else _search_google_cse(google_cse_api_key, google_cse_cx, query, date_restrict="w1")
                )
                for item in items:
                    link = item.get("link", "")
                    if not link or link in seen_urls or is_blocked_url(link):
                        continue
                    seen_urls.add(link)
                    title = item.get("title", "")
                    snippet = item.get("snippet", "")
                    deadline = extract_best_deadline(f"{title} {snippet}", ref_date=now_kst.replace(tzinfo=None))
                    results.append(
                        RawJob(
                            source_channel=f"검색({label})",
                            title=title,
                            company=label,
                            url=link,
                            deadline=deadline,
                            posted_date=posted_date,
                            raw_text=f"[{label}] {title}\n{snippet}",
                        )
                    )
            except Exception as exc:
                print(f"[search_collector] {label} 실패: {exc}")

        # 2) Watchlist monthly sweep (qdr:m) so 2~3 week old active postings aren't dropped
        for label, query in build_watchlist_queries():
            try:
                items = (
                    _search_serper(serper_api_key, query, num=10, tbs="qdr:m")
                    if serper_api_key
                    else _search_google_cse(google_cse_api_key, google_cse_cx, query, num=10, date_restrict="m1")
                )
                for item in items:
                    link = item.get("link", "")
                    if not link or link in seen_urls or is_blocked_url(link):
                        continue
                    seen_urls.add(link)
                    title = item.get("title", "")
                    snippet = item.get("snippet", "")
                    deadline = extract_best_deadline(f"{title} {snippet}", ref_date=now_kst.replace(tzinfo=None))
                    results.append(
                        RawJob(
                            source_channel=f"검색({label})",
                            title=title,
                            company="",
                            url=link,
                            deadline=deadline,
                            posted_date=posted_date,
                            raw_text=f"[{label}] {title}\n{snippet}",
                        )
                    )
            except Exception as exc:
                print(f"[search_collector] {label} 실패: {exc}")

    # 3) Optional Naver Search API (free 25,000/day) for Korean postings missed by Google
    if naver_id and naver_secret:
        cfg = load_watchlist_config()
        naver_queries = [f"{c} 채용 공고" for c in (cfg.get("companies") or [])[:10]]
        for q in naver_queries:
            try:
                for item in _search_naver_web(naver_id, naver_secret, q, display=6):
                    link = item.get("link", "")
                    if not link or link in seen_urls or is_blocked_url(link):
                        continue
                    if not any(
                        dom in link.lower()
                        for dom in ("saramin.co.kr", "jobkorea.co.kr", "wanted.co.kr", "skcareers.com", "samsungcareers.com", "careers.lg.com", "incruit.com", "catch.co.kr")
                    ):
                        continue
                    seen_urls.add(link)
                    title = TAG_RE.sub("", item.get("title", ""))
                    desc = TAG_RE.sub("", item.get("description", ""))
                    deadline = extract_best_deadline(f"{title} {desc}", ref_date=now_kst.replace(tzinfo=None))
                    results.append(
                        RawJob(
                            source_channel="네이버검색API",
                            title=title,
                            company="",
                            url=link,
                            deadline=deadline,
                            posted_date=posted_date,
                            raw_text=f"[네이버검색:{q}] {title}\n{desc}",
                        )
                    )
            except Exception as exc:
                print(f"[search_collector] 네이버검색({q}) 실패: {exc}")

    return results
