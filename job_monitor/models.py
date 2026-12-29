from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Literal

FitTier = Literal["상", "중", "하"]
JobStatus = Literal["미정", "관심", "지원예정", "지원함", "패스", "마감"]
PassReason = Literal["", "직무무관", "자격·연차", "지역", "처우·시기", "기관"]
ConfidenceLevel = Literal["확인", "추정", "미확인", "VERIFIED", "ESTIMATE", "MISSING"]

VALID_STATUSES: tuple[str, ...] = ("미정", "관심", "지원예정", "지원함", "패스", "마감")
VALID_PASS_REASONS: tuple[str, ...] = ("직무무관", "자격·연차", "지역", "처우·시기", "기관")

LEGACY_STATUS_MAP = {"지원완료": "지원함"}
LEGACY_PASS_REASON_MAP = {
    "연차": "자격·연차",
    "처우": "처우·시기",
    "계약직": "처우·시기",
    "기타": "기관",
}


def normalize_status(status: str) -> str:
    return LEGACY_STATUS_MAP.get(status, status)


def normalize_pass_reason(reason: str) -> str:
    return LEGACY_PASS_REASON_MAP.get(reason, reason)


def normalize_confidence(conf: str) -> str:
    mapping = {
        "VERIFIED": "확인",
        "ESTIMATE": "추정",
        "MISSING": "미확인",
        "확인": "확인",
        "추정": "추정",
        "미확인": "미확인",
    }
    return mapping.get((conf or "").strip(), "미확인")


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
    deadline: str = ""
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
    position_level: str = "미확인"
    experience_req: str = "미확인"
    salary_info: str = "미확인"
    estimated_salary_8y: str = "미확인"
    estimated_salary_8y_min: int = 0
    # 하위 호환용 별칭 유지
    estimated_salary_10y: str = "미확인"
    estimated_salary_10y_min: int = 0
    salary_confidence: str = "미확인"  # 확인 | 추정 | 미확인
    salary_basis: str = ""
    deadline: str = "상시채용"
    first_seen_date: str = ""
    last_seen_date: str = ""
    is_new_today: bool = True

    # 자격 선확인 + 100점 평가 (직무 40, 장기경로 25, 직급·책임 20, 조건 15 / 상 75+, 중 50~74, 하 <50)
    qualification_met: str = "미확인"  # 충족 | 일부미달 | 미달 | 미확인
    qualification_note: str = ""
    score_role: int = 0        # 0~40
    score_career: int = 0      # 0~25
    score_level: int = 0       # 0~20
    score_condition: int = 0   # 0~15
    fit_tier: FitTier = "중"
    fit_score: int = 50
    pass_probability: str = "중"
    desirability: str = "중"
    track_tag: str = "기타"
    summary_lines: list[str] = field(default_factory=list)
    strength_point: str = ""
    risk_point: str = ""

    # 헤드헌팅 원청 추정
    is_headhunter: bool = False
    headhunter_firm: str = ""
    inferred_client: str = ""
    inferred_evidence: str = ""
    company_clues: str = ""

    # 링크 유형 및 차단/검증 상태
    link_type: str = "없음"          # 원문 | 검색 | 없음
    link_verified: bool = False
    link_blocked: bool = False
    link_status_note: str = ""
    is_expired: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "JobItem":
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        if "salary_confidence" in filtered:
            filtered["salary_confidence"] = normalize_confidence(filtered["salary_confidence"])
        if not filtered.get("estimated_salary_8y") and filtered.get("estimated_salary_10y"):
            filtered["estimated_salary_8y"] = filtered["estimated_salary_10y"]
        if not filtered.get("estimated_salary_8y_min") and filtered.get("estimated_salary_10y_min"):
            filtered["estimated_salary_8y_min"] = filtered["estimated_salary_10y_min"]
        return cls(**filtered)


@dataclass
class LedgerEntry:
    job_id: str
    fingerprint: str
    company: str
    title: str
    status: str = "미정"
    pass_reason: str = ""
    memo: str = ""
    status_updated_at: str = ""
    applied_at: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = normalize_status(d["status"])
        d["pass_reason"] = normalize_pass_reason(d["pass_reason"])
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "LedgerEntry":
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        if "status" in filtered:
            filtered["status"] = normalize_status(filtered["status"])
        if "pass_reason" in filtered:
            filtered["pass_reason"] = normalize_pass_reason(filtered["pass_reason"])
        return cls(**filtered)


@dataclass
class CompanyReport:
    company_key: str
    company_name: str
    updated_at: str
    overview: str                    # 1) 기관 개요(업종·규모·설립·상장 여부)
    reputation: str                  # 2) 업계 내 인지도와 근거
    avg_salary: str                  # 3) 평균 연봉(출처·기준연도 필수)
    avg_salary_source: str
    expected_8y_salary: str          # 4) 경력 8년차 예상 연봉(출처·기준연도·근거)
    salary_confidence: str = "미확인"  # 확인 | 추정 | 미확인
    position_memo: str = ""          # 5) 해당 포지션 관련 메모·주의점(최대 2줄)
    expected_8y_min: int = 0
    salary_sources: list[dict] = field(default_factory=list)  # 출처 간 20% 초과 차이 시 복수 출처 병기
    salary_divergence_note: str = ""
    # 하위 호환용 필드
    expected_10y_salary: str = ""
    expected_10y_min: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["salary_confidence"] = normalize_confidence(d["salary_confidence"])
        return d
