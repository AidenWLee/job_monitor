from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Literal

FitTier = Literal["상", "중", "하"]
JobStatus = Literal["미정", "관심", "지원예정", "지원완료", "패스", "마감"]
PassReason = Literal["", "직무무관", "연차", "지역", "처우", "기관", "계약직", "기타"]
ConfidenceLevel = Literal["VERIFIED", "ESTIMATE", "MISSING"]

VALID_STATUSES: tuple[str, ...] = ("미정", "관심", "지원예정", "지원완료", "패스", "마감")
VALID_PASS_REASONS: tuple[str, ...] = ("직무무관", "연차", "지역", "처우", "기관", "계약직", "기타")


def normalize_text(text: str) -> str:
    s = (text or "").lower().strip()
    s = re.sub(r"\(주\)|주식회사|\(재\)|재단법인|inc\.?|ltd\.?|corp\.?", "", s)
    s = re.sub(r"[^0-9a-z가-힣]+", "", s)
    return s


def make_fingerprint(company: str, title: str, canonical_url: str = "") -> str:
    comp_norm = normalize_text(company)
    title_norm = normalize_text(title)
    if comp_norm and title_norm:
        key = f"{comp_norm}::{title_norm}"
    elif canonical_url:
        key = f"url::{canonical_url.split('?')[0].rstrip('/').lower()}"
    else:
        key = f"raw::{title_norm}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


@dataclass
class RawJob:
    source_channel: str
    title: str
    company: str = ""
    url: str = ""
    location: str = ""
    employment_type: str = ""
    experience_req: str = ""
    deadline: str = ""  # YYYY-MM-DD or 상시채용 or 미확인
    posted_date: str = ""
    raw_text: str = ""
    is_headhunter: bool = False
    headhunter_firm: str = ""


@dataclass
class JobItem:
    id: str
    fingerprint: str
    company: str
    title: str
    url: str
    extra_urls: list[str] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)
    location: str = "미확인"
    employment_type: str = "정규직"
    is_contract: bool = False
    position_level: str = "미기재"
    experience_req: str = "미확인"
    salary_info: str = "회사내규/미기재"
    estimated_salary_10y: str = "미확인"
    estimated_salary_10y_min: int = 0  # 만원 단위 정수 (정렬용)
    salary_confidence: str = "MISSING"  # VERIFIED | ESTIMATE | MISSING
    salary_basis: str = ""
    deadline: str = "상시채용"  # YYYY-MM-DD | 상시채용 | 미확인
    first_seen_date: str = ""   # YYYY-MM-DD (KST)
    last_seen_date: str = ""    # YYYY-MM-DD (KST)
    is_new_today: bool = True

    # AI 분류 및 분석 결과
    fit_tier: FitTier = "중"
    fit_score: int = 50
    pass_probability: str = "중"      # 합격 가능성 (상/중/하)
    desirability: str = "중"          # 선호도 (상/중/하)
    track_tag: str = "H2"             # H1~H4
    summary_lines: list[str] = field(default_factory=list)
    strength_point: str = ""
    risk_point: str = ""

    # 헤드헌팅 원청 추정
    is_headhunter: bool = False
    headhunter_firm: str = ""
    inferred_client: str = ""         # 추정 기업명 또는 "미특정(단서 부족)"
    inferred_evidence: str = ""
    company_clues: str = ""           # 원문 하단 기업정보(주소/매출/규모 등) 요약

    # 링크 검증 결과
    link_verified: bool = False
    link_status_note: str = ""
    is_expired: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "JobItem":
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


@dataclass
class LedgerEntry:
    job_id: str
    fingerprint: str
    company: str
    title: str
    status: JobStatus = "미정"
    pass_reason: PassReason = ""
    memo: str = ""
    status_updated_at: str = ""   # YYYY-MM-DD (회신/진행 경과일 계산 기준)
    applied_at: str = ""          # YYYY-MM-DD (지원완료일)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LedgerEntry":
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


@dataclass
class CompanyReport:
    company_key: str
    company_name: str
    updated_at: str
    overview: str                    # 1) 기업 개요(업종·규모·설립·상장 여부)
    reputation: str                  # 2) 업종 내 인지도와 근거
    avg_salary: str                  # 3) 평균 연봉(출처·기준연도 표기)
    avg_salary_source: str
    expected_10y_salary: str         # 4) 경력 10년차 예상 연봉(범위·산정 근거)
    salary_confidence: ConfidenceLevel = "MISSING"
    position_memo: str = ""          # 5) 해당 포지션 관련 메모·주의점(최대 2줄)
    expected_10y_min: int = 0        # 만원 단위 정수 (기업 보드 정렬용)

    def to_dict(self) -> dict:
        return asdict(self)
