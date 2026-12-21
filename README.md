# 개인 맞춤형 채용 모니터링 · 모바일 관리보드 (`19 Job/job_monitor`)

`08 email/hermes_mail_tracker`가 분리 적재하는 `docs/job_queue.json`과 주요 채용 사이트(원티드·사람인·잡알리오·SK/삼성/LG·LinkedIn·ResearchGate)를 통합 수집하고, Gemini Structured Output으로 10년차 경력 기준 적합도·원청 추정을 수행해 모바일 웹 대시보드(GitHub Pages)로 배포하는 시스템입니다.

## 1. 로컬 배치 위치 (안 1 기준)
```bash
~/SpaceW/19 Job/job_monitor/
```
- `08 email/hermes_mail_tracker/docs/job_queue.json`을 읽기 전용으로 참조하므로 기존 메일 요약/보안 파이프라인에 영향을 주지 않습니다.
- 회사 메일(`suhf.org`)은 코드 레벨(`job_monitor/security.py`)에서 원천 차단됩니다.

## 2. 빠른 시작 (로컬 테스트)
```bash
cd "~/SpaceW/19 Job/job_monitor"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 1) 검수 테스트 실행 (8/8 통과 확인)
python3 -m unittest discover -s tests -v

# 2) API 키 없이 데모 대시보드 빌드 확인
python3 -m job_monitor.runner demo
# -> docs/index.html 브라우저로 열기

# 3) 실수집 실행
python3 -m job_monitor.runner daily

# 4) 기업조사 CLI 실행
python3 scripts/research_company.py --company "(주)인바디"
```

## 3. GitHub Secrets 목록 (Settings → Secrets and variables → Actions)
| 시크릿명 | 필수 여부 | 용도 |
| :--- | :---: | :--- |
| `GEMINI_API_KEY` | 필수 | Gemini Structured Output 분류·원청추정·기업조사 |
| `MAIL_QUEUE_URL` | 권장 | `hermes_mail_tracker` 리포지토리의 `docs/job_queue.json` Raw URL |
| `MAIL_QUEUE_GITHUB_TOKEN` | Private Repo 시 | `hermes_mail_tracker`가 비공개일 때 읽기용 PAT |
| `SARAMIN_API_KEY` | 권장 | 사람인 공식 Open API 키 |
| `SERPER_API_KEY` | 권장 | SK·삼성·LG·LinkedIn·ResearchGate `site:` 검색용 |
| `DART_API_KEY` | 선택 | 상장사 평균 연봉/공시 조사 보조 |
| `NAVER_ACCOUNT` / `NAVER_APP_PASSWORD` | 선택 | `hermes_mail_tracker` 미연동 시 네이버 직접 IMAP 조회용 |

## 4. GitHub Pages 배포 및 모바일 바로가기 연결
1. 새 Private/Public GitHub 리포지토리에 `job_monitor` 폴더를 푸시합니다.
2. **Settings → Pages → Source**에서 `Deploy from a branch` → Branch: `main`, Folder: `/docs`를 선택하고 저장합니다.
3. 배포된 `https://<아이디>.github.io/<리포지토리명>/` 주소를 전용 모바일 앱 바로가기 또는 스마트폰 홈 화면에 추가합니다(`manifest.webmanifest` 포함).
4. 모바일 대시보드 우측 상단 **[연동 설정]**에서 `owner/repo`와 Fine-grained PAT(`Contents: Read and Write`)를 1회 입력해 두면, 모바일에서 누른 **관심/지원예정/지원완료/패스** 상태가 `data/ledger.json`에 즉시 커밋되어 다음 날 오전 7시 자동 수집에 반영됩니다.
