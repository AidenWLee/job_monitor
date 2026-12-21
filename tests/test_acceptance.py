from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from job_monitor.dashboard_builder import build_dashboard
from job_monitor.gemini_analyzer import analyze_job_with_gemini
from job_monitor.ledger_sync import merge_and_sync, save_json_atomic
from job_monitor.models import JobItem, LedgerEntry, RawJob, make_fingerprint
from job_monitor.obsidian_exporter import export_obsidian_triage_note
from job_monitor.security import SecurityPolicyError, assert_account_allowed, redact_secrets


class AcceptanceTests(unittest.TestCase):
    def test_1_company_email_hard_blocked(self) -> None:
        with self.assertRaises(SecurityPolicyError):
            assert_account_allowed("wonil@suhf.org")
        with self.assertRaises(SecurityPolicyError):
            assert_account_allowed("anyone@suhf.org")

    def test_2_duplicate_jobs_merged_preserving_channels_and_urls(self) -> None:
        r1 = RawJob(source_channel="원티드", company="(주)인바디", title="연구기획 경력", url="https://wanted.co.kr/wd/1")
        r2 = RawJob(source_channel="메일(Naver)", company="인바디", title="연구기획 경력", url="https://saramin.co.kr/1")
        j1 = analyze_job_with_gemini(r1, api_key="", today_str="2026-12-20")
        j2 = analyze_job_with_gemini(r2, api_key="", today_str="2026-12-20")
        active, _, stats = merge_and_sync([], [j1, j2], {}, today_str="2026-12-20")
        self.assertEqual(len(active), 1)
        self.assertEqual(stats["merged_duplicates"], 1)
        self.assertIn("원티드", active[0].channels)
        self.assertIn("메일(Naver)", active[0].channels)
        self.assertIn("https://saramin.co.kr/1", active[0].extra_urls)

    def test_3_expired_jobs_auto_closed_and_excluded(self) -> None:
        r_exp = RawJob(source_channel="사람인", company="A사", title="R&D 기획", deadline="2026-12-19")
        r_ok = RawJob(source_channel="사람인", company="B사", title="R&D 기획", deadline="2026-12-25")
        j_exp = analyze_job_with_gemini(r_exp, api_key="", today_str="2026-12-20")
        j_ok = analyze_job_with_gemini(r_ok, api_key="", today_str="2026-12-20")
        active, ledger, stats = merge_and_sync([], [j_exp, j_ok], {}, today_str="2026-12-20")
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].company, "B사")
        self.assertEqual(stats["auto_expired"], 1)
        self.assertEqual(ledger[j_exp.id].status, "마감")

    def test_4_new_today_demotes_next_day(self) -> None:
        r1 = RawJob(source_channel="원티드", company="뷰노", title="연구기획", deadline="상시채용")
        j1 = analyze_job_with_gemini(r1, api_key="", today_str="2026-12-19")
        day1, ledger, _ = merge_and_sync([], [j1], {}, today_str="2026-12-19")
        self.assertTrue(day1[0].is_new_today)

        day2, _, _ = merge_and_sync(day1, [], ledger, today_str="2026-12-20")
        self.assertFalse(day2[0].is_new_today)

    def test_5_passed_job_suppressed_but_same_company_other_role_kept(self) -> None:
        r_pass = RawJob(source_channel="사람인", company="SK바이오사이언스", title="품질보증(QA)", deadline="2026-12-30")
        r_other = RawJob(source_channel="사람인", company="SK바이오사이언스", title="경영기획", deadline="2026-12-30")
        j_pass = analyze_job_with_gemini(r_pass, api_key="", today_str="2026-12-20")
        j_other = analyze_job_with_gemini(r_other, api_key="", today_str="2026-12-20")
        ledger = {
            j_pass.id: LedgerEntry(
                job_id=j_pass.id,
                fingerprint=j_pass.fingerprint,
                company=j_pass.company,
                title=j_pass.title,
                status="패스",
                pass_reason="직무무관",
                status_updated_at="2026-12-19",
            )
        }
        active, _, stats = merge_and_sync([], [j_pass, j_other], ledger, today_str="2026-12-20")
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].title, "경영기획")
        self.assertEqual(stats["suppressed_passed_or_closed"], 1)

    def test_6_headhunter_insufficient_clues_not_hallucinated(self) -> None:
        raw = RawJob(
            source_channel="네이버메일(C. Job&Headhunt)",
            title="포지션 제안드립니다",
            is_headhunter=True,
            headhunter_firm="서치펌A",
            raw_text="경력직 채용 제안드립니다.",
        )
        item = analyze_job_with_gemini(raw, api_key="", today_str="2026-12-20")
        self.assertEqual(item.inferred_client, "미특정(단서 부족)")

    def test_7_secrets_redacted(self) -> None:
        text = "key=AIzaSyA123456789012345678901234567890123 token=ghp_1234567890123456789012"
        cleaned = redact_secrets(text)
        self.assertNotIn("AIzaSyA", cleaned)
        self.assertNotIn("ghp_12345", cleaned)

    def test_8_dashboard_and_obsidian_export(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data_dir = root / "data"
            docs_dir = root / "docs"
            obs_dir = root / "19 Job"
            r = RawJob(source_channel="원티드", company="인바디", title="연구기획", url="https://example.com/1")
            j = analyze_job_with_gemini(r, api_key="", today_str="2026-12-20")
            save_json_atomic(data_dir / "jobs.json", {"updated_at_kst": "2026-12-20 07:00 KST", "jobs": [j.to_dict()]})
            save_json_atomic(data_dir / "ledger.json", {"updated_at_kst": "2026-12-20 07:00 KST", "entries": {}})

            html_path = build_dashboard(data_dir, docs_dir)
            self.assertTrue(html_path.exists())
            self.assertTrue((docs_dir / "manifest.webmanifest").exists())
            self.assertIn("채용 모니터링 보드", html_path.read_text(encoding="utf-8"))

            obs_path = export_obsidian_triage_note(obs_dir, [j], {})
            self.assertTrue(obs_path.exists())
            self.assertIn("인바디", obs_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
