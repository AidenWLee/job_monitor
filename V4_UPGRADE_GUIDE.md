# job_monitor v4 Zero-Miss 업그레이드 패치 가이드

이 패치는 기존 `data/jobs.json`, `data/ledger.json`, `.env`를 **절대 덮어쓰지 않고** 아래 4가지 누락 방지 계층을 추가합니다.

1. **네이버 메일 IMAP UTF-7 수정 + HTML 다이제스트 전체 분해**
   - `C. Job&Headhunt`의 `&` 문자를 RFC 3501 Modified UTF-7(`C. Job&-Headhunt`)로 자동 인코딩해 폴더 열기 실패를 해결했습니다.
   - 사람인·잡코리아·원티드·링크드인·인크루트·리멤버 등의 **HTML 다이제스트 메일 1통 안의 공고 10~25건을 전부 개별 공고로 분해**해 수집합니다.
2. **Gmail 채용 알림 HTML 다이제스트 분해**
   - `GMAIL_REFRESH_TOKEN` 시크릿이 등록되어 있으면 개인 Gmail(`rocknrollbb@gmail.com`)의 원티드·링크드인·ResearchGate·헤드헌팅 알림도 자동 수집합니다(`suhf.org`·스팸함 제외).
3. **구글 검색 누락 보완: 공개 게시판 직접 조회 + 원티드 확장 API**
   - 사람인·잡코리아 공개 검색 페이지(차단 시 우회 없이 즉시 중단)와 원티드 공개 API v4(`연구기획`, `R&D 전략`, `HRM`, `기업문화`, `CSR`, `바이오 사업개발` 등)를 직접 조회합니다.
4. **관심 기업 30일(`qdr:m`) 집중 검색 + 네이버 검색 API(선택)**
   - `config/watchlist_companies.json`에 등록된 핵심 기업(SK바이오팜·SK바이오사이언스·삼성바이오·LG화학·유한양행·한미약품·연구재단 등)은 기존 7일(`qdr:w`)이 아닌 **30일(`qdr:m`) 범위**로 검색해, 2~3주 전 등록되어 마감일이 연장·정정된 공고도 놓치지 않습니다.

## 적용 명령어 (로컬 PC)

```bash
cd "$HOME/SpaceW/19 Job/job_monitor"
unzip -o ~/Downloads/job_monitor_v4_patch.zip -d .
python3 apply_v4_patch.py
python3 -m unittest discover -s tests -v
git add config/ job_monitor/ tests/ .github/workflows/daily_jobs.yml apply_v4_patch.py V4_UPGRADE_GUIDE.md
git commit -m "feat(v4): zero-miss naver/gmail html digest, direct board & watchlist collectors"
git push origin main
```

## GitHub Secrets 등록 (Settings → Secrets and variables → Actions)

- **네이버 메일(강력 권장)**: `NAVER_ACCOUNT` (`wonil_n@naver.com`), `NAVER_APP_PASSWORD` (기존 앱 비밀번호)
- **Gmail(권장)**: `GMAIL_ACCOUNT` (`rocknrollbb@gmail.com`), `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` (로컬 `hermes_mail_tracker/.env` 값 그대로 재사용)
- **네이버 검색 API(선택, 무료 일 25,000건)**: `NAVER_SEARCH_CLIENT_ID`, `NAVER_SEARCH_CLIENT_SECRET`
