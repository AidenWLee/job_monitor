from __future__ import annotations

import email
import imaplib
import re
import time
from datetime import datetime, timedelta
from email.header import decode_header

from ..config import KST
from ..models import RawJob
from ..security import assert_account_allowed, sanitize_external_text

URL_RE = re.compile(r"https?://[^\s\)\]><']+")
JOB_HINTS = ("채용", "포지션", "제안", "면접", "스마트매칭", "원티드", "사람인", "인크루트", "incruit", "잡레터", "bric", "헤드헌")


def _decode_str(raw: str) -> str:
    if not raw:
        return ""
    parts = decode_header(raw)
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out)


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    payload = msg.get_payload(decode=True)
    return payload.decode(msg.get_content_charset() or "utf-8", errors="replace") if payload else ""


def collect_naver_imap(
    account: str,
    app_password: str,
    host: str = "imap.naver.com",
    port: int = 993,
    folders: tuple[str, ...] = ("C. Job&Headhunt", "INBOX", "Junk"),
    lookback_days: int = 2,
    folder_delay_sec: float = 1.2,
) -> list[RawJob]:
    """네이버 메일 지정 폴더를 순차 조회해 채용/헤드헌팅 메일을 직접 수집한다."""
    if not account or not app_password:
        return []
    assert_account_allowed(account)

    since_str = (datetime.now(KST) - timedelta(days=lookback_days)).strftime("%d-%b-%Y")
    results: list[RawJob] = []

    try:
        conn = imaplib.IMAP4_SSL(host, port)
        conn.login(account, app_password)
        try:
            for idx, folder in enumerate(folders):
                if idx > 0:
                    time.sleep(folder_delay_sec)
                status, _ = conn.select(f'"{folder}"', readonly=True)
                if status != "OK":
                    continue
                status, data = conn.search(None, f'(SINCE "{since_str}")')
                if status != "OK" or not data or not data[0]:
                    continue
                for msg_num in data[0].split()[-40:]:
                    st, msg_data = conn.fetch(msg_num, "(RFC822)")
                    if st != "OK" or not msg_data or not msg_data[0]:
                        continue
                    msg = email.message_from_bytes(msg_data[0][1])
                    subj = sanitize_external_text(_decode_str(msg.get("Subject", "")))
                    sender = sanitize_external_text(_decode_str(msg.get("From", "")))
                    body = sanitize_external_text(_extract_body(msg))[:2000]
                    hay = f"{folder} {subj} {sender}".lower()
                    if folder != "C. Job&Headhunt" and not any(k in hay for k in JOB_HINTS):
                        continue
                    urls = URL_RE.findall(body)
                    is_hh = folder == "C. Job&Headhunt" or any(k in hay for k in ("제안", "헤드헌", "서치펌", "스마트매칭"))
                    results.append(
                        RawJob(
                            source_channel=f"네이버메일({folder})",
                            title=subj,
                            company="" if is_hh else sender,
                            url=urls[0] if urls else "",
                            posted_date=datetime.now(KST).strftime("%Y-%m-%d"),
                            raw_text=f"발신: {sender}\n제목: {subj}\n본문: {body[:1000]}",
                            is_headhunter=is_hh,
                            headhunter_firm=sender if is_hh else "",
                        )
                    )
        finally:
            conn.logout()
    except Exception as exc:
        print(f"[naver_imap] 수집 오류: {exc}")
    return results
