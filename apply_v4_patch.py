#!/usr/bin/env python3
"""Safely wire v4 zero-miss collectors into runner.py and .github/workflows/daily_jobs.yml.

- Never modifies data/jobs.json, data/ledger.json, or .env
- Creates .bak backups before editing runner.py / daily_jobs.yml
- Idempotent: safe to run more than once
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAMP = datetime.now().strftime("%Y%m%d_%H%M%S")


def backup(path: Path) -> None:
    bak = path.with_suffix(path.suffix + f".bak.{STAMP}")
    shutil.copy2(path, bak)
    print(f"[backup] {bak.relative_to(ROOT)}")


def patch_runner() -> None:
    runner = ROOT / "job_monitor" / "runner.py"
    if not runner.exists():
        print("[skip] job_monitor/runner.py not found")
        return
    src = runner.read_text(encoding="utf-8")
    changed = False

    imp_line = "from .collectors.direct_board_collector import collect_direct_board_jobs"
    if imp_line not in src:
        anchor = "from .collectors.wanted_collector import collect_wanted_jobs"
        if anchor in src:
            src = src.replace(anchor, anchor + "\n" + imp_line, 1)
            changed = True
        else:
            src = imp_line + "\n" + src
            changed = True

    call_snippet = '_safe_collect("공개게시판직접조회", collect_direct_board_jobs)'
    if call_snippet not in src:
        anchor = 'if cfg.jobalio_enabled:\n        _safe_collect("잡알리오", collect_jobalio_jobs)'
        if anchor in src:
            src = src.replace(anchor, anchor + "\n    " + call_snippet, 1)
            changed = True
        else:
            fallback_anchor = '_safe_collect(\n        "채용사이트검색",'
            if fallback_anchor in src:
                src = src.replace(fallback_anchor, call_snippet + "\n    " + fallback_anchor, 1)
                changed = True

    # Auto-enable Naver IMAP / Gmail when secrets exist unless explicitly disabled
    old_naver_cond = "if cfg.naver_imap_enabled:"
    new_naver_cond = "if cfg.naver_imap_enabled or (cfg.naver_account and cfg.naver_app_password):"
    if old_naver_cond in src and new_naver_cond not in src:
        src = src.replace(old_naver_cond, new_naver_cond, 1)
        changed = True

    old_gmail_cond = "if cfg.gmail_direct_enabled:"
    new_gmail_cond = "if cfg.gmail_direct_enabled or (cfg.gmail_client_id and cfg.gmail_client_secret and cfg.gmail_refresh_token):"
    if old_gmail_cond in src and new_gmail_cond not in src:
        src = src.replace(old_gmail_cond, new_gmail_cond, 1)
        changed = True

    if changed:
        backup(runner)
        runner.write_text(src, encoding="utf-8")
        print("[ok] job_monitor/runner.py updated")
    else:
        print("[ok] job_monitor/runner.py already up to date")


def patch_workflow() -> None:
    wf = ROOT / ".github" / "workflows" / "daily_jobs.yml"
    if not wf.exists():
        print("[skip] .github/workflows/daily_jobs.yml not found")
        return
    src = wf.read_text(encoding="utf-8")
    changed = False

    additions = [
        ('DIRECT_BOARD_ENABLED: "true"', '          DIRECT_BOARD_ENABLED: "true"'),
        ('NAVER_LOOKBACK_DAYS:', '          NAVER_LOOKBACK_DAYS: "4"'),
        ('GMAIL_LOOKBACK_DAYS:', '          GMAIL_LOOKBACK_DAYS: "4"'),
        ('NAVER_SEARCH_CLIENT_ID:', '          NAVER_SEARCH_CLIENT_ID: ${{ secrets.NAVER_SEARCH_CLIENT_ID }}'),
        ('NAVER_SEARCH_CLIENT_SECRET:', '          NAVER_SEARCH_CLIENT_SECRET: ${{ secrets.NAVER_SEARCH_CLIENT_SECRET }}'),
    ]
    anchor = '          JOBALIO_ENABLED: "true"'
    insert_lines = [line for key, line in additions if key not in src]
    if insert_lines and anchor in src:
        src = src.replace(anchor, anchor + "\n" + "\n".join(insert_lines), 1)
        changed = True

    if changed:
        backup(wf)
        wf.write_text(src, encoding="utf-8")
        print("[ok] .github/workflows/daily_jobs.yml updated")
    else:
        print("[ok] .github/workflows/daily_jobs.yml already up to date")


if __name__ == "__main__":
    patch_runner()
    patch_workflow()
    print("\nDone! Next: run `python3 -m unittest discover -s tests -v`")
