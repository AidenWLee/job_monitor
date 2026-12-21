#!/usr/bin/env python3
"""
기업조사 보조 CLI 스크립트.
특정 기업명 또는 공고 ID를 입력하면 다음 5가지를 요약해 data/companies.json에 저장하고 대시보드를 갱신한다:
  1) 기업 개요(업종·규모·설립·상장 여부)
  2) 업종 내 인지도와 근거
  3) 평균 연봉(상장사는 DART 사업보고서, 비영리는 공익법인 공시 우선, 출처·기준연도 표기)
  4) 경력 10년차 예상 연봉(범위·산정 근거·신뢰도 표기: VERIFIED / ESTIMATE / MISSING)
  5) 해당 포지션 관련 메모·주의점(최대 2줄)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv() -> None:
        pass

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from job_monitor.config import KST, MonitorConfig
from job_monitor.dashboard_builder import build_dashboard
from job_monitor.ledger_sync import load_jobs, save_json_atomic
from job_monitor.models import CompanyReport, normalize_text

REPORT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "overview": {"type": "STRING"},
        "reputation": {"type": "STRING"},
        "avg_salary": {"type": "STRING"},
        "avg_salary_source": {"type": "STRING"},
        "expected_10y_salary": {"type": "STRING"},
        "salary_confidence": {"type": "STRING", "enum": ["VERIFIED", "ESTIMATE", "MISSING"]},
        "position_memo": {"type": "STRING"},
    },
    "required": [
        "overview",
        "reputation",
        "avg_salary",
        "avg_salary_source",
        "expected_10y_salary",
        "salary_confidence",
        "position_memo",
    ],
}


def research_with_gemini(company_name: str, position_title: str, api_key: str, model_name: str) -> CompanyReport:
    today_str = datetime.now(KST).strftime("%Y-%m-%d")
    company_key = normalize_text(company_name)

    if not api_key:
        return CompanyReport(
            company_key=company_key,
            company_name=company_name,
            updated_at=today_str,
            overview="GEMINI_API_KEY 미설정 — 수동 확인 필요",
            reputation="미확인",
            avg_salary="미확인",
            avg_salary_source="미확인",
            expected_10y_salary="미확인",
            salary_confidence="MISSING",
            position_memo=f"{position_title or '해당 포지션'} — API 키 설정 후 재실행하세요.",
        )

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = f"""대상 기업: {company_name}
관심 포지션: {position_title or '경력 10년차 연구기획/전략/운영'}
기준일: {today_str}

다음 5가지를 한국어로 간결하고 사실 기반으로 작성해 JSON으로 반환하세요.
1) overview: 업종·규모·설립연도·상장 여부 (확인 불가 항목은 '미확인')
2) reputation: 업종 내 인지도와 근거
3) avg_salary & avg_salary_source: 평균 연봉 (상장사는 DART 사업보고서, 비영리는 공익법인 공시 우선. 출처와 기준연도를 반드시 표기, 확인 불가 시 '미확인')
4) expected_10y_salary & salary_confidence: 경력 10년차 예상 연봉 범위 및 산정 근거. 신뢰도는 공식 공시·검증 데이터 기반이면 VERIFIED, 동종업계/평균연봉 역산 추정이면 ESTIMATE, 근거 부족이면 MISSING.
5) position_memo: 10년차 비영리 과학재단 R&D 운영·전략기획 경력자 관점에서의 주의점·체크포인트 (최대 2줄).
"""
    resp = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=REPORT_SCHEMA,
            temperature=0.1,
        ),
    )
    data = json.loads(resp.text)
    return CompanyReport(
        company_key=company_key,
        company_name=company_name,
        updated_at=today_str,
        overview=data["overview"],
        reputation=data["reputation"],
        avg_salary=data["avg_salary"],
        avg_salary_source=data["avg_salary_source"],
        expected_10y_salary=data["expected_10y_salary"],
        salary_confidence=data["salary_confidence"],
        position_memo=data["position_memo"],
    )


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="기업조사 5항목 요약 CLI")
    parser.add_argument("--company", default="", help="조사할 기업명")
    parser.add_argument("--job-id", default="", help="data/jobs.json의 공고 ID")
    args = parser.parse_args()

    cfg = MonitorConfig.from_env()
    company_name = args.company.strip()
    position_title = ""

    if args.job_id:
        jobs = load_jobs(cfg.data_dir / "jobs.json")
        matched = next((j for j in jobs if j.id == args.job_id), None)
        if not matched:
            print(f"[오류] 공고 ID를 찾을 수 없습니다: {args.job_id}")
            sys.exit(1)
        company_name = company_name or (
            matched.inferred_client if matched.is_headhunter and "미특정" not in matched.inferred_client else matched.company
        )
        position_title = matched.title

    if not company_name:
        print("[오류] --company 또는 --job-id 중 하나를 입력해야 합니다.")
        sys.exit(1)

    report = research_with_gemini(company_name, position_title, cfg.gemini_api_key, cfg.gemini_model)

    comp_path = cfg.data_dir / "companies.json"
    existing = {}
    if comp_path.exists():
        existing = json.loads(comp_path.read_text(encoding="utf-8")).get("companies", {})
    existing[report.company_key] = report.to_dict()

    save_json_atomic(
        comp_path,
        {
            "updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
            "companies": existing,
        },
    )
    build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
