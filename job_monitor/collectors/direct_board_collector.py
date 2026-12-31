from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus, urljoin

import requests
from bs4 import BeautifulSoup

from ..config import KST
from ..models import RawJob
from .email_digest_parser import extract_best_deadline

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

DEFAULT_DIRECT_KEYWORDS = (
    "SK바이오팜",
    "SK바이오사이언스",
    "삼성바이오로직스",
    "삼성바이오에피스",
    "연구기획",
    "R&D 전략",
    "바이오 사업개발",
    "학술지원",
    "HRM 기업문화",
    "CSR 사회공헌",
)

WANTED_EXPANDED_QUERIES = (
    "연구기획",
    "R&D 전략",
    "사업개발 바이오",
    "HRM",
    "기업문화",
    "CSR",
    "학술",
    "제약 RA",
)


def load_watchlist_config(repo_root: Path | None = None) -> dict:
    candidates = []
    if repo_root:
        candidates.append(repo_root / "config" / "watchlist_companies.json")
    candidates.append(Path(__file__).resolve().parents[2] / "config" / "watchlist_companies.json")
    for path in candidates:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {"companies": [], "role_tracks": [], "direct_search_keywords": list(DEFAULT_DIRECT_KEYWORDS)}


def parse_saramin_search_html(html_text: str, keyword: str, posted_date: str) -> list[RawJob]:
    """Parse public Saramin search result HTML into RawJob items."""
    soup = BeautifulSoup(html_text, "html.parser")
    items: list[RawJob] = []
    seen: set[str] = set()

    for card in soup.select(".item_recruit"):
        title_el = card.select_one(".job_tit a")
        if not title_el:
            continue
        href = title_el.get("href") or ""
        url = urljoin("https://www.saramin.co.kr", href)
        if not url or url in seen:
            continue
        seen.add(url)
        title = title_el.get_text(" ", strip=True)
        comp_el = card.select_one(".corp_name a") or card.select_one(".corp_name")
        company = comp_el.get_text(" ", strip=True) if comp_el else ""
        date_el = card.select_one(".job_date .date")
        deadline_raw = date_el.get_text(" ", strip=True) if date_el else ""
        cond_els = [c.get_text(" ", strip=True) for c in card.select(".job_condition span")]
        location = cond_els[0] if len(cond_els) >= 1 else ""
        exp_req = cond_els[1] if len(cond_els) >= 2 else ""
        emp_type = cond_els[3] if len(cond_els) >= 4 else ""
        deadline = extract_best_deadline(deadline_raw) or deadline_raw
        items.append(
            RawJob(
                source_channel="사람인(직접조회)",
                title=title,
                company=company,
                url=url,
                location=location,
                employment_type=emp_type,
                experience_req=exp_req,
                deadline=deadline,
                posted_date=posted_date,
                raw_text=f"[사람인 직접조회:{keyword}] {company} - {title} | {' · '.join(cond_els)} | {deadline_raw}",
            )
        )
    return items


def parse_jobkorea_search_html(html_text: str, keyword: str, posted_date: str) -> list[RawJob]:
    """Parse public JobKorea search result HTML into RawJob items."""
    soup = BeautifulSoup(html_text, "html.parser")
    items: list[RawJob] = []
    seen: set[str] = set()

    for link in soup.select('a[href*="/Recruit/GI_Read/"]'):
        href = link.get("href") or ""
        title = link.get_text(" ", strip=True)
        if len(title) < 4:
            continue
        url = urljoin("https://www.jobkorea.co.kr", href.split("#")[0])
        if url in seen:
            continue
        seen.add(url)
        parent = link.find_parent(["article", "li", "div"])
        block_text = parent.get_text(" ", strip=True) if parent else title
        comp_el = parent.select_one('a[href*="/Recruit/Co_Read/"]') if parent else None
        company = comp_el.get_text(" ", strip=True) if comp_el else ""
        deadline = extract_best_deadline(block_text)
        items.append(
            RawJob(
                source_channel="잡코리아(직접조회)",
                title=title[:180],
                company=company[:80],
                url=url,
                deadline=deadline,
                posted_date=posted_date,
                raw_text=f"[잡코리아 직접조회:{keyword}] {block_text[:500]}",
            )
        )
    return items


def _collect_saramin_direct(keywords: list[str], posted_date: str, delay_sec: float = 0.8) -> list[RawJob]:
    results: list[RawJob] = []
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9"}
    for idx, kw in enumerate(keywords):
        if idx > 0:
            time.sleep(delay_sec)
        url = f"https://www.saramin.co.kr/zf_user/search/recruit?searchType=search&searchword={quote_plus(kw)}&recruitSort=reg_dt"
        try:
            resp = requests.get(url, headers=headers, timeout=12)
            if resp.status_code in (401, 403, 429):
                print(f"[direct_board] 사람인 직접조회 차단(HTTP {resp.status_code}) — 우회 없이 중단")
                break
            if resp.status_code != 200:
                continue
            results.extend(parse_saramin_search_html(resp.text, kw, posted_date))
        except Exception as exc:
            print(f"[direct_board] 사람인({kw}) 오류: {exc}")
    return results


def _collect_jobkorea_direct(keywords: list[str], posted_date: str, delay_sec: float = 0.8) -> list[RawJob]:
    results: list[RawJob] = []
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9"}
    for idx, kw in enumerate(keywords):
        if idx > 0:
            time.sleep(delay_sec)
        url = f"https://www.jobkorea.co.kr/Search/?stext={quote_plus(kw)}&tabType=recruit"
        try:
            resp = requests.get(url, headers=headers, timeout=12)
            if resp.status_code in (401, 403, 429):
                print(f"[direct_board] 잡코리아 직접조회 차단(HTTP {resp.status_code}) — 우회 없이 중단")
                break
            if resp.status_code != 200:
                continue
            results.extend(parse_jobkorea_search_html(resp.text, kw, posted_date))
        except Exception as exc:
            print(f"[direct_board] 잡코리아({kw}) 오류: {exc}")
    return results


def _collect_wanted_expanded(posted_date: str, delay_sec: float = 0.5) -> list[RawJob]:
    """Wanted 공개 검색 API로 HR/R&D/바이오/CSR 직무를 추가 수집한다."""
    results: list[RawJob] = []
    seen_ids: set[int] = set()
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    for idx, kw in enumerate(WANTED_EXPANDED_QUERIES):
        if idx > 0:
            time.sleep(delay_sec)
        try:
            resp = requests.get(
                "https://www.wanted.co.kr/api/v4/jobs",
                headers=headers,
                params={"country": "kr", "job_sort": "job.latest_order", "limit": 15, "query": kw},
                timeout=12,
            )
            if resp.status_code != 200:
                continue
            for job in resp.json().get("data", []):
                jid = job.get("id")
                if not jid or jid in seen_ids:
                    continue
                seen_ids.add(jid)
                comp = (job.get("company") or {}).get("name", "")
                addr = (job.get("address") or {}).get("full_location", "")
                title = job.get("position", "")
                if not title:
                    continue
                results.append(
                    RawJob(
                        source_channel="원티드(확장API)",
                        title=title,
                        company=comp,
                        url=f"https://www.wanted.co.kr/wd/{jid}",
                        location=addr,
                        posted_date=posted_date,
                        raw_text=f"[원티드 확장:{kw}] {comp} - {title} ({addr})",
                    )
                )
        except Exception as exc:
            print(f"[direct_board] 원티드확장({kw}) 오류: {exc}")
    return results


def collect_direct_board_jobs(repo_root: Path | None = None) -> list[RawJob]:
    """구글 검색 인덱스에 아직 안 잡힌 공고를 보완하기 위해 공개 게시판·API를 직접 조회한다."""
    if os.getenv("DIRECT_BOARD_ENABLED", "true").lower() not in ("1", "true", "yes"):
        return []
    now_kst = datetime.now(KST)
    posted_date = now_kst.strftime("%Y-%m-%d")
    cfg = load_watchlist_config(repo_root)
    keywords = cfg.get("direct_search_keywords") or list(DEFAULT_DIRECT_KEYWORDS)

    results: list[RawJob] = []
    results.extend(_collect_saramin_direct(keywords, posted_date))
    results.extend(_collect_jobkorea_direct(keywords, posted_date))
    results.extend(_collect_wanted_expanded(posted_date))
    return results
