from __future__ import annotations

import base64
import email
import imaplib
import os
import time
from datetime import datetime, timedelta
from email.header import decode_header

from ..config import KST
from ..models import RawJob
from ..security import assert_account_allowed, sanitize_external_text
from .email_digest_parser import JOB_EMAIL_HINTS, extract_email_parts, parse_job_email


def _decode_str(raw: str) -> str:
    if not raw:
        return ""
    parts = decode_header(raw)
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            try:
                out.append(chunk.decode(enc or "utf-8", errors="replace"))
            except LookupError:
                out.append(chunk.decode("utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out)


def encode_imap_utf7(folder: str) -> str:
    """Encode IMAP mailbox name to Modified UTF-7 (RFC 3501).

    Fixes '&' in folder names like 'C. Job&Headhunt' -> 'C. Job&-Headhunt'
    and encodes non-ASCII Korean folder names properly.
    """
    out: list[str] = []
    buf: list[str] = []

    def _flush() -> None:
        if not buf:
            return
        utf16 = "".join(buf).encode("utf-16-be")
        b64 = base64.b64encode(utf16).decode("ascii").rstrip("=").replace("/", ",")
        out.append(f"&{b64}-")
        buf.clear()

    for ch in folder:
        code = ord(ch)
        if 0x20 <= code <= 0x7E:
            _flush()
            out.append("&-" if ch == "&" else ch)
        else:
            buf.append(ch)
    _flush()
    return "".join(out)


def collect_naver_imap(
    account: str,
    app_password: str,
    host: str = "imap.naver.com",
    port: int = 993,
    folders: tuple[str, ...] | None = None,
    lookback_days: int | None = None,
    folder_delay_sec: float = 1.2,
    max_messages_per_folder: int = 80,
) -> list[RawJob]:
    """네이버 메일 지정 폴더를 IMAP Modified UTF-7으로 안전 조회해 HTML/텍스트 채용 공고를 모두 추출한다."""
    if not account or not app_password:
        return []
    assert_account_allowed(account)

    if folders is None:
        env_folders = os.getenv("NAVER_JOB_FOLDERS", "").strip()
        if env_folders:
            folders = tuple(f.strip() for f in env_folders.split(",") if f.strip())
        else:
            folders = ("C. Job&Headhunt", "INBOX", "Junk")

    if lookback_days is None:
        lookback_days = int(os.getenv("NAVER_LOOKBACK_DAYS", "4"))

    now_kst = datetime.now(KST)
    since_str = (now_kst - timedelta(days=lookback_days)).strftime("%d-%b-%Y")
    results: list[RawJob] = []

    try:
        conn = imaplib.IMAP4_SSL(host, port)
        conn.login(account, app_password)
        try:
            for idx, folder in enumerate(folders):
                if idx > 0:
                    time.sleep(folder_delay_sec)
                encoded_folder = encode_imap_utf7(folder)
                status, _ = conn.select(f'"{encoded_folder}"', readonly=True)
                if status != "OK":
                    # Fallback to raw folder name in case server expects unencoded ASCII
                    status, _ = conn.select(f'"{folder}"', readonly=True)
                if status != "OK":
                    print(f"[naver_imap] 폴더 열기 실패(건너뜀): {folder}")
                    continue

                status, data = conn.uid("search", None, f'(SINCE "{since_str}")')
                if status != "OK" or not data or not data[0]:
                    continue

                uids = data[0].split()[-max_messages_per_folder:]
                for uid in uids:
                    st, msg_data = conn.uid("fetch", uid, "(BODY.PEEK[])")
                    if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    msg = email.message_from_bytes(msg_data[0][1])
                    subj = sanitize_external_text(_decode_str(msg.get("Subject", "")))
                    sender = sanitize_external_text(_decode_str(msg.get("From", "")))
                    if "suhf.org" in sender.lower():
                        continue
                    hay = f"{folder} {subj} {sender}".lower()
                    if folder != "C. Job&Headhunt" and not any(k in hay for k in JOB_EMAIL_HINTS):
                        continue

                    plain_body, html_body = extract_email_parts(msg)
                    plain_clean = sanitize_external_text(plain_body)[:4000]
                    is_hh = folder == "C. Job&Headhunt" or any(
                        k in hay for k in ("제안", "헤드헌", "서치펌", "스마트매칭", "스카우트")
                    )
                    parsed_items = parse_job_email(
                        source_channel=f"네이버메일({folder})",
                        sender=sender,
                        subject=subj,
                        plain_body=plain_clean,
                        html_body=html_body,
                        posted_date=now_kst.strftime("%Y-%m-%d"),
                        is_headhunter_hint=is_hh,
                        ref_date=now_kst.replace(tzinfo=None),
                    )
                    results.extend(parsed_items)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
    except Exception as exc:
        print(f"[naver_imap] 수집 오류: {exc}")
    return results
