from __future__ import annotations

import base64
import re
from datetime import datetime

import requests

from ..config import KST
from ..models import RawJob
from ..security import assert_account_allowed, sanitize_external_text

URL_RE = re.compile(r"https?://[^\s\)\]><']+")


def _refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        "https://oauth2.googleapis.com/token",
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
    account: str,
    client_id: str,
    client_secret: str,
    refresh_token: str,
    newer_than: str = "2d",
) -> list[RawJob]:
    """Gmail에서 LinkedIn/원티드/ResearchGate/헤드헌팅 메일을 직접 조회한다(선택)."""
    if not (account and client_id and client_secret and refresh_token):
        return []
    assert_account_allowed(account)

    results: list[RawJob] = []
    try:
        token = _refresh_access_token(client_id, client_secret, refresh_token)
        headers = {"Authorization": f"Bearer {token}"}
        query = f'(from:linkedin OR from:wanted OR from:researchgate OR subject:(채용 OR 포지션 OR 헤드헌)) newer_than:{newer_than}'
        list_resp = requests.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            headers=headers,
            params={"q": query, "maxResults": 30},
            timeout=15,
        )
        list_resp.raise_for_status()
        for m in list_resp.json().get("messages", []):
            detail = requests.get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}",
                headers=headers,
                params={"format": "full"},
                timeout=15,
            ).json()
            hdrs = {h["name"].lower(): h["value"] for h in detail.get("payload", {}).get("headers", [])}
            subj = sanitize_external_text(hdrs.get("subject", ""))
            sender = sanitize_external_text(hdrs.get("from", ""))
            snippet = sanitize_external_text(detail.get("snippet", ""))
            body_text = snippet
            for part in detail.get("payload", {}).get("parts", []):
                if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                    raw_b = base64.urlsafe_b64decode(part["body"]["data"] + "==")
                    body_text = sanitize_external_text(raw_b.decode("utf-8", errors="replace"))[:1500]
                    break
            urls = URL_RE.findall(body_text)
            is_hh = any(k in f"{subj} {sender}".lower() for k in ("헤드헌", "서치펌", "포지션 제안", "recruiter"))
            results.append(
                RawJob(
                    source_channel="Gmail",
                    title=subj,
                    company="" if is_hh else sender,
                    url=urls[0] if urls else "",
                    posted_date=datetime.now(KST).strftime("%Y-%m-%d"),
                    raw_text=f"발신: {sender}\n제목: {subj}\n내용: {body_text[:1000]}",
                    is_headhunter=is_hh,
                    headhunter_firm=sender if is_hh else "",
                )
            )
    except Exception as exc:
        print(f"[gmail] 수집 오류: {exc}")
    return results
