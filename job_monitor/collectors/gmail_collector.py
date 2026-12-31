from __future__ import annotations

import base64
import email
import os
from datetime import datetime

import requests

from ..config import KST
from ..models import RawJob
from ..security import assert_account_allowed, sanitize_external_text
from .email_digest_parser import extract_email_parts, parse_job_email

GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

DEFAULT_GMAIL_JOB_QUERY = (
    "-in:spam -in:trash -from:suhf.org "
    "(from:saramin.co.kr OR from:jobkorea.co.kr OR from:wanted.co.kr OR from:linkedin.com "
    "OR from:researchgate.net OR from:incruit.com OR from:rememberapp.co.kr OR from:ibric.org "
    "OR subject:(채용 OR 포지션 OR 헤드헌 OR 스카우트 OR 스마트매칭 OR 추천공고))"
)


def _refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        GMAIL_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def collect_gmail_jobs(
    account: str = "",
    client_id: str = "",
    client_secret: str = "",
    refresh_token: str = "",
    lookback_days: int | None = None,
    max_messages: int = 40,
) -> list[RawJob]:
    """개인 Gmail에서 채용 알림 메일(HTML 다이제스트 포함)을 읽기 전용 OAuth로 수집한다."""
    if not (client_id and client_secret and refresh_token):
        return []
    if account:
        assert_account_allowed(account)

    if lookback_days is None:
        lookback_days = int(os.getenv("GMAIL_LOOKBACK_DAYS", "4"))

    now_kst = datetime.now(KST)
    results: list[RawJob] = []
    try:
        token = _refresh_access_token(client_id, client_secret, refresh_token)
        headers = {"Authorization": f"Bearer {token}"}
        q = f"newer_than:{lookback_days}d {DEFAULT_GMAIL_JOB_QUERY}"
        list_resp = requests.get(
            f"{GMAIL_API_BASE}/messages",
            headers=headers,
            params={"q": q, "maxResults": max_messages},
            timeout=15,
        )
        list_resp.raise_for_status()
        messages = list_resp.json().get("messages", [])

        for item in messages:
            msg_id = item.get("id")
            if not msg_id:
                continue
            detail_resp = requests.get(
                f"{GMAIL_API_BASE}/messages/{msg_id}",
                headers=headers,
                params={"format": "raw"},
                timeout=15,
            )
            if detail_resp.status_code != 200:
                continue
            raw_b64 = detail_resp.json().get("raw", "")
            if not raw_b64:
                continue
            raw_bytes = base64.urlsafe_b64decode(raw_b64 + "===")
            msg = email.message_from_bytes(raw_bytes)
            subj = sanitize_external_text(str(msg.get("Subject", "")))
            sender = sanitize_external_text(str(msg.get("From", "")))
            if "suhf.org" in sender.lower():
                continue
            plain_body, html_body = extract_email_parts(msg)
            plain_clean = sanitize_external_text(plain_body)[:4000]
            hay = f"{subj} {sender}".lower()
            is_hh = any(k in hay for k in ("제안", "헤드헌", "서치펌", "스카우트"))

            results.extend(
                parse_job_email(
                    source_channel="Gmail(채용알림)",
                    sender=sender,
                    subject=subj,
                    plain_body=plain_clean,
                    html_body=html_body,
                    posted_date=now_kst.strftime("%Y-%m-%d"),
                    is_headhunter_hint=is_hh,
                    ref_date=now_kst.replace(tzinfo=None),
                )
            )
    except Exception as exc:
        print(f"[gmail_collector] 수집 오류: {exc}")
    return results
