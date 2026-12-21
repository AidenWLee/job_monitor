from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .config import KST
from .models import JobItem, LedgerEntry


def export_obsidian_triage_note(
    obsidian_job_dir: Path,
    jobs: list[JobItem],
    ledger: dict[str, LedgerEntry],
    run_time_kst: datetime | None = None,
) -> Path:
    """
    12 Career/커리어-이직-AI 지시문.md 규칙에 맞춰 19 Job/채용-1차판정-YYYY_MMDD.md를 생성한다.
    기존 노트(진행현황, 심층분석 등)는 수정하지 않는다.
    """
    now = run_time_kst or datetime.now(KST)
    obsidian_job_dir.mkdir(parents=True, exist_ok=True)
    target = obsidian_job_dir / f"채용-1차판정-{now.strftime('%Y_%m%d')}.md"

    tier_map = {"상": "A", "중": "B", "하": "C"}
    lines = [
        "---",
        f"date: {now.strftime('%Y-%m-%d')}",
        f'updated: "{now.strftime("%H:%M")}"',
        "tags:",
        "  - jd",
        "  - 채용1차판정",
        "---",
        f"# 채용 1차 판정 ({now.strftime('%Y-%m-%d')})",
        "",
        f"오늘 신규: {sum(1 for j in jobs if j.is_new_today)}건 · 전체 활성: {len(jobs)}건",
        "",
        "| 공고 | 요약 | 등급 | 가장 큰 강점 | 가장 큰 리스크 | 판정 |",
        "|---|---|---|---|---|---|",
    ]

    for j in jobs[:40]:
        entry = ledger.get(j.id)
        status = entry.status if entry else "미정"
        grade = tier_map.get(j.fit_tier, "B")
        client_note = f" (추정원청: {j.inferred_client})" if j.is_headhunter and j.inferred_client else ""
        title_cell = f"[{j.company} / {j.title}{client_note}]({j.url})" if j.url else f"{j.company} / {j.title}{client_note}"
        summary_cell = (j.summary_lines[0] if j.summary_lines else "").replace("|", "/")
        lines.append(
            f"| {title_cell} | {summary_cell} | {grade}({j.fit_tier}) | "
            f"{(j.strength_point or '-').replace('|', '/')} | {(j.risk_point or '-').replace('|', '/')} | {status} |"
        )

    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
