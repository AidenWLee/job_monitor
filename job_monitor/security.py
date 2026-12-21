from __future__ import annotations

import re

# 회사 메일(SUHF)은 정책상 코드 레벨에서 원천 차단
FORBIDDEN_DOMAINS: frozenset[str] = frozenset({"suhf.org"})
FORBIDDEN_ACCOUNTS: frozenset[str] = frozenset({"wonil@suhf.org"})

SECRET_PATTERNS = [
    (re.compile(r"(AIza[0-9A-Za-z\-_]{30,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(ghp_[0-9A-Za-z]{20,}|github_pat_[0-9A-Za-z_]{20,})"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"(인증\s*(?:코드|번호)|OTP|passcode)\s*[:：\-]?\s*([A-Za-z0-9\-]{4,12})", re.IGNORECASE), r"\1: [REDACTED]"),
]

INJECTION_PATTERNS = [
    re.compile(r"(ignore\s+previous\s+instructions|system\s+prompt|이전\s*지시를\s*무시)", re.IGNORECASE),
]


class SecurityPolicyError(RuntimeError):
    """Raised when a forbidden account or unsafe operation is attempted."""


def assert_account_allowed(email_address: str) -> None:
    normalized = (email_address or "").strip().lower()
    if normalized in FORBIDDEN_ACCOUNTS:
        raise SecurityPolicyError(f"접근 금지 계정입니다: {normalized}")
    if "@" in normalized:
        domain = normalized.split("@", 1)[1]
        if domain in FORBIDDEN_DOMAINS:
            raise SecurityPolicyError(f"접근 금지 도메인입니다: {domain}")


def redact_secrets(text: str) -> str:
    cleaned = text or ""
    for pat, repl in SECRET_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    return cleaned


def sanitize_external_text(text: str) -> str:
    safe = redact_secrets(text)
    for pat in INJECTION_PATTERNS:
        safe = pat.sub("[외부 텍스트]", safe)
    return safe
