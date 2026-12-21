from __future__ import annotations

from datetime import datetime

import xml.etree.ElementTree as ET

import requests

from ..config import KST
from ..models import RawJob

# 공공·출연연·비영리 연구기관 공고용 공개 RSS (추가 피드 확장 가능)
JOBALIO_RSS_URLS: tuple[tuple[str, str], ...] = (
    ("잡알리오", "https://job.alio.go.kr/rss/recruit.do"),
)

INCLUDE_HINTS = ("연구", "기획", "사업관리", "학술", "바이오", "생명", "재단", "인사", "경영", "전략", "국제")


def collect_jobalio_jobs() -> list[RawJob]:
    """공공기관·출연연·비영리 연구지원기관 공고 RSS를 표준 XML 파서로 수집한다."""
    results: list[RawJob] = []
    for name, rss_url in JOBALIO_RSS_URLS:
        try:
            resp = requests.get(rss_url, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:60]:
                title = (item.findtext("title") or "").strip()
                summary = (item.findtext("description") or "").strip()
                if not any(k in f"{title} {summary}" for k in INCLUDE_HINTS):
                    continue
                company = (item.findtext("author") or "").strip()
                if not company and "]" in title and title.startswith("["):
                    company = title.split("]", 1)[0].lstrip("[")
                results.append(
                    RawJob(
                        source_channel=name,
                        title=title,
                        company=company or "공공/연구기관",
                        url=(item.findtext("link") or "").strip(),
                        location="미확인",
                        employment_type="정규직/무기계약 확인필요",
                        posted_date=datetime.now(KST).strftime("%Y-%m-%d"),
                        raw_text=f"[{name}] {title} — {summary[:600]}",
                    )
                )
        except Exception as exc:
            print(f"[jobalio] RSS 수집 실패: {exc}")
    return results
