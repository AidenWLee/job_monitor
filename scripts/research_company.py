#!/usr/bin/env python3
"""
기관·기업 정보 조사 CLI 스크립트.
특정 기관명 또는 공고 ID를 입력하면 웹 검색(Serper) + Gemini로 다음 5가지를 요약해
data/companies.json에 저장하고 대시보드를 갱신한다:
  1) 기관 개요(업종·규모·설립·상장 여부)
  2) 업계 내 인지도와 근거
  3) 평균 연봉(출처·기준연도 필수, 출처 간 20% 초과 차이 시 복수 출처 모두 표시)
  4) 경력 11년차 예상 연봉(범위·산정 근거·신뢰도: 확인/추정/미확인)
  5) 해당 포지션 관련 메모·주의점(최대 2줄)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import requests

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
from job_monitor.models import CompanyReport, normalize_confidence, normalize_text

REPORT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "overview": {"type": "STRING"},
        "reputation": {"type": "STRING"},
        "avg_salary": {"type": "STRING"},
        "avg_salary_source": {"type": "STRING"},
        "expected_8y_salary": {"type": "STRING"},
        "expected_8y_min": {"type": "INTEGER"},
        "salary_confidence": {"type": "STRING", "enum": ["확인", "추정", "미확인"]},
        "salary_sources": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "source": {"type": "STRING"},
                    "year": {"type": "STRING"},
                    "amount": {"type": "STRING"},
                    "amount_manwon": {"type": "INTEGER"},
                },
                "required": ["source", "year", "amount", "amount_manwon"],
            },
        },
        "position_memo": {"type": "STRING"},
    },
    "required": [
        "overview",
        "reputation",
        "avg_salary",
        "avg_salary_source",
        "expected_8y_salary",
        "expected_8y_min",
        "salary_confidence",
        "salary_sources",
        "position_memo",
    ],
}


def _fetch_web_evidence(company_name: str, serper_api_key: str) -> str:
    if not serper_api_key:
        return ""
    snippets: list[str] = []
    queries = [
        f'"{company_name}" 평균 연봉 DART 공익법인 공시 국민연금 크레딧잡',
        f'"{company_name}" 기관 기업 개요 매출 사원수 설립 상장',
    ]
    for q in queries:
        try:
            resp = requests.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": serper_api_key, "Content-Type": "application/json"},
                json={"q": q, "gl": "kr", "hl": "ko", "num": 5},
                timeout=12,
            )
            resp.raise_for_status()
            for item in resp.json().get("organic", [])[:5]:
                snippets.append(f"- {item.get('title', '')}: {item.get('snippet', '')} ({item.get('link', '')})")
        except Exception:
            continue
    return "\n".join(snippets)[:3200]


def _parse_min_salary(text: str) -> int:
    m = re.search(r"(\d{1,2}),?(\d{3})\s*만", text or "")
    if m:
        return int(m.group(1) + m.group(2))
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*억", text or "")
    if m2:
        return int(float(m2.group(1)) * 10000)
    return 0


def _check_divergence(sources: list[dict]) -> str:
    vals = [int(s.get("amount_manwon") or 0) for s in sources if int(s.get("amount_manwon") or 0) > 0]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    if lo > 0 and (hi - lo) / lo > 0.20:
        pct = round(((hi - lo) / lo) * 100)
        return f"출처 간 연봉 차이 {pct}% (20% 초과) — 모든 출처를 함께 표기합니다."
    return ""


def research_with_gemini(
    company_name: str,
    position_title: str,
    api_key: str,
    model_name: str,
    serper_api_key: str = "",
) -> CompanyReport:
    today_str = datetime.now(KST).strftime("%Y-%m-%d")
    company_key = normalize_text(company_name)

    if not api_key:
        return CompanyReport(
            company_key=company_key,
            company_name=company_name,
            updated_at=today_str,
            overview="미확인 (API 키 미설정)",
            reputation="미확인",
            avg_salary="미확인",
            avg_salary_source="미확인",
            expected_8y_salary="미확인",
            salary_confidence="미확인",
            position_memo=f"{position_title or '해당 포지션'} — API 키 설정 후 재실행 필요.",
            expected_8y_min=0,
        )

    evidence = _fetch_web_evidence(company_name, serper_api_key)

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = f"""대상 기관/기업: {company_name}
관심 포지션: {position_title or '경력 11년차(관리 8년) 연구기획/전략/운영'}
기준일: {today_str}

[웹 검색 참고 근거]
{evidence or '(검색 결과 없음 — 확인되지 않은 수치는 절대 지어내지 말고 미확인으로 표기)'}

다음 5가지를 한국어로 간결하고 사실 기반으로 작성해 JSON으로 반환하세요.
1) overview: 업종·규모·설립연도·상장 여부 (확인 불가 항목은 '미확인')
2) reputation: 업계 내 인지도와 근거 (확인 불가 시 '미확인')
3) avg_salary, avg_salary_source, salary_sources:
   - 평균 연봉은 상장사 DART 사업보고서, 비영리 공익법인 공시, 국민연금/잡플래닛/크레딧잡 등 출처와 기준연도를 반드시 표기하세요.
   - 확인된 출처가 여러 개이면 모두 salary_sources 배열에 넣으세요(특히 출처 간 20% 넘게 차이 나면 반드시 전부 포함). 확인 불가 시 avg_salary='미확인', avg_salary_source='미확인', salary_sources=[].
4) expected_8y_salary, expected_8y_min(만원 단위 정수, 미확인 시 0), salary_confidence:
   - 경력 11년차(관리 경력 8년) 기준 예상 연봉 범위 및 산정 근거.
   - 공식 공시·확인 데이터 기반이면 '확인', 동종업계/평균연봉 역산이면 '추정', 근거 부족 시 '미확인'.
5) position_memo: 해당 포지션 주의점·체크포인트 (최대 2줄).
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
    est_min = int(data.get("expected_8y_min") or 0) or _parse_min_salary(data.get("expected_8y_salary", ""))
    sources = data.get("salary_sources") or []
    div_note = _check_divergence(sources)
    return CompanyReport(
        company_key=company_key,
        company_name=company_name,
        updated_at=today_str,
        overview=data["overview"],
        reputation=data["reputation"],
        avg_salary=data["avg_salary"],
        avg_salary_source=data["avg_salary_source"],
        expected_8y_salary=data["expected_8y_salary"],
        salary_confidence=normalize_confidence(data["salary_confidence"]),
        position_memo=data["position_memo"],
        expected_8y_min=est_min,
        salary_sources=sources,
        salary_divergence_note=div_note,
        expected_10y_salary=data["expected_8y_salary"],
        expected_10y_min=est_min,
    )


def research_and_save_company(cfg: MonitorConfig, company_name: str, position_title: str = "") -> CompanyReport:
    report = research_with_gemini(
        company_name,
        position_title,
        cfg.gemini_api_key,
        cfg.gemini_model,
        serper_api_key=cfg.serper_api_key,
    )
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
    return report


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="기관·기업 정보 5항목 조사 CLI")
    parser.add_argument("--company", default="", help="조사할 기관/기업명")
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

    report = research_and_save_company(cfg, company_name, position_title)
    build_dashboard(cfg.data_dir, cfg.docs_dir)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
