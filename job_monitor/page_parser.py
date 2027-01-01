from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

from .config import KST

CLOSED_MARKERS = (
    "마감된 공고",
    "마감된 채용",
    "종료된 채용",
    "채용이 종료",
    "채용 마감",
    "접수마감",
    "접수가 마감",
    "모집마감",
    "모집이 마감",
    "지원마감",
    "지원 마감",
    "삭제된 공고",
    "존재하지 않는 공고",
    "만료된 공고",
    "no longer accepting applications",
    "this job is closed",
    "job has expired",
    "position has been filled",
    "applications are closed",
)

CLUE_KEYWORDS = (
    "기업정보",
    "회사주소",
    "회사위치",
    "기업위치",
    "근무지",
    "근무지역",
    "근무위치",
    "근무장소",
    "인근지하철",
    "인근전철",
    "사업장",
    "본사",
    "주소",
    "매출액",
    "사원수",
    "직원수",
    "업종",
    "설립일",
    "설립연도",
    "자본금",
    "기업형태",
    "대표자",
    "연봉",
    "급여",
    "직급",
    "직책",
    "고용형태",
    "마감일",
    "접수기간",
)

ADDR_HINT_RE = re.compile(
    r"(?:서울(?:특별시|시)?|경기(?:도)?|인천(?:광역시|시)?|부산|대전|대구|광주|세종|충북|충남|전북|전남|경북|경남|강원|제주)"
    r"[^\n]{0,28}(?:구|시|군|동|로|길|역|판교|송도|마곡|광교|오송)"
)

DEADLINE_PATTERNS = (
    re.compile(r"(?:마감일?|접수기간|모집기간|채용기간)[^0-9]{0,20}(202\d)[.\-/년\s]+(\d{1,2})[.\-/월\s]+(\d{1,2})"),
    re.compile(r"~\s*(202\d)[.\-/](\d{1,2})[.\-/](\d{1,2})"),
    re.compile(r"~\s*(\d{2})\.(\d{1,2})\.(\d{1,2})"),
)


def parse_job_html(html: str, today_str: str | None = None) -> dict:
    """공고 HTML에서 본문, 하단 기업정보 단서, 마감 문구, 과거 마감일을 추출한다."""
    today_kst = today_str or datetime.now(KST).strftime("%Y-%m-%d")
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()

    raw_lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in soup.get_text("\n").splitlines()
    ]
    lines = [l for l in raw_lines if len(l) >= 2]

    clue_lines: list[str] = []
    seen_clues: set[str] = set()
    # 하단 근무지/기업정보가 앞쪽 키워드에 밀리지 않도록 역순(하단 우선) + 정순 결합
    for idx in range(len(lines) - 1, -1, -1):
        line = lines[idx]
        if any(kw in line for kw in CLUE_KEYWORDS) or ADDR_HINT_RE.search(line):
            window = " | ".join(lines[idx : idx + 2])[:180]
            if window not in seen_clues:
                seen_clues.add(window)
                clue_lines.append(window)
            if len(clue_lines) >= 26:
                break
    clue_lines.reverse()

    body_text = "\n".join(lines)[:4500]
    clues_text = "\n".join(clue_lines)[:2200]
    low_text = body_text.lower()

    for marker in CLOSED_MARKERS:
        if marker in low_text:
            return {
                "appears_closed": True,
                "reason": f"원문 마감 문구 감지({marker})",
                "detected_deadline": "",
                "page_text": body_text,
                "company_clues_text": clues_text,
            }

    best_date = ""
    for pat in DEADLINE_PATTERNS:
        for m in pat.finditer(body_text):
            y_raw, mo_raw, d_raw = m.group(1), m.group(2), m.group(3)
            year = int(y_raw) + 2000 if len(y_raw) == 2 else int(y_raw)
            mo, day = int(mo_raw), int(d_raw)
            if not (2024 <= year <= 2030 and 1 <= mo <= 12 and 1 <= day <= 31):
                continue
            cand = f"{year:04d}-{mo:02d}-{day:02d}"
            if not best_date or cand > best_date:
                best_date = cand

    if best_date and best_date < today_kst:
        return {
            "appears_closed": True,
            "reason": f"원문 마감일 경과({best_date})",
            "detected_deadline": best_date,
            "page_text": body_text,
            "company_clues_text": clues_text,
        }

    return {
        "appears_closed": False,
        "reason": "원문 열람·검증 완료",
        "detected_deadline": best_date,
        "page_text": body_text,
        "company_clues_text": clues_text,
    }
