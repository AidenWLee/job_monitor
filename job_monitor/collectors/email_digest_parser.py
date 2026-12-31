from __future__ import annotations

import email
import html
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlparse

from ..models import RawJob

URL_RE = re.compile(r"https?://[^\s\)\]><\x27\x22]+")
DEADLINE_PATTERNS = (
    re.compile(r"(?:~|까지|마감\s*[:：]?)\s*(20\d{2}[./-]\d{1,2}[./-]\d{1,2})"),
    re.compile(r"(?:~|까지|마감\s*[:：]?)\s*(\d{1,2}[./-]\d{1,2})"),
    re.compile(r"(\d{1,2}/\d{1,2})\s*\([월화수목금토일]\)\s*까지"),
    re.compile(r"(상시채용|채용시\s*마감|채용\s*시\s*마감)"),
)

BLOCKED_DOMAINS = (
    "suhf.org",
)

NOISE_URL_KEYWORDS = (
    "unsubscribe",
    "optout",
    "opt-out",
    "privacy",
    "policy",
    "terms",
    "customer",
    "help",
    "support",
    "login",
    "signin",
    "signup",
    "mypage",
    "my-page",
    "notification",
    "settings",
    "preferences",
    "facebook.com",
    "instagram.com",
    "youtube.com",
    "twitter.com",
    "x.com",
    "blog.naver.com",
    "pf.kakao.com",
    "play.google.com",
    "apps.apple.com",
    "itunes.apple.com",
)

NOISE_ANCHOR_TEXTS = (
    "수신거부",
    "수신 거부",
    "구독취소",
    "구독 취소",
    "unsubscribe",
    "개인정보",
    "이용약관",
    "고객센터",
    "문의하기",
    "더보기",
    "전체보기",
    "전체 보기",
    "앱 다운로드",
    "로그인",
    "알림 설정",
    "설정 변경",
    "view all",
    "manage alerts",
    "see more",
)

JOB_LINK_HINTS = (
    "saramin.co.kr/zf_user/jobs",
    "saramin.co.kr/zf_user/search",
    "rec_idx=",
    "jobkorea.co.kr/recruit/gi_read",
    "jobkorea.co.kr/Recruit/GI_Read",
    "wanted.co.kr/wd/",
    "linkedin.com/comm/jobs/view",
    "linkedin.com/jobs/view",
    "career.rememberapp.co.kr/job/posting",
    "job.incruit.com/jobdb_info",
    "researchgate.net/job",
    "ibric.org/myboard/read",
    "skcareers.com",
    "samsungcareers.com",
    "careers.lg.com",
    "greetinghr.com",
    "ninehire.site",
    "career.programmers.co.kr",
    "catch.co.kr/NCS/RecruitInfoDetails",
    "job.alio.go.kr",
    "recruit",
    "posting",
    "jobdetail",
)

JOB_EMAIL_HINTS = (
    "채용",
    "포지션",
    "제안",
    "면접",
    "스마트매칭",
    "원티드",
    "wanted",
    "사람인",
    "saramin",
    "잡코리아",
    "jobkorea",
    "인크루트",
    "incruit",
    "리멤버",
    "remember",
    "linkedin",
    "링크드인",
    "researchgate",
    "잡레터",
    "bric",
    "헤드헌",
    "서치펌",
    "이직",
    "스카우트",
    "추천 공고",
    "맞춤 공고",
    "맞춤채용",
)


class _AnchorExtractor(HTMLParser):
    """Lightweight stdlib HTML anchor & text extractor (no external dependency required)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[tuple[str, str]] = []
        self.text_chunks: list[str] = []
        self._in_a = False
        self._in_skip = False
        self._cur_href = ""
        self._cur_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "head"):
            self._in_skip = True
            return
        if t == "a":
            attr_map = dict(attrs)
            href = (attr_map.get("href") or "").strip()
            if href.startswith(("http://", "https://")):
                self._in_a = True
                self._cur_href = href
                self._cur_text = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "head"):
            self._in_skip = False
            return
        if t == "a" and self._in_a:
            text = re.sub(r"\s+", " ", "".join(self._cur_text)).strip()
            self.anchors.append((self._cur_href, text))
            self._in_a = False
            self._cur_href = ""
            self._cur_text = []

    def handle_data(self, data: str) -> None:
        if self._in_skip:
            return
        cleaned = data.strip()
        if cleaned:
            self.text_chunks.append(cleaned)
            if self._in_a:
                self._cur_text.append(cleaned + " ")


def is_blocked_url(url: str) -> bool:
    low = (url or "").lower()
    return any(dom in low for dom in BLOCKED_DOMAINS)


def is_noise_link(url: str, anchor_text: str = "") -> bool:
    low_u = (url or "").lower()
    low_t = (anchor_text or "").strip().lower()
    if not low_u.startswith(("http://", "https://")):
        return True
    if is_blocked_url(low_u):
        return True
    if any(k in low_u for k in NOISE_URL_KEYWORDS):
        return True
    if any(low_u.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js")):
        return True
    if low_t and any(k == low_t or (len(low_t) < 20 and k in low_t) for k in NOISE_ANCHOR_TEXTS):
        return True
    return False


def is_job_like_link(url: str, anchor_text: str) -> bool:
    if is_noise_link(url, anchor_text):
        return False
    low_u = url.lower()
    if any(hint in low_u for hint in JOB_LINK_HINTS):
        return True
    # Tracking redirect links (e.g. click.saramin.co.kr, mail tracking) with substantial anchor text
    host = urlparse(low_u).netloc
    if any(k in host for k in ("saramin", "jobkorea", "wanted", "linkedin", "incruit", "remember", "bric", "skcareers")):
        return len(anchor_text.strip()) >= 6
    return False


def extract_best_deadline(text: str, ref_date: datetime | None = None) -> str:
    """Extract the latest valid deadline from text (handles corrected deadlines like 12/16 -> 01/03)."""
    if not text:
        return ""
    ref = ref_date or datetime.now()
    candidates: list[tuple[datetime, str]] = []
    rolling = ""
    for pat in DEADLINE_PATTERNS:
        for m in pat.finditer(text):
            val = m.group(1).strip()
            if "상시" in val or "채용" in val:
                rolling = val
                continue
            norm = val.replace(".", "-").replace("/", "-")
            parts = norm.split("-")
            try:
                if len(parts) == 3:
                    dt = datetime(int(parts[0]), int(parts[1]), int(parts[2]))
                elif len(parts) == 2:
                    month, day = int(parts[0]), int(parts[1])
                    year = ref.year
                    # Handle year rollover (e.g. Dec email -> Jan deadline)
                    if ref.month >= 11 and month <= 2:
                        year += 1
                    elif ref.month <= 2 and month >= 11:
                        year -= 1
                    dt = datetime(year, month, day)
                else:
                    continue
                candidates.append((dt, dt.strftime("%Y-%m-%d")))
            except ValueError:
                continue
    if candidates:
        candidates.sort(key=lambda x: x[0])
        return candidates[-1][1]
    return rolling


def extract_email_parts(msg: email.message.Message) -> tuple[str, str]:
    """Return (plain_text, html_text) decoded safely from an email.Message."""
    plain_parts: list[str] = []
    html_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    return "\n".join(plain_parts), "\n".join(html_parts)


def _split_company_and_title(text: str) -> tuple[str, str]:
    """Heuristically split '[Company] Title' or 'Company - Title' from anchor text."""
    s = re.sub(r"\s+", " ", html.unescape(text or "")).strip()
    m = re.match(r"^\[([^\]]{2,30})\]\s*(.+)$", s)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    for sep in (" | ", " - ", " — ", " / "):
        if sep in s:
            left, right = s.split(sep, 1)
            if 2 <= len(left.strip()) <= 28 and len(right.strip()) >= 4:
                return left.strip(), right.strip()
    return "", s


def parse_job_email(
    *,
    source_channel: str,
    sender: str,
    subject: str,
    plain_body: str,
    html_body: str,
    posted_date: str,
    is_headhunter_hint: bool = False,
    max_items_per_email: int = 25,
    ref_date: datetime | None = None,
) -> list[RawJob]:
    """Parse a job alert or headhunter email into 1..N individual RawJob items."""
    if is_blocked_url(sender) or "suhf.org" in (sender or "").lower():
        return []

    anchors: list[tuple[str, str]] = []
    extracted_text = plain_body or ""
    if html_body:
        parser = _AnchorExtractor()
        try:
            parser.feed(html_body)
        except Exception:
            pass
        anchors = parser.anchors
        if not extracted_text:
            extracted_text = " ".join(parser.text_chunks)

    # Filter candidate job links from HTML anchors
    job_links: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    for href, atext in anchors:
        clean_href = href.strip()
        if clean_href in seen_urls:
            continue
        if is_job_like_link(clean_href, atext):
            seen_urls.add(clean_href)
            job_links.append((clean_href, atext.strip()))

    # If HTML digest has multiple job links (or a clear job link with title), emit each posting separately
    results: list[RawJob] = []
    email_deadline = extract_best_deadline(f"{subject} {extracted_text[:2000]}", ref_date=ref_date)

    if job_links:
        for href, atext in job_links[:max_items_per_email]:
            if len(atext) < 4:
                title = subject
                company = "" if is_headhunter_hint else sender
            else:
                company, title = _split_company_and_title(atext)
                if not company and not is_headhunter_hint:
                    company = sender
            item_deadline = extract_best_deadline(atext, ref_date=ref_date) or email_deadline
            results.append(
                RawJob(
                    source_channel=source_channel,
                    title=title[:180],
                    company=company[:80],
                    url=href,
                    deadline=item_deadline,
                    posted_date=posted_date,
                    raw_text=(
                        f"발신: {sender}\n메일제목: {subject}\n공고텍스트: {atext}\n"
                        f"본문요약: {extracted_text[:800]}"
                    ),
                    is_headhunter=is_headhunter_hint,
                    headhunter_firm=sender if is_headhunter_hint else "",
                )
            )
        return results

    # Fallback: 1:1 headhunter email or plain-text alert
    raw_urls = [u for u in URL_RE.findall(extracted_text) if not is_noise_link(u)]
    results.append(
        RawJob(
            source_channel=source_channel,
            title=subject[:180] or "(제목 없음)",
            company="" if is_headhunter_hint else sender[:80],
            url=raw_urls[0] if raw_urls else "",
            deadline=email_deadline,
            posted_date=posted_date,
            raw_text=f"발신: {sender}\n제목: {subject}\n본문: {extracted_text[:1200]}",
            is_headhunter=is_headhunter_hint,
            headhunter_firm=sender if is_headhunter_hint else "",
        )
    )
    return results
