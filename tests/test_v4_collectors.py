from __future__ import annotations

import unittest
from datetime import datetime

from job_monitor.collectors.direct_board_collector import (
    parse_jobkorea_search_html,
    parse_saramin_search_html,
)
from job_monitor.collectors.email_digest_parser import (
    extract_best_deadline,
    is_noise_link,
    parse_job_email,
)
from job_monitor.collectors.naver_imap_collector import encode_imap_utf7
from job_monitor.collectors.search_collector import build_watchlist_queries


class TestV4Collectors(unittest.TestCase):
    def test_imap_utf7_encoding_fixes_ampersand_and_korean(self) -> None:
        self.assertEqual(encode_imap_utf7("C. Job&Headhunt"), "C. Job&-Headhunt")
        self.assertEqual(encode_imap_utf7("INBOX"), "INBOX")
        kr = encode_imap_utf7("청구·결제")
        self.assertTrue(kr.startswith("&") and kr.endswith("-"))

    def test_deadline_correction_picks_latest_valid_date(self) -> None:
        text = "사람인 목록 수정일 12/14 기준 01/03(일)까지 접수 중(이전 12/16 표기는 원문에서 정정)."
        ref = datetime(2026, 12, 31)
        self.assertEqual(extract_best_deadline(text, ref_date=ref), "2027-01-03")

    def test_html_digest_expands_multiple_jobs_and_blocks_noise(self) -> None:
        sample_html = """
        <html><body>
          <h2>오늘의 맞춤 채용공고</h2>
          <a href="https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=50123456">
            [SK바이오팜] 채용 담당자(HRM·기업문화) ~01/03
          </a>
          <a href="https://www.wanted.co.kr/wd/245678">
            삼성바이오로직스 - R&D 전략기획 매니저
          </a>
          <a href="https://www.saramin.co.kr/unsubscribe?id=999">수신거부</a>
          <a href="https://suhf.org/internal/job">내부 공고</a>
        </body></html>
        """
        jobs = parse_job_email(
            source_channel="네이버메일(C. Job&Headhunt)",
            sender="사람인 <noreply@saramin.co.kr>",
            subject="[사람인] 맞춤 채용공고 2건",
            plain_body="",
            html_body=sample_html,
            posted_date="2026-12-31",
            ref_date=datetime(2026, 12, 31),
        )
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0].company, "SK바이오팜")
        self.assertIn("HRM", jobs[0].title)
        self.assertEqual(jobs[0].deadline, "2027-01-03")
        self.assertEqual(jobs[1].company, "삼성바이오로직스")
        self.assertTrue(is_noise_link("https://suhf.org/internal/job", "내부 공고"))

    def test_suhf_sender_is_blocked(self) -> None:
        jobs = parse_job_email(
            source_channel="네이버메일(INBOX)",
            sender="admin@suhf.org",
            subject="내부 공지",
            plain_body="https://www.wanted.co.kr/wd/12345",
            html_body="",
            posted_date="2026-12-31",
        )
        self.assertEqual(jobs, [])

    def test_saramin_and_jobkorea_direct_html_parsers(self) -> None:
        saramin_html = """
        <div class="item_recruit">
          <h2 class="job_tit"><a href="/zf_user/jobs/relay/view?rec_idx=99999">채용 담당자(HRM·기업문화)</a></h2>
          <div class="corp_name"><a>SK바이오팜</a></div>
          <div class="job_date"><span class="date">~ 01/03(일)</span></div>
          <div class="job_condition">
            <span>경기 성남시 분당구</span><span>경력 5~10년</span><span>대졸이상</span><span>정규직</span>
          </div>
        </div>
        """
        s_jobs = parse_saramin_search_html(saramin_html, "SK바이오팜", "2026-12-31")
        self.assertEqual(len(s_jobs), 1)
        self.assertEqual(s_jobs[0].company, "SK바이오팜")
        self.assertIn("rec_idx=99999", s_jobs[0].url)

        jk_html = """
        <article>
          <a href="/Recruit/Co_Read/C/12345">유한양행</a>
          <a href="/Recruit/GI_Read/777777">바이오 사업개발(BD) 경력 채용</a>
          <span>~01/15</span>
        </article>
        """
        j_jobs = parse_jobkorea_search_html(jk_html, "바이오 사업개발", "2026-12-31")
        self.assertEqual(len(j_jobs), 1)
        self.assertEqual(j_jobs[0].company, "유한양행")
        self.assertIn("GI_Read/777777", j_jobs[0].url)

    def test_watchlist_queries_generated(self) -> None:
        queries = build_watchlist_queries()
        self.assertGreaterEqual(len(queries), 3)
        self.assertTrue(any("SK바이오팜" in q for _, q in queries))


if __name__ == "__main__":
    unittest.main()
