from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from .security import assert_account_allowed

KST = ZoneInfo("Asia/Seoul")

DEFAULT_NAVER_JOB_FOLDERS: tuple[str, ...] = (
    "C. Job&Headhunt",
    "INBOX",
    "Junk",
)

# 지원자 기준 프로필 (12 Career/커리어-이직-경력 원장.md 및 AI 지시문 반영)
CANDIDATE_PROFILE = {
    "experience_years": 11,
    "total_experience_years": 11,
    "management_experience_years": 8,
    "salary_reference_years": 11,
    "preferred_regions": "서울·판교·수도권(개포동 기준)",
    "home_base": "서울 강남구 개포동",
    "education": "생명과학/약학 석사 (고려대 식품생명공학 학사 · 경희대 나노의약생명과학 석사)",
    "core_background": (
        "서경배과학재단 사무국 총괄(2018.08~현재, 8년 5개월: R&D 연구지원 제도 설계·전주기 관리·심사·이사회·예산/감사·국제 컨퍼런스) "
        "+ 뉴라클사이언스 선임연구원(2018.04~06) + 한국뇌연구원 뇌질환연구부 연구원(2016.04~2018.01) "
        "+ 연세의료원 세브란스병원 암전이연구센터 연구원(2010.03~2011.03) + 개인 AI 업무 자동화 인프라 구축"
    ),
    "target_tracks": [
        "H1: 학술·연구지원 재단/기관 (연구기획·사업관리·학술지원·국제협력)",
        "H2: 바이오·제약·헬스케어 기업 (R&D 전략/운영·연구기획·경영기획·BD·RA·임상)",
        "H3: 과학 커뮤니케이션 / Medical Affairs (MA·MSL)",
        "H4: HR·기업문화·CSR·사회공헌 / AI×과학 신규 포지션",
    ],
    "contract_policy": "계약직은 원칙적으로 제외 대상이나, 핵심 적합 포지션은 '계약직' 배지로 별도 표시",
}

SEARCH_KEYWORDS_KR: tuple[str, ...] = (
    "연구기획",
    "R&D 전략",
    "R&D 운영",
    "학술지원",
    "사업관리",
    "바이오 BD",
    "제약 RA",
    "Medical Affairs",
    "기업문화",
    "CSR 사회공헌",
)

SITE_SEARCH_QUERIES: tuple[tuple[str, str], ...] = (
    ("SK그룹", 'site:skcareers.com ("연구기획" OR "경영기획" OR "R&D" OR "BD" OR "CSR" OR "인사")'),
    ("삼성그룹", 'site:samsungcareers.com ("연구기획" OR "R&D" OR "바이오" OR "사회공헌" OR "문화재단")'),
    ("LG그룹", 'site:careers.lg.com ("연구기획" OR "R&D" OR "경영기획" OR "바이오" OR "CSR")'),
    ("LinkedIn", 'site:linkedin.com/jobs/view ("Research Planning" OR "R&D Strategy" OR "Medical Affairs" OR "Program Director" OR "연구기획") Korea'),
    ("ResearchGate", 'site:researchgate.net/job ("Program Manager" OR "Research" OR "Science" OR "Grant")'),
    ("인크루트", 'site:job.incruit.com ("연구기획" OR "R&D" OR "바이오" OR "사업관리" OR "재단" OR "CSR")'),
    ("사람인", 'site:saramin.co.kr/zf_user/jobs ("연구기획" OR "R&D 전략" OR "바이오 BD" OR "학술지원" OR "재단")'),
    ("잡코리아", 'site:jobkorea.co.kr/Recruit/GI_Read ("연구기획" OR "R&D" OR "바이오" OR "학술" OR "사회공헌")'),
    ("리멤버", 'site:career.rememberapp.co.kr ("연구기획" OR "R&D" OR "BD" OR "Medical Affairs" OR "HR")'),
    ("unjobs", 'site:unjobs.org/vacancies ("Science" OR "Research" OR "Program" OR "Grant" OR "Health" OR "Korea" OR "Seoul")'),
    ("BRIC/Nature", '(site:ibric.org/bric/biojob OR site:nature.com/naturecareers) ("연구기획" OR "R&D" OR "Program Manager" OR "Grant" OR "바이오")'),
)


@dataclass
class MonitorConfig:
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    data_dir: Path = field(default_factory=lambda: Path("./data"))
    docs_dir: Path = field(default_factory=lambda: Path("./docs"))
    obsidian_job_dir: Path = field(default_factory=lambda: Path("../../19 Job"))

    mail_queue_path: str = "../../08 email/hermes_mail_tracker/docs/job_queue.json"
    mail_queue_url: str = ""
    mail_queue_github_token: str = ""

    naver_imap_enabled: bool = False
    naver_account: str = ""
    naver_app_password: str = ""
    naver_imap_host: str = "imap.naver.com"
    naver_imap_port: int = 993
    naver_folders: tuple[str, ...] = DEFAULT_NAVER_JOB_FOLDERS

    gmail_direct_enabled: bool = False
    gmail_account: str = ""
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""

    wanted_enabled: bool = True
    saramin_api_key: str = ""
    jobalio_enabled: bool = True

    serper_api_key: str = ""
    google_cse_api_key: str = ""
    google_cse_cx: str = ""

    dart_api_key: str = ""

    verify_links: bool = True
    export_obsidian: bool = False

    def validate(self) -> None:
        for acct in (self.naver_account, self.gmail_account):
            if acct:
                assert_account_allowed(acct)

    @classmethod
    def from_env(cls) -> "MonitorConfig":
        def _bool(name: str, default: bool) -> bool:
            raw = os.getenv(name)
            return default if raw is None else raw.strip().lower() in {"1", "true", "yes", "on"}

        cfg = cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            data_dir=Path(os.getenv("DATA_DIR", "./data")),
            docs_dir=Path(os.getenv("DOCS_DIR", "./docs")),
            obsidian_job_dir=Path(os.getenv("OBSIDIAN_JOB_DIR", "../../19 Job")),
            mail_queue_path=os.getenv("MAIL_QUEUE_PATH", "../../08 email/hermes_mail_tracker/docs/job_queue.json"),
            mail_queue_url=os.getenv("MAIL_QUEUE_URL", ""),
            mail_queue_github_token=os.getenv("MAIL_QUEUE_GITHUB_TOKEN", ""),
            naver_imap_enabled=_bool("NAVER_IMAP_ENABLED", False),
            naver_account=os.getenv("NAVER_ACCOUNT", ""),
            naver_app_password=os.getenv("NAVER_APP_PASSWORD", ""),
            naver_imap_host=os.getenv("NAVER_IMAP_HOST", "imap.naver.com"),
            naver_imap_port=int(os.getenv("NAVER_IMAP_PORT", "993")),
            gmail_direct_enabled=_bool("GMAIL_DIRECT_ENABLED", False),
            gmail_account=os.getenv("GMAIL_ACCOUNT", ""),
            gmail_client_id=os.getenv("GMAIL_CLIENT_ID", ""),
            gmail_client_secret=os.getenv("GMAIL_CLIENT_SECRET", ""),
            gmail_refresh_token=os.getenv("GMAIL_REFRESH_TOKEN", ""),
            wanted_enabled=_bool("WANTED_ENABLED", True),
            saramin_api_key=os.getenv("SARAMIN_API_KEY", ""),
            jobalio_enabled=_bool("JOBALIO_ENABLED", True),
            serper_api_key=os.getenv("SERPER_API_KEY", ""),
            google_cse_api_key=os.getenv("GOOGLE_CSE_API_KEY", ""),
            google_cse_cx=os.getenv("GOOGLE_CSE_CX", ""),
            dart_api_key=os.getenv("DART_API_KEY", ""),
            verify_links=_bool("VERIFY_LINKS", True),
            export_obsidian=_bool("EXPORT_OBSIDIAN", False),
        )
        cfg.validate()
        return cfg
