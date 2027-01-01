from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from .config import KST

PWA_MANIFEST = {
    "name": "내 채용 모니터링 보드",
    "short_name": "채용보드",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#f8fafc",
    "theme_color": "#0f172a",
    "lang": "ko",
}

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <meta name="theme-color" content="#0f172a" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-title" content="채용보드" />
  <link rel="manifest" href="./manifest.webmanifest" />
  <title>채용 모니터링 보드</title>
  <script src="https://cdn.tailwindcss.com/3.4.17"></script>
  <style>
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "Malgun Gothic", sans-serif;
      background: #f8fafc;
      color: #0f172a;
      -webkit-tap-highlight-color: transparent;
    }
    .no-scrollbar::-webkit-scrollbar { display: none; }
    .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }
  </style>
</head>
<body class="min-h-screen pb-16">
  <!-- 슬림 상단 헤더 -->
  <header class="sticky top-0 z-30 bg-slate-900 text-white shadow-sm">
    <div class="max-w-3xl mx-auto px-3.5 py-2.5 flex items-center justify-between gap-2">
      <div class="min-w-0">
        <h1 class="text-sm sm:text-base font-bold tracking-tight flex items-center gap-1.5">
          <span>💼 채용 모니터링 · 관리보드</span>
          <span id="runStatusBadge" class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-700 text-slate-200">확인 중</span>
        </h1>
        <p id="updatedAt" class="text-[11px] text-slate-300 truncate">데이터 불러오는 중...</p>
      </div>
      <div class="flex items-center gap-1.5 shrink-0">
        <button id="syncBtn" onclick="syncToGitHub()" class="hidden text-xs font-semibold bg-emerald-500 hover:bg-emerald-600 text-white px-2.5 py-1.5 rounded-lg shadow-sm transition">
          GitHub 저장
        </button>
        <button onclick="openSettings()" class="text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-100 border border-slate-700 px-2.5 py-1.5 rounded-lg transition">
          연동 설정
        </button>
      </div>
    </div>
    <!-- 메인 보드 전환 탭 -->
    <div class="max-w-3xl mx-auto px-3.5 flex border-t border-slate-800">
      <button id="tabJobs" onclick="switchBoard('jobs')" class="flex-1 py-2 text-xs font-bold border-b-2 border-white text-white transition">
        📋 채용 공고 <span id="tabJobsCount" class="ml-1 text-[10px] bg-slate-700 px-1.5 py-0.5 rounded-full">0</span>
      </button>
      <button id="tabCompanies" onclick="switchBoard('companies')" class="flex-1 py-2 text-xs font-bold border-b-2 border-transparent text-slate-400 hover:text-slate-200 transition">
        🏢 기관 정보 <span id="tabCompaniesCount" class="ml-1 text-[10px] bg-slate-800 px-1.5 py-0.5 rounded-full">0</span>
      </button>
    </div>
  </header>

  <main class="max-w-3xl mx-auto px-3.5 pt-3 space-y-4">
    <!-- 실패/차단 경고 배너 -->
    <div id="statusAlert" class="hidden rounded-xl p-2.5 text-xs border"></div>

    <!-- ==================== 1. 채용 공고 보드 ==================== -->
    <div id="boardJobs" class="space-y-4">
      <!-- 요약 지표 (클릭 시 정렬·필터 바로 적용) -->
      <section class="grid grid-cols-4 gap-2">
        <button id="statBtnTotal" type="button" onclick="applyStatShortcut('total')" class="bg-white rounded-xl p-2.5 border border-slate-200 shadow-xs text-center hover:bg-slate-50 active:scale-[0.98] transition cursor-pointer">
          <div class="text-[11px] text-slate-500">활성 공고</div>
          <div id="statTotal" class="text-lg font-extrabold text-slate-900">0</div>
        </button>
        <button id="statBtnNew" type="button" onclick="applyStatShortcut('new')" class="bg-white rounded-xl p-2.5 border border-emerald-200 shadow-xs text-center hover:bg-emerald-50/50 active:scale-[0.98] transition cursor-pointer">
          <div class="text-[11px] text-emerald-700 font-medium">오늘 신규</div>
          <div id="statNew" class="text-lg font-extrabold text-emerald-600">0</div>
        </button>
        <button id="statBtnHigh" type="button" onclick="applyStatShortcut('high')" class="bg-white rounded-xl p-2.5 border border-indigo-200 shadow-xs text-center hover:bg-indigo-50/50 active:scale-[0.98] transition cursor-pointer">
          <div class="text-[11px] text-indigo-700 font-medium">적합도 상</div>
          <div id="statHigh" class="text-lg font-extrabold text-indigo-600">0</div>
        </button>
        <button id="statBtnPinned" type="button" onclick="applyStatShortcut('pinned')" class="bg-white rounded-xl p-2.5 border border-amber-200 shadow-xs text-center hover:bg-amber-50/50 active:scale-[0.98] transition cursor-pointer">
          <div class="text-[11px] text-amber-700 font-medium">내 관심</div>
          <div id="statPinned" class="text-lg font-extrabold text-amber-600">0</div>
        </button>
      </section>

      <!-- 내 관심 공고 고정 영역 -->
      <section id="pinnedSection" class="hidden space-y-2">
        <div class="flex items-center justify-between">
          <h2 class="text-xs font-bold tracking-wider text-amber-800 flex items-center gap-1.5">
            <span>📌 내 관심 공고</span>
            <span id="pinnedCount" class="bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded-full text-[11px]">0</span>
          </h2>
          <span class="text-[11px] text-slate-500">관심 · 지원예정 · 지원함 고정</span>
        </div>
        <div id="pinnedList" class="space-y-2.5"></div>
      </section>

      <!-- 검색 · 정렬 · 필터 컨트롤 -->
      <section class="bg-white rounded-xl p-3 border border-slate-200 shadow-xs space-y-2.5">
        <div class="flex flex-col sm:flex-row gap-2">
          <input id="searchInput" type="search" oninput="render()" placeholder="기관명 · 직무 · 지역 · 직급 · 예상 기업 검색..." class="flex-1 text-sm bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900" />
          <select id="sortSelect" onchange="render()" class="text-xs font-semibold bg-slate-900 text-white rounded-lg px-2.5 py-2 focus:outline-none">
            <option value="fit">정렬: 적합도 높은 순</option>
            <option value="deadline">정렬: 마감 임박순</option>
            <option value="newest">정렬: 최신 수집순</option>
            <option value="salary">정렬: 11년차 예상 연봉순</option>
            <option value="pass_prob">정렬: 합격 가능성 순</option>
            <option value="desire">정렬: 선호도 순</option>
          </select>
        </div>

        <!-- 1행 필터: 적합도 + 오늘 신규 -->
        <div class="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5">
          <button onclick="setTierFilter('ALL')" data-tier="ALL" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-900 text-white">전체</button>
          <button onclick="setTierFilter('상')" data-tier="상" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">상 (75+)</button>
          <button onclick="setTierFilter('중')" data-tier="중" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">중 (50~74)</button>
          <button onclick="setTierFilter('하')" data-tier="하" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">하 (50 미만)</button>
          <button id="newOnlyBtn" onclick="toggleNewOnly()" class="shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">✨ 오늘 신규만</button>
        </div>

        <!-- 2행 필터: 고용형태 · 자격충족 · 상태 -->
        <div class="grid grid-cols-3 gap-1.5">
          <select id="empFilter" onchange="render()" class="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-slate-700">
            <option value="ALL">고용: 전체</option>
            <option value="REGULAR">정규직만</option>
            <option value="CONTRACT">계약직만</option>
            <option value="HEADHUNT">헤드헌팅만</option>
          </select>
          <select id="qualFilter" onchange="render()" class="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-slate-700">
            <option value="ALL">자격: 전체</option>
            <option value="충족">자격 충족만</option>
            <option value="EXCLUDE_FAIL">자격 미달 제외</option>
          </select>
          <select id="statusFilter" onchange="render()" class="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-slate-700">
            <option value="ALL">상태: 전체</option>
            <option value="미정">미정</option>
            <option value="관심">관심</option>
            <option value="지원예정">지원예정</option>
            <option value="지원함">지원함</option>
          </select>
        </div>
      </section>

      <!-- 공고 리스트 -->
      <section id="jobListSection" class="space-y-2.5">
        <div class="flex items-center justify-between gap-2 text-xs text-slate-500">
          <span id="listSummary">공고 0건</span>
          <div class="flex items-center gap-2.5">
            <button id="bulkToggleBtn" type="button" onclick="toggleBulkMode()" class="text-[11px] font-bold px-2.5 py-1 rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition">☑ 일괄 패스</button>
            <label class="flex items-center gap-1 cursor-pointer select-none">
              <input id="showPassedChk" type="checkbox" onchange="render()" class="rounded border-slate-300" />
              <span>패스·마감 보기</span>
            </label>
          </div>
        </div>
        <!-- 일괄 선택 도우미 바 -->
        <div id="bulkSelectBar" class="hidden bg-rose-50 border border-rose-200 rounded-xl p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div class="flex items-center gap-1.5">
            <button type="button" onclick="selectAllFilteredForBulk()" class="text-[11px] font-bold px-2.5 py-1 rounded-lg bg-rose-600 text-white hover:bg-rose-700">현재 필터 전체 선택</button>
            <button type="button" onclick="clearBulkSelection()" class="text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-white border border-rose-200 text-rose-700 hover:bg-rose-100">선택 해제</button>
          </div>
          <span class="text-[11px] text-rose-800">관심·지원예정·지원함은 자동 제외</span>
        </div>
        <div id="jobList" class="space-y-3"></div>
      </section>
    </div>

    <!-- ==================== 2. 기관 정보 보드 ==================== -->
    <div id="boardCompanies" class="hidden space-y-4">
      <!-- 새 기관 조사 바로 요청 -->
      <section class="bg-white rounded-xl p-3.5 border border-indigo-200 shadow-xs space-y-2">
        <div class="flex items-center justify-between">
          <h2 class="text-xs font-bold text-indigo-900">🔍 기관 정보 조사 요청</h2>
          <span class="text-[11px] text-slate-500">개요 · 인지도 · 평균연봉 · 11년차 예상연봉</span>
        </div>
        <div class="flex gap-2">
          <input id="newCompanyInput" type="text" placeholder="기관/기업명 입력 (예: 유한양행, 삼성바이오로직스, 아산사회복지재단)" class="flex-1 text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-600" />
          <button onclick="requestCompanyResearch(document.getElementById('newCompanyInput').value.trim(), '')" class="shrink-0 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white px-3.5 py-2 rounded-lg transition">
            더 알아보기
          </button>
        </div>
        <p class="text-[11px] text-slate-500">바로 조사가 되지 않으면 자동으로 <strong>조사 대기</strong>에 저장되며, 다음 자동 실행(08:45) 때 처리됩니다.</p>
      </section>

      <!-- 조사 대기 목록 -->
      <section id="pendingQueueSec" class="hidden bg-amber-50 border border-amber-200 rounded-xl p-3 space-y-1.5">
        <div class="text-xs font-bold text-amber-900">⏳ 조사 대기 중 (<span id="pendingQueueCount">0</span>건)</div>
        <div id="pendingQueueList" class="flex flex-wrap gap-1.5"></div>
      </section>

      <!-- 기관 보드 검색/정렬 -->
      <section class="flex gap-2">
        <input id="companySearch" type="search" oninput="renderCompanies()" placeholder="조사된 기관명 · 업종 · 메모 검색..." class="flex-1 text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900" />
        <select id="companySort" onchange="renderCompanies()" class="text-xs font-semibold bg-slate-900 text-white rounded-lg px-2.5 py-2">
          <option value="salary">11년차 예상 연봉순</option>
          <option value="updated">최근 조사순</option>
          <option value="name">기관명순</option>
        </select>
      </section>

      <div id="companyBoardList" class="space-y-3"></div>
    </div>
  </main>

  <!-- 기관 상세 리포트 모달 -->
  <div id="companyModal" class="hidden fixed inset-0 z-50 bg-slate-900/60 flex items-end sm:items-center justify-center p-0 sm:p-4">
    <div class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl p-4 sm:p-5 space-y-3 shadow-xl max-h-[85vh] overflow-y-auto">
      <div class="flex items-start justify-between gap-2 border-b border-slate-100 pb-2.5">
        <div>
          <h3 id="cmTitle" class="text-base font-bold text-slate-900">기관 정보</h3>
          <p id="cmDate" class="text-[11px] text-slate-500"></p>
        </div>
        <button onclick="closeCompanyModal()" class="text-slate-400 hover:text-slate-700 text-lg leading-none px-1">✕</button>
      </div>
      <div id="cmBody" class="space-y-2.5 text-xs text-slate-700"></div>
      <div class="flex justify-end gap-2 pt-2 border-t border-slate-100">
        <button id="cmRefreshBtn" class="text-xs font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 px-3 py-1.5 rounded-lg">최신 정보 재조사</button>
        <button onclick="closeCompanyModal()" class="text-xs font-semibold bg-slate-900 text-white px-4 py-1.5 rounded-lg">닫기</button>
      </div>
    </div>
  </div>

  <!-- 연동 설정 모달 -->
  <div id="settingsModal" class="hidden fixed inset-0 z-50 bg-slate-900/60 flex items-end sm:items-center justify-center p-0 sm:p-4">
    <div class="bg-white w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl p-4 sm:p-5 space-y-3 shadow-xl">
      <div class="flex items-center justify-between">
        <h3 class="text-sm font-bold text-slate-900">GitHub 연동 설정</h3>
        <button onclick="closeSettings()" class="text-slate-400 hover:text-slate-700 text-lg leading-none">✕</button>
      </div>
      <p class="text-xs text-slate-600 leading-relaxed">
        상태 저장(관심·패스·조사 대기)을 영구 반영하려면 저장소 권한이 있는 토큰을 입력하세요. 토큰은 현재 기기 브라우저에만 보관됩니다.
      </p>
      <div class="space-y-2 text-xs">
        <label class="block">
          <span class="text-slate-600 font-medium">GitHub 아이디</span>
          <input id="ghOwner" type="text" placeholder="AidenWLee" class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
        <label class="block">
          <span class="text-slate-600 font-medium">저장소 이름</span>
          <input id="ghRepo" type="text" placeholder="job_monitor" class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
        <label class="block">
          <span class="text-slate-600 font-medium">브랜치</span>
          <input id="ghBranch" type="text" value="main" class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
        <label class="block">
          <span class="text-slate-600 font-medium">접근 토큰 (PAT)</span>
          <input id="ghToken" type="password" placeholder="github_pat_..." class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button onclick="closeSettings()" class="text-xs px-3 py-2 rounded-lg bg-slate-100 text-slate-700 font-medium">취소</button>
        <button onclick="saveSettings()" class="text-xs px-4 py-2 rounded-lg bg-slate-900 text-white font-semibold">저장</button>
      </div>
    </div>
  </div>

  <!-- 일괄 패스 하단 실행 바 -->
  <div id="bulkActionBar" class="hidden fixed bottom-0 inset-x-0 z-40 bg-slate-900/95 backdrop-blur text-white border-t border-slate-700 shadow-2xl">
    <div class="max-w-3xl mx-auto px-3.5 py-3 space-y-2">
      <div class="flex items-center justify-between gap-2">
        <span class="text-xs font-bold">선택 <span id="bulkSelectedCount" class="text-rose-400">0</span>건 · 패스 사유 선택</span>
        <div class="flex items-center gap-1.5">
          <button type="button" onclick="toggleBulkMode(false)" class="text-xs px-2.5 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 font-semibold">취소</button>
          <button id="bulkExecuteBtn" type="button" onclick="executeBulkPass()" class="text-xs px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 font-bold disabled:opacity-40">일괄 패스</button>
        </div>
      </div>
      <div id="bulkReasonPills" class="flex flex-wrap gap-1.5"></div>
    </div>
  </div>

  <!-- 일괄 패스 되돌리기 배너 -->
  <div id="bulkUndoBar" class="hidden fixed bottom-5 left-1/2 -translate-x-1/2 z-50 bg-slate-900 text-white text-xs font-medium px-4 py-2.5 rounded-full shadow-xl flex items-center gap-3 max-w-[92vw]">
    <span id="bulkUndoText">일괄 패스 완료</span>
    <button type="button" onclick="undoLastBulkPass()" class="shrink-0 font-bold text-amber-300 hover:text-amber-200 underline">되돌리기</button>
  </div>

  <!-- 토스트 알림 -->
  <div id="toast" class="hidden fixed bottom-5 left-1/2 -translate-x-1/2 z-50 bg-slate-900 text-white text-xs font-medium px-4 py-2.5 rounded-full shadow-lg max-w-[90vw] text-center"></div>

  <script>
    const STATUS_LIST = ["관심", "지원예정", "지원함", "패스", "마감"];
    const PASS_REASONS = ["직무무관", "자격·연차", "지역", "처우·시기", "기관"];
    const PINNED_SET = new Set(["관심", "지원예정", "지원함"]);
    const TIER_WEIGHT = { "상": 3, "중": 2, "하": 1 };
    const STORAGE_LEDGER_KEY = "job_monitor_ledger_v2";
    const STORAGE_QUEUE_KEY = "job_monitor_research_queue_v1";
    const STORAGE_GH_KEY = "job_monitor_gh_cfg_v1";

    let JOBS = [];
    let LEDGER = {};
    let COMPANIES = {};
    let PENDING_QUEUE = [];
    let TIER_FILTER = "ALL";
    let NEW_ONLY = false;
    let ACTIVE_BOARD = "jobs";
    let HAS_DIRTY = false;
    let BULK_MODE = false;
    let BULK_SELECTED = new Set();
    let BULK_REASON = "직무무관";
    let LAST_FILTERED_JOBS = [];
    let LAST_BULK_SNAPSHOT = null;

    function normStatus(st) {
      if (st === "지원완료") return "지원함";
      return st || "미정";
    }

    function normPassReason(r) {
      if (r === "연차") return "자격·연차";
      if (r === "처우" || r === "계약직") return "처우·시기";
      if (r === "기타") return "기관";
      return r || "";
    }

    function normConf(c) {
      if (c === "VERIFIED" || c === "확인") return "확인";
      if (c === "ESTIMATE" || c === "추정") return "추정";
      return "미확인";
    }

    function normKey(s) {
      return (s || "").toLowerCase().replace(/\(주\)|주식회사|\(재\)|재단법인|inc\.?|ltd\.?|corp\.?/g, "").replace(/[^0-9a-z가-힣]+/g, "");
    }

    function esc(str) {
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function showToast(msg, ms = 3200) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.remove("hidden");
      clearTimeout(window.__toastTimer);
      window.__toastTimer = setTimeout(() => el.classList.add("hidden"), ms);
    }

    function todayKST() {
      const now = new Date(Date.now() + 9 * 3600 * 1000);
      return now.toISOString().slice(0, 10);
    }

    function daysDiff(dateStr) {
      if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return null;
      const a = new Date(todayKST() + "T00:00:00Z");
      const b = new Date(dateStr + "T00:00:00Z");
      return Math.round((b - a) / 86400000);
    }

    function dDayBadge(deadline) {
      if (!deadline || deadline === "상시채용") return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">⏰ 상시채용</span>`;
      const diff = daysDiff(deadline);
      if (diff === null) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">⏰ ${esc(deadline)}</span>`;
      if (diff < 0) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-rose-100 text-rose-700 font-bold">⏰ 마감</span>`;
      if (diff === 0) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-rose-600 text-white font-bold">⏰ D-DAY</span>`;
      if (diff <= 5) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 border border-rose-200 font-bold">⏰ D-${diff} (${esc(deadline.slice(5))})</span>`;
      return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-sky-50 text-sky-700 font-semibold">⏰ D-${diff} (${esc(deadline.slice(5))})</span>`;
    }

    function linkTypeBadge(job) {
      const rawUrl = (job.url || "").trim();
      let lt = "없음";
      if (rawUrl) {
        const isSearchUrl = /google\.com\/search|search\.naver|zf_user\/search|jobkorea\.co\.kr\/Search/i.test(rawUrl);
        lt = (job.link_type === "검색" || isSearchUrl) ? "검색" : "원문";
      }
      const blocked = job.link_blocked || job.link_status_note === "차단";
      const base = lt === "원문"
        ? `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-sky-50 text-sky-700">링크: 원문</span>`
        : (lt === "검색"
          ? `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-50 text-amber-800">링크: 검색</span>`
          : `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">링크: 없음</span>`);
      const blk = blocked ? ` <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">차단</span>` : "";
      return base + blk;
    }

    function confBadge(conf) {
      const c = normConf(conf);
      if (c === "확인") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">확인</span>`;
      if (c === "추정") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">추정</span>`;
      return `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">미확인</span>`;
    }

    function qualBadge(q) {
      if (q === "충족") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">자격 충족</span>`;
      if (q === "일부미달") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">자격 일부미달</span>`;
      if (q === "미달") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">자격 미달</span>`;
      return `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">자격 미확인</span>`;
    }

    function switchBoard(name) {
      ACTIVE_BOARD = name;
      document.getElementById("boardJobs").classList.toggle("hidden", name !== "jobs");
      document.getElementById("boardCompanies").classList.toggle("hidden", name !== "companies");
      const tj = document.getElementById("tabJobs");
      const tc = document.getElementById("tabCompanies");
      if (name === "jobs") {
        tj.className = "flex-1 py-2 text-xs font-bold border-b-2 border-white text-white transition";
        tc.className = "flex-1 py-2 text-xs font-bold border-b-2 border-transparent text-slate-400 hover:text-slate-200 transition";
      } else {
        tc.className = "flex-1 py-2 text-xs font-bold border-b-2 border-white text-white transition";
        tj.className = "flex-1 py-2 text-xs font-bold border-b-2 border-transparent text-slate-400 hover:text-slate-200 transition";
        renderCompanies();
      }
    }

    async function boot() {
      const ts = Date.now();
      const [jobsRes, ledgerRes, compRes, queueRes] = await Promise.all([
        fetch(`./data/jobs.json?t=${ts}`).then(r => r.json()).catch(() => ({ jobs: [], updated_at_kst: "미확인", run_status: "실패" })),
        fetch(`./data/ledger.json?t=${ts}`).then(r => r.json()).catch(() => ({ entries: {} })),
        fetch(`./data/companies.json?t=${ts}`).then(r => r.json()).catch(() => ({ companies: {} })),
        fetch(`./data/research_queue.json?t=${ts}`).then(r => r.json()).catch(() => ({ pending: [] })),
      ]);

      JOBS = jobsRes.jobs || [];
      COMPANIES = compRes.companies || {};
      const serverLedger = ledgerRes.entries || {};
      const localLedger = JSON.parse(localStorage.getItem(STORAGE_LEDGER_KEY) || "{}");
      LEDGER = { ...serverLedger, ...localLedger };

      const serverPending = queueRes.pending || [];
      const localPending = JSON.parse(localStorage.getItem(STORAGE_QUEUE_KEY) || "[]");
      const mergedMap = new Map();
      [...serverPending, ...localPending].forEach(p => {
        const k = normKey(p.company_name);
        if (k && !COMPANIES[k]) mergedMap.set(k, p);
      });
      PENDING_QUEUE = Array.from(mergedMap.values());

      // 갱신 시각 및 실행 성공/실패 표시
      const runStatus = jobsRes.run_status || "성공";
      const failedChannels = jobsRes.failed_channels || [];
      const blockedCount = jobsRes.blocked_count || 0;
      document.getElementById("updatedAt").textContent = `마지막 갱신: ${jobsRes.updated_at_kst || "미확인"} (매일 08:45 자동 실행)`;

      const badge = document.getElementById("runStatusBadge");
      if (runStatus === "성공") {
        badge.textContent = "정상 갱신";
        badge.className = "text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300";
      } else if (runStatus === "일부 실패") {
        badge.textContent = "일부 실패";
        badge.className = "text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300";
      } else {
        badge.textContent = "갱신 실패";
        badge.className = "text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-500/30 text-rose-200";
      }

      const alertEl = document.getElementById("statusAlert");
      if (failedChannels.length > 0 || blockedCount > 0) {
        const parts = [];
        if (failedChannels.length > 0) parts.push(`실패 채널: ${failedChannels.join(", ")}`);
        if (blockedCount > 0) parts.push(`접근 차단 페이지 ${blockedCount}건(우회하지 않고 '차단' 표기)`);
        alertEl.textContent = `⚠️ ${parts.join(" · ")}`;
        alertEl.className = "rounded-xl p-2.5 text-xs border bg-amber-50 border-amber-200 text-amber-900";
      } else {
        alertEl.classList.add("hidden");
      }

      const cfg = getGhCfg();
      if (cfg.token && (Object.keys(localLedger).length > 0 || localPending.length > 0)) {
        HAS_DIRTY = true;
        document.getElementById("syncBtn").classList.remove("hidden");
      }
      render();
      renderCompanies();
    }

    function getEntry(job) {
      const raw = LEDGER[job.fingerprint] || {
        job_id: job.id,
        fingerprint: job.fingerprint,
        company: job.company,
        title: job.title,
        status: "미정",
        pass_reason: "",
        memo: "",
        status_updated_at: "",
        applied_at: "",
      };
      return {
        ...raw,
        status: normStatus(raw.status),
        pass_reason: normPassReason(raw.pass_reason),
      };
    }

    function updateStatus(fp, newStatus) {
      const job = JOBS.find(j => j.fingerprint === fp);
      if (!job) return;
      const entry = getEntry(job);
      entry.status = entry.status === newStatus ? "미정" : newStatus;
      entry.status_updated_at = todayKST();
      if (entry.status === "지원함" && !entry.applied_at) entry.applied_at = todayKST();
      if (entry.status !== "패스") entry.pass_reason = "";
      LEDGER[fp] = entry;
      persistLocal();
      render();
      showToast(`'${entry.status}' 상태로 저장되었습니다.`);
    }

    function updatePassReason(fp, reason) {
      const job = JOBS.find(j => j.fingerprint === fp);
      if (!job) return;
      const entry = getEntry(job);
      entry.status = "패스";
      entry.pass_reason = reason;
      entry.status_updated_at = todayKST();
      LEDGER[fp] = entry;
      persistLocal();
      render();
      showToast(`패스 사유 '${reason}' 저장 (다음 업데이트부터 제외)`);
    }

    function persistLocal() {
      localStorage.setItem(STORAGE_LEDGER_KEY, JSON.stringify(LEDGER));
      localStorage.setItem(STORAGE_QUEUE_KEY, JSON.stringify(PENDING_QUEUE));
      HAS_DIRTY = true;
      document.getElementById("syncBtn").classList.remove("hidden");
    }

    function setTierFilter(tier) {
      TIER_FILTER = tier;
      document.querySelectorAll(".tier-btn").forEach(btn => {
        const active = btn.dataset.tier === tier;
        btn.className = active
          ? "tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-900 text-white"
          : "tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700";
      });
      render();
    }

    function syncNewOnlyBtn() {
      const btn = document.getElementById("newOnlyBtn");
      if (!btn) return;
      btn.className = NEW_ONLY
        ? "shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-600 text-white"
        : "shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200";
    }

    function toggleNewOnly() {
      NEW_ONLY = !NEW_ONLY;
      syncNewOnlyBtn();
      render();
    }

    function applyStatShortcut(mode) {
      const sortEl = document.getElementById("sortSelect");
      const statusEl = document.getElementById("statusFilter");
      const empEl = document.getElementById("empFilter");
      const qualEl = document.getElementById("qualFilter");
      if (mode === "total") {
        TIER_FILTER = "ALL";
        NEW_ONLY = false;
        if (statusEl) statusEl.value = "ALL";
        if (empEl) empEl.value = "ALL";
        if (qualEl) qualEl.value = "ALL";
        if (sortEl) sortEl.value = "fit";
        setTierFilter("ALL");
        syncNewOnlyBtn();
        render();
        document.getElementById("jobListSection")?.scrollIntoView({ behavior: "smooth", block: "start" });
        showToast("전체 활성 공고 · 적합도 높은 순으로 정렬했습니다.");
      } else if (mode === "new") {
        TIER_FILTER = "ALL";
        NEW_ONLY = !NEW_ONLY;
        if (statusEl) statusEl.value = "ALL";
        if (sortEl) sortEl.value = NEW_ONLY ? "newest" : "fit";
        setTierFilter("ALL");
        syncNewOnlyBtn();
        render();
        document.getElementById("jobListSection")?.scrollIntoView({ behavior: "smooth", block: "start" });
        showToast(NEW_ONLY ? "오늘 신규 공고만 최신순으로 표시합니다." : "오늘 신규 필터를 해제했습니다.");
      } else if (mode === "high") {
        const nextTier = TIER_FILTER === "상" ? "ALL" : "상";
        NEW_ONLY = false;
        if (statusEl) statusEl.value = "ALL";
        if (sortEl) sortEl.value = "fit";
        setTierFilter(nextTier);
        syncNewOnlyBtn();
        render();
        document.getElementById("jobListSection")?.scrollIntoView({ behavior: "smooth", block: "start" });
        showToast(nextTier === "상" ? "적합도 상(75점 이상) 공고만 높은 순으로 표시합니다." : "적합도 필터를 해제했습니다.");
      } else if (mode === "pinned") {
        const pinnedSec = document.getElementById("pinnedSection");
        if (pinnedSec && !pinnedSec.classList.contains("hidden")) {
          pinnedSec.scrollIntoView({ behavior: "smooth", block: "start" });
          showToast("내 관심 공고 영역으로 이동했습니다.");
        } else {
          showToast("아직 관심·지원예정·지원함으로 표시한 공고가 없습니다.");
        }
      }
    }

    function updateStatCardHighlights() {
      const bTotal = document.getElementById("statBtnTotal");
      const bNew = document.getElementById("statBtnNew");
      const bHigh = document.getElementById("statBtnHigh");
      if (!bTotal || !bNew || !bHigh) return;
      const isDefault = TIER_FILTER === "ALL" && !NEW_ONLY && (document.getElementById("statusFilter")?.value === "ALL");
      bTotal.classList.toggle("ring-2", isDefault);
      bTotal.classList.toggle("ring-slate-400", isDefault);
      bNew.classList.toggle("ring-2", NEW_ONLY);
      bNew.classList.toggle("ring-emerald-500", NEW_ONLY);
      bHigh.classList.toggle("ring-2", TIER_FILTER === "상");
      bHigh.classList.toggle("ring-indigo-500", TIER_FILTER === "상");
    }

    function targetCompanyName(job) {
      if (job.is_headhunter && job.inferred_client && !job.inferred_client.includes("미특정")) {
        return job.inferred_client;
      }
      return job.company || "";
    }

    function findCompanyReport(job) {
      const cand1 = normKey(targetCompanyName(job));
      const cand2 = normKey(job.company);
      return COMPANIES[cand1] || COMPANIES[cand2] || null;
    }

    function isPendingResearch(companyName) {
      const k = normKey(companyName);
      return PENDING_QUEUE.some(p => normKey(p.company_name) === k);
    }

    function renderCard(job, isPinnedCard = false) {
      const entry = getEntry(job);
      const compReport = findCompanyReport(job);
      const reqComp = targetCompanyName(job);
      const pending = isPendingResearch(reqComp);
      const tierColors = {
        "상": "bg-indigo-600 text-white",
        "중": "bg-sky-100 text-sky-800",
        "하": "bg-slate-200 text-slate-700",
      };
      const isCompact = job.fit_tier === "하" && !isPinnedCard;

      const summaryHtml = (job.summary_lines || []).slice(0, isCompact ? 2 : 5)
        .map(line => `<li class="text-xs text-slate-700 leading-relaxed">• ${esc(line)}</li>`).join("");

      const hhBox = job.is_headhunter ? `
        <div class="bg-violet-50 border border-violet-200 rounded-lg p-2.5 text-xs space-y-1">
          <div class="flex items-center justify-between gap-2">
            <span class="font-bold text-violet-900">🔎 예상 기관(추정): ${esc(job.inferred_client || "미특정(단서 부족)")}</span>
            <span class="text-[10px] text-violet-600">${esc(job.headhunter_firm || "서치펌")}</span>
          </div>
          ${job.inferred_evidence ? `<div class="text-[11px] text-violet-800">근거: ${esc(job.inferred_evidence)}</div>` : ""}
          ${job.company_clues ? `<div class="text-[11px] text-slate-600">하단 단서: ${esc(job.company_clues)}</div>` : ""}
        </div>` : "";

      const statusBtns = STATUS_LIST.map(st => {
        const active = entry.status === st;
        const activeStyle = st === "패스" || st === "마감"
          ? "bg-rose-600 text-white border-rose-600"
          : (PINNED_SET.has(st) ? "bg-amber-500 text-white border-amber-500" : "bg-slate-900 text-white border-slate-900");
        return `<button onclick="updateStatus('${job.fingerprint}','${st}')" class="text-[11px] font-semibold px-2 py-1 rounded-lg border transition ${active ? activeStyle : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"}">${st}</button>`;
      }).join("");

      const passReasonHtml = entry.status === "패스" ? `
        <div class="flex flex-wrap items-center gap-1 pt-1">
          <span class="text-[11px] text-rose-700 font-semibold mr-1">패스 사유:</span>
          ${PASS_REASONS.map(r => `
            <button onclick="updatePassReason('${job.fingerprint}','${r}')" class="text-[11px] px-2 py-0.5 rounded-full border ${entry.pass_reason === r ? "bg-rose-100 border-rose-400 text-rose-800 font-bold" : "bg-slate-50 border-slate-200 text-slate-600"}">${r}</button>
          `).join("")}
        </div>` : "";

      const moreBtn = compReport
        ? `<button onclick="openCompanyModal('${esc(compReport.company_key)}')" class="text-[11px] font-bold px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-800 border border-emerald-200 hover:bg-emerald-100">더 알아보기</button>`
        : (pending
          ? `<button onclick="requestCompanyResearch('${esc(reqComp).replace(/'/g, "\\'")}', '${esc(job.title).replace(/'/g, "\\'")}')" title="클릭해 즉시 조사 재요청" class="text-[11px] font-bold px-2.5 py-1 rounded-lg bg-amber-50 text-amber-800 border border-amber-300 hover:bg-amber-100 transition">⏳ 조사 대기 · 재요청</button>`
          : `<button onclick="requestCompanyResearch('${esc(reqComp).replace(/'/g, "\\'")}', '${esc(job.title).replace(/'/g, "\\'")}')" class="text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100">더 알아보기</button>`);

      const est8y = (compReport && (compReport.expected_8y_salary || compReport.expected_10y_salary)) || job.estimated_salary_8y || job.estimated_salary_10y || "미확인";
      const estConf = (compReport && compReport.salary_confidence) || job.salary_confidence || "미확인";
      const hasBreakdown = (job.score_role || job.score_career || job.score_level || job.score_condition) > 0;
      const breakdownHtml = hasBreakdown
        ? `<div class="text-[10px] text-slate-500">세부점수: 직무 ${job.score_role || 0}/40 · 경로 ${job.score_career || 0}/25 · 직급 ${job.score_level || 0}/20 · 조건 ${job.score_condition || 0}/15</div>`
        : "";

      const hasInferred = job.inferred_client && !job.inferred_client.includes("미특정");
      const locBase = job.location || "미확인";
      const locLabel = hasInferred ? `${locBase} (${job.inferred_client} 예상)` : locBase;
      const isBulkChecked = BULK_MODE && !isPinnedCard && BULK_SELECTED.has(job.fingerprint);
      const bulkCheckboxHtml = (BULK_MODE && !isPinnedCard)
        ? `<label class="shrink-0 pt-0.5 cursor-pointer flex items-center" title="일괄 패스 대상 선택">
             <input type="checkbox" ${isBulkChecked ? "checked" : ""} onchange="toggleBulkItem('${job.fingerprint}')" class="w-4 h-4 accent-rose-600 rounded border-slate-300 cursor-pointer" />
           </label>`
        : "";

      return `
        <article class="bg-white rounded-xl p-3.5 border ${isBulkChecked ? "border-rose-400 ring-2 ring-rose-200 bg-rose-50/20" : (isPinnedCard ? "border-amber-300 ring-1 ring-amber-100" : "border-slate-200")} shadow-xs space-y-2.5">
          <div class="flex items-start justify-between gap-2">
            <div class="flex items-start gap-2 min-w-0">
              ${bulkCheckboxHtml}
              <div class="space-y-1 min-w-0">
              <div class="flex flex-wrap items-center gap-1">
                <span class="text-[11px] font-bold px-2 py-0.5 rounded-full ${tierColors[job.fit_tier] || tierColors["중"]}">적합도 ${esc(job.fit_tier)} (${job.fit_score}점)</span>
                ${qualBadge(job.qualification_met)}
                ${job.is_new_today ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800">오늘 신규</span>` : ""}
                ${job.is_contract ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">계약직</span>` : `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">정규직</span>`}
                ${linkTypeBadge(job)}
              </div>
              <div class="text-xs font-bold text-slate-700">${esc(job.company || "미확인")} <span class="font-normal text-slate-400">· ${(job.channels || []).map(esc).join(", ")}</span></div>
              <h3 class="text-sm font-bold text-slate-900 leading-snug">
                ${job.url ? `<a href="${esc(job.url)}" target="_blank" rel="noopener noreferrer" class="hover:underline text-slate-900">${esc(job.title)} ↗</a>` : esc(job.title)}
              </h3>
              </div>
            </div>
            <div class="shrink-0 flex flex-col items-end gap-1">
              ${dDayBadge(job.deadline)}
              <span class="text-[10px] font-semibold text-slate-500">상태: ${esc(entry.status)}</span>
            </div>
          </div>

          <!-- 핵심 메타 정보 -->
          <div class="flex flex-wrap gap-1.5 text-[11px]">
            <span class="px-2 py-0.5 rounded-md ${hasInferred ? "bg-violet-50 text-violet-900 border border-violet-200 font-semibold" : "bg-slate-100 text-slate-700"}">📍 ${esc(locLabel)}</span>
            <span class="px-2 py-0.5 rounded-md ${job.is_contract ? "bg-rose-50 text-rose-700 font-semibold" : "bg-slate-100 text-slate-700"}">💼 ${esc(job.employment_type || "미확인")}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700">🎖️ 직급: ${esc(job.position_level || "미확인")}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700">💰 공고연봉: ${esc(job.salary_info || "미확인")}</span>
          </div>

          <!-- 경력 11년차 예상 연봉 -->
          <div class="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
            <div class="flex items-center gap-1.5">
              <span class="font-bold text-slate-800">📊 경력 11년차 예상 연봉:</span>
              <span class="font-extrabold text-indigo-700">${esc(est8y)}</span>
              ${confBadge(estConf)}
            </div>
            ${job.salary_basis && job.salary_basis !== "미확인" ? `<span class="text-[10px] text-slate-500">${esc(job.salary_basis)}</span>` : ""}
          </div>

          ${breakdownHtml}
          ${job.qualification_note ? `<div class="text-[11px] text-slate-600">자격 확인: ${esc(job.qualification_note)}</div>` : ""}

          ${hhBox}
          <ul class="space-y-0.5">${summaryHtml}</ul>

          <div class="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-1">${statusBtns}</div>
            <div class="flex items-center gap-1.5">${moreBtn}</div>
          </div>
          ${passReasonHtml}
        </article>`;
    }

    function sortJobs(list) {
      const mode = document.getElementById("sortSelect").value;
      const arr = [...list];
      arr.sort((a, b) => {
        if (mode === "deadline") {
          const da = daysDiff(a.deadline);
          const db = daysDiff(b.deadline);
          const va = da === null || da < 0 ? 9999 : da;
          const vb = db === null || db < 0 ? 9999 : db;
          if (va !== vb) return va - vb;
          return (b.fit_score || 0) - (a.fit_score || 0);
        }
        if (mode === "newest") {
          if (a.is_new_today !== b.is_new_today) return b.is_new_today ? 1 : -1;
          if ((b.first_seen_date || "") !== (a.first_seen_date || "")) {
            return (b.first_seen_date || "").localeCompare(a.first_seen_date || "");
          }
          return (b.fit_score || 0) - (a.fit_score || 0);
        }
        if (mode === "salary") {
          const ca = findCompanyReport(a);
          const cb = findCompanyReport(b);
          const sa = (ca && (ca.expected_8y_min || ca.expected_10y_min)) || a.estimated_salary_8y_min || a.estimated_salary_10y_min || 0;
          const sb = (cb && (cb.expected_8y_min || cb.expected_10y_min)) || b.estimated_salary_8y_min || b.estimated_salary_10y_min || 0;
          if (sb !== sa) return sb - sa;
          return (b.fit_score || 0) - (a.fit_score || 0);
        }
        if (mode === "pass_prob") {
          const wa = TIER_WEIGHT[a.pass_probability] || 0;
          const wb = TIER_WEIGHT[b.pass_probability] || 0;
          if (wb !== wa) return wb - wa;
          return (b.fit_score || 0) - (a.fit_score || 0);
        }
        if (mode === "desire") {
          const wa = TIER_WEIGHT[a.desirability] || 0;
          const wb = TIER_WEIGHT[b.desirability] || 0;
          if (wb !== wa) return wb - wa;
          return (b.fit_score || 0) - (a.fit_score || 0);
        }
        if ((b.fit_score || 0) !== (a.fit_score || 0)) return (b.fit_score || 0) - (a.fit_score || 0);
        return (b.is_new_today ? 1 : 0) - (a.is_new_today ? 1 : 0);
      });
      return arr;
    }

    function render() {
      const q = (document.getElementById("searchInput").value || "").trim().toLowerCase();
      const empMode = document.getElementById("empFilter").value;
      const qualMode = document.getElementById("qualFilter").value;
      const statusMode = document.getElementById("statusFilter").value;
      const showPassed = document.getElementById("showPassedChk").checked;

      const liveJobs = JOBS.filter(j => {
        if (j.is_expired) return false;
        const d = daysDiff(j.deadline);
        if (d !== null && d < 0) return false;
        return true;
      });

      const pinned = liveJobs.filter(j => PINNED_SET.has(getEntry(j).status));
      const pinnedSec = document.getElementById("pinnedSection");
      if (pinned.length > 0) {
        pinnedSec.classList.remove("hidden");
        document.getElementById("pinnedCount").textContent = pinned.length;
        document.getElementById("pinnedList").innerHTML = pinned.map(j => renderCard(j, true)).join("");
      } else {
        pinnedSec.classList.add("hidden");
      }

      const filtered = liveJobs.filter(j => {
        const st = getEntry(j).status;
        if (!showPassed && (st === "패스" || st === "마감")) return false;
        if (TIER_FILTER !== "ALL" && j.fit_tier !== TIER_FILTER) return false;
        if (NEW_ONLY && !j.is_new_today) return false;
        if (empMode === "REGULAR" && j.is_contract) return false;
        if (empMode === "CONTRACT" && !j.is_contract) return false;
        if (empMode === "HEADHUNT" && !j.is_headhunter) return false;
        if (qualMode === "충족" && j.qualification_met !== "충족") return false;
        if (qualMode === "EXCLUDE_FAIL" && j.qualification_met === "미달") return false;
        if (statusMode !== "ALL" && st !== statusMode) return false;
        if (q) {
          const hay = `${j.company} ${j.title} ${j.location} ${j.position_level} ${j.inferred_client} ${(j.summary_lines || []).join(" ")}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const sorted = sortJobs(filtered);
      LAST_FILTERED_JOBS = sorted;
      document.getElementById("statTotal").textContent = liveJobs.length;
      document.getElementById("statNew").textContent = liveJobs.filter(j => j.is_new_today).length;
      document.getElementById("statHigh").textContent = liveJobs.filter(j => j.fit_tier === "상").length;
      document.getElementById("statPinned").textContent = pinned.length;
      document.getElementById("tabJobsCount").textContent = liveJobs.length;
      document.getElementById("listSummary").textContent = `표시 공고 ${sorted.length}건`;
      updateStatCardHighlights();

      const listEl = document.getElementById("jobList");
      if (sorted.length === 0) {
        listEl.innerHTML = `<div class="bg-white rounded-xl p-8 text-center text-sm text-slate-500 border border-slate-200">조건에 맞는 공고가 없습니다.</div>`;
      } else {
        listEl.innerHTML = sorted.map(j => renderCard(j, false)).join("");
      }
      renderBulkBar();
    }

    function toggleBulkMode(forceState) {
      BULK_MODE = typeof forceState === "boolean" ? forceState : !BULK_MODE;
      if (!BULK_MODE) BULK_SELECTED.clear();
      const btn = document.getElementById("bulkToggleBtn");
      if (btn) {
        btn.className = BULK_MODE
          ? "text-[11px] font-bold px-2.5 py-1 rounded-lg border border-rose-500 bg-rose-600 text-white transition"
          : "text-[11px] font-bold px-2.5 py-1 rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition";
        btn.textContent = BULK_MODE ? "✕ 일괄 종료" : "☑ 일괄 패스";
      }
      document.getElementById("bulkSelectBar")?.classList.toggle("hidden", !BULK_MODE);
      render();
    }

    function toggleBulkItem(fp) {
      if (BULK_SELECTED.has(fp)) BULK_SELECTED.delete(fp);
      else BULK_SELECTED.add(fp);
      render();
    }

    function selectAllFilteredForBulk() {
      let added = 0;
      LAST_FILTERED_JOBS.forEach(j => {
        const st = getEntry(j).status;
        if (PINNED_SET.has(st) || st === "패스" || st === "마감") return;
        if (!BULK_SELECTED.has(j.fingerprint)) {
          BULK_SELECTED.add(j.fingerprint);
          added += 1;
        }
      });
      render();
      showToast(`현재 필터 공고 중 ${BULK_SELECTED.size}건 선택됨 (관심 공고 제외)`);
    }

    function clearBulkSelection() {
      BULK_SELECTED.clear();
      render();
    }

    function setBulkReason(reason) {
      BULK_REASON = reason;
      renderBulkBar();
    }

    function renderBulkBar() {
      const bar = document.getElementById("bulkActionBar");
      if (!bar) return;
      bar.classList.toggle("hidden", !BULK_MODE);
      document.body.style.paddingBottom = BULK_MODE ? "128px" : "";
      if (!BULK_MODE) return;
      const cnt = BULK_SELECTED.size;
      document.getElementById("bulkSelectedCount").textContent = cnt;
      const execBtn = document.getElementById("bulkExecuteBtn");
      execBtn.disabled = cnt === 0;
      execBtn.textContent = cnt > 0 ? `${cnt}건 일괄 패스` : "일괄 패스";
      document.getElementById("bulkReasonPills").innerHTML = PASS_REASONS.map(r =>
        `<button type="button" onclick="setBulkReason('${r}')" class="text-[11px] font-semibold px-2.5 py-1 rounded-full border transition ${BULK_REASON === r ? "bg-rose-500 border-rose-400 text-white" : "bg-slate-800 border-slate-600 text-slate-200 hover:bg-slate-700"}">${r}</button>`
      ).join("");
    }

    function executeBulkPass() {
      if (BULK_SELECTED.size === 0) return;
      const targets = Array.from(BULK_SELECTED);
      const snapshot = [];
      const today = todayKST();
      targets.forEach(fp => {
        const job = JOBS.find(j => j.fingerprint === fp);
        if (!job) return;
        snapshot.push({ fp, prev: LEDGER[fp] ? { ...LEDGER[fp] } : null });
        const entry = getEntry(job);
        entry.status = "패스";
        entry.pass_reason = BULK_REASON;
        entry.status_updated_at = today;
        LEDGER[fp] = entry;
      });
      LAST_BULK_SNAPSHOT = snapshot;
      const count = snapshot.length;
      const reason = BULK_REASON;
      persistLocal();
      toggleBulkMode(false);
      showBulkUndo(`${count}건 '${reason}'으로 일괄 패스됨 (상단 GitHub 저장 필요)`);
    }

    function showBulkUndo(msg) {
      const bar = document.getElementById("bulkUndoBar");
      if (!bar) return;
      document.getElementById("bulkUndoText").textContent = msg;
      bar.classList.remove("hidden");
      clearTimeout(window.__undoTimer);
      window.__undoTimer = setTimeout(() => bar.classList.add("hidden"), 10000);
    }

    function undoLastBulkPass() {
      if (!LAST_BULK_SNAPSHOT || LAST_BULK_SNAPSHOT.length === 0) return;
      const count = LAST_BULK_SNAPSHOT.length;
      LAST_BULK_SNAPSHOT.forEach(({ fp, prev }) => {
        if (prev) LEDGER[fp] = prev;
        else delete LEDGER[fp];
      });
      LAST_BULK_SNAPSHOT = null;
      document.getElementById("bulkUndoBar")?.classList.add("hidden");
      persistLocal();
      render();
      showToast(`일괄 패스 ${count}건을 되돌렸습니다.`);
    }

    function renderSalarySourcesHtml(c) {
      const srcs = c.salary_sources || [];
      if (srcs.length === 0) return "";
      const rows = srcs.map(s => `<li class="text-[11px] text-slate-700">• ${esc(s.source)} (${esc(s.year)}): <strong>${esc(s.amount)}</strong></li>`).join("");
      const divNote = c.salary_divergence_note ? `<div class="text-[11px] font-semibold text-amber-800 mb-1">⚠️ ${esc(c.salary_divergence_note)}</div>` : "";
      return `<div class="bg-amber-50/60 border border-amber-200 rounded-lg p-2.5">${divNote}<ul class="space-y-0.5">${rows}</ul></div>`;
    }

    function renderCompanies() {
      const q = (document.getElementById("companySearch").value || "").trim().toLowerCase();
      const sortMode = document.getElementById("companySort").value;

      const pSec = document.getElementById("pendingQueueSec");
      if (PENDING_QUEUE.length > 0) {
        pSec.classList.remove("hidden");
        document.getElementById("pendingQueueCount").textContent = PENDING_QUEUE.length;
        document.getElementById("pendingQueueList").innerHTML = PENDING_QUEUE.map(p =>
          `<button onclick="requestCompanyResearch('${esc(p.company_name).replace(/'/g, "\\'")}', '${esc(p.position_title || "").replace(/'/g, "\\'")}')" title="클릭해 즉시 조사 실행" class="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-white border border-amber-300 text-amber-900 hover:bg-amber-100 transition">⏳ ${esc(p.company_name)} ↻</button>`
        ).join("");
      } else {
        pSec.classList.add("hidden");
      }

      const list = Object.values(COMPANIES).filter(c => {
        if (!q) return true;
        const hay = `${c.company_name} ${c.overview} ${c.reputation} ${c.position_memo}`.toLowerCase();
        return hay.includes(q);
      });

      list.sort((a, b) => {
        if (sortMode === "salary") return ((b.expected_8y_min || b.expected_10y_min || 0) - (a.expected_8y_min || a.expected_10y_min || 0));
        if (sortMode === "updated") return (b.updated_at || "").localeCompare(a.updated_at || "");
        return (a.company_name || "").localeCompare(b.company_name || "", "ko");
      });

      document.getElementById("tabCompaniesCount").textContent = Object.keys(COMPANIES).length;
      const el = document.getElementById("companyBoardList");
      if (list.length === 0) {
        el.innerHTML = `
          <div class="bg-white rounded-xl p-8 text-center space-y-2 border border-slate-200">
            <div class="text-sm font-bold text-slate-700">아직 조사된 기관 정보가 없습니다</div>
            <p class="text-xs text-slate-500">공고 카드의 <strong>더 알아보기</strong> 버튼을 누르거나 위 입력창에서 기관명을 입력하세요.</p>
          </div>`;
        return;
      }

      el.innerHTML = list.map(c => {
        const linkedCount = JOBS.filter(j => !j.is_expired && (normKey(j.company) === c.company_key || normKey(j.inferred_client) === c.company_key)).length;
        const est8y = c.expected_8y_salary || c.expected_10y_salary || "미확인";
        return `
          <article class="bg-white rounded-xl p-4 border border-slate-200 shadow-xs space-y-2.5">
            <div class="flex items-start justify-between gap-2">
              <div>
                <h3 class="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                  <span>🏢 ${esc(c.company_name)}</span>
                  ${linkedCount > 0 ? `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-indigo-100 text-indigo-800">활성 공고 ${linkedCount}건</span>` : ""}
                </h3>
                <div class="text-[11px] text-slate-400">조사일: ${esc(c.updated_at || "미확인")}</div>
              </div>
              <button onclick="requestCompanyResearch('${esc(c.company_name).replace(/'/g, "\\'")}', '')" class="text-[11px] font-semibold text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded-lg hover:bg-indigo-100">재조사</button>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
              <div class="bg-slate-50 rounded-lg p-2.5 border border-slate-100">
                <div class="text-[10px] text-slate-500 font-semibold">평균 연봉 (${esc(c.avg_salary_source || "출처 미확인")})</div>
                <div class="text-sm font-extrabold text-slate-900 mt-0.5">${esc(c.avg_salary || "미확인")}</div>
              </div>
              <div class="bg-indigo-50/60 rounded-lg p-2.5 border border-indigo-100">
                <div class="text-[10px] text-indigo-700 font-semibold flex items-center gap-1">경력 11년차 예상 연봉 ${confBadge(c.salary_confidence)}</div>
                <div class="text-sm font-extrabold text-indigo-900 mt-0.5">${esc(est8y)}</div>
              </div>
            </div>
            ${renderSalarySourcesHtml(c)}
            <div class="text-xs text-slate-700 space-y-1.5">
              <div><strong class="text-slate-900">기관 개요:</strong> ${esc(c.overview || "미확인")}</div>
              <div><strong class="text-slate-900">업계 내 인지도:</strong> ${esc(c.reputation || "미확인")}</div>
              ${c.position_memo ? `<div class="bg-amber-50 text-amber-900 rounded-lg px-2.5 py-1.5"><strong>메모:</strong> ${esc(c.position_memo)}</div>` : ""}
            </div>
          </article>`;
      }).join("");
    }

    function openCompanyModal(companyKey) {
      const c = COMPANIES[companyKey];
      if (!c) return;
      const est8y = c.expected_8y_salary || c.expected_10y_salary || "미확인";
      document.getElementById("cmTitle").textContent = `🏢 ${c.company_name}`;
      document.getElementById("cmDate").textContent = `최근 조사일: ${c.updated_at || "미확인"}`;
      document.getElementById("cmBody").innerHTML = `
        <div class="grid grid-cols-2 gap-2">
          <div class="bg-slate-50 rounded-lg p-2.5 border border-slate-100">
            <div class="text-[10px] text-slate-500">평균 연봉</div>
            <div class="font-bold text-slate-900 mt-0.5">${esc(c.avg_salary || "미확인")}</div>
            <div class="text-[10px] text-slate-400 mt-0.5">${esc(c.avg_salary_source || "출처 미확인")}</div>
          </div>
          <div class="bg-indigo-50 rounded-lg p-2.5 border border-indigo-100">
            <div class="text-[10px] text-indigo-700">경력 11년차 예상 ${confBadge(c.salary_confidence)}</div>
            <div class="font-bold text-indigo-900 mt-0.5">${esc(est8y)}</div>
          </div>
        </div>
        ${renderSalarySourcesHtml(c)}
        <div><strong class="text-slate-900">기관 개요:</strong><p class="mt-0.5 leading-relaxed">${esc(c.overview || "미확인")}</p></div>
        <div><strong class="text-slate-900">업계 내 인지도:</strong><p class="mt-0.5 leading-relaxed">${esc(c.reputation || "미확인")}</p></div>
        <div class="bg-amber-50 text-amber-900 rounded-lg p-2.5"><strong>포지션 메모:</strong><p class="mt-0.5 leading-relaxed">${esc(c.position_memo || "미확인")}</p></div>
      `;
      document.getElementById("cmRefreshBtn").onclick = () => {
        closeCompanyModal();
        requestCompanyResearch(c.company_name, "");
      };
      document.getElementById("companyModal").classList.remove("hidden");
    }

    function closeCompanyModal() {
      document.getElementById("companyModal").classList.add("hidden");
    }

    function enqueuePendingResearch(companyName, positionTitle) {
      const k = normKey(companyName);
      if (!k) return;
      if (!PENDING_QUEUE.some(p => normKey(p.company_name) === k)) {
        PENDING_QUEUE.push({
          company_name: companyName,
          position_title: positionTitle || "",
          requested_at: todayKST(),
        });
      }
      persistLocal();
      render();
      renderCompanies();
    }

    async function requestCompanyResearch(companyName, positionTitle) {
      if (!companyName) {
        showToast("조사할 기관명을 입력해 주세요.");
        return;
      }
      const cfg = getGhCfg();
      if (!cfg.owner || !cfg.repo || !cfg.token) {
        enqueuePendingResearch(companyName, positionTitle);
        showToast(`'${companyName}'을(를) '조사 대기'로 저장했습니다. GitHub 저장 후 다음 실행 때 자동 조사됩니다.`, 4500);
        return;
      }
      const url = `https://api.github.com/repos/${cfg.owner}/${cfg.repo}/actions/workflows/research_company.yml/dispatches`;
      try {
        const resp = await fetch(url, {
          method: "POST",
          headers: {
            "Authorization": `Bearer ${cfg.token}`,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            ref: cfg.branch || "main",
            inputs: { company: companyName, job_id: "" },
          }),
        });
        if (resp.status === 204) {
          showToast(`'${companyName}' 즉시 조사가 시작되었습니다! 1~2분 뒤 새로고침하세요.`, 4500);
          const inp = document.getElementById("newCompanyInput");
          if (inp) inp.value = "";
        } else {
          enqueuePendingResearch(companyName, positionTitle);
          showToast(`즉시 실행 불가(HTTP ${resp.status}) → '${companyName}'을(를) '조사 대기'로 저장했습니다. 상단 [GitHub 저장]을 눌러두면 다음 실행 때 처리됩니다.`, 5000);
        }
      } catch (e) {
        enqueuePendingResearch(companyName, positionTitle);
        showToast(`'${companyName}'을(를) '조사 대기'로 저장했습니다. 다음 실행 때 자동 처리됩니다.`, 4500);
      }
    }

    function getGhCfg() {
      return JSON.parse(localStorage.getItem(STORAGE_GH_KEY) || '{"owner":"AidenWLee","repo":"job_monitor","branch":"main","token":""}');
    }

    function openSettings() {
      const cfg = getGhCfg();
      document.getElementById("ghOwner").value = cfg.owner || "AidenWLee";
      document.getElementById("ghRepo").value = cfg.repo || "job_monitor";
      document.getElementById("ghBranch").value = cfg.branch || "main";
      document.getElementById("ghToken").value = cfg.token || "";
      document.getElementById("settingsModal").classList.remove("hidden");
    }

    function closeSettings() {
      document.getElementById("settingsModal").classList.add("hidden");
    }

    function saveSettings() {
      const cfg = {
        owner: document.getElementById("ghOwner").value.trim(),
        repo: document.getElementById("ghRepo").value.trim(),
        branch: document.getElementById("ghBranch").value.trim() || "main",
        token: document.getElementById("ghToken").value.trim(),
      };
      localStorage.setItem(STORAGE_GH_KEY, JSON.stringify(cfg));
      closeSettings();
      if (cfg.token && HAS_DIRTY) document.getElementById("syncBtn").classList.remove("hidden");
      showToast("GitHub 연동 설정이 저장되었습니다.");
    }

    async function putJsonFile(cfg, path, payload, message) {
      const contentB64 = btoa(unescape(encodeURIComponent(JSON.stringify(payload, null, 2))));
      const apiUrl = `https://api.github.com/repos/${cfg.owner}/${cfg.repo}/contents/${path}`;
      const getRes = await fetch(`${apiUrl}?ref=${encodeURIComponent(cfg.branch)}`, {
        headers: { "Authorization": `Bearer ${cfg.token}`, "Accept": "application/vnd.github+json" },
      });
      const sha = getRes.ok ? (await getRes.json()).sha : undefined;
      const putRes = await fetch(apiUrl, {
        method: "PUT",
        headers: {
          "Authorization": `Bearer ${cfg.token}`,
          "Accept": "application/vnd.github+json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message,
          content: contentB64,
          branch: cfg.branch,
          ...(sha ? { sha } : {}),
        }),
      });
      if (!putRes.ok) throw new Error(`HTTP ${putRes.status}`);
    }

    async function syncToGitHub() {
      const cfg = getGhCfg();
      if (!cfg.owner || !cfg.repo || !cfg.token) {
        openSettings();
        return;
      }
      const btn = document.getElementById("syncBtn");
      btn.disabled = true;
      btn.textContent = "저장 중...";
      try {
        const ledgerPayload = { updated_at_kst: `${todayKST()} (Mobile Sync)`, entries: LEDGER };
        const queuePayload = { updated_at_kst: `${todayKST()} (Mobile Sync)`, pending: PENDING_QUEUE };
        await putJsonFile(cfg, "data/ledger.json", ledgerPayload, `chore(ledger): mobile status sync (${todayKST()})`);
        await putJsonFile(cfg, "docs/data/ledger.json", ledgerPayload, `chore(ledger): docs sync (${todayKST()})`);
        if (PENDING_QUEUE.length > 0) {
          await putJsonFile(cfg, "data/research_queue.json", queuePayload, `chore(queue): pending company research (${todayKST()})`);
          await putJsonFile(cfg, "docs/data/research_queue.json", queuePayload, `chore(queue): docs sync (${todayKST()})`);
        }
        HAS_DIRTY = false;
        btn.classList.add("hidden");
        showToast("상태와 조사 대기 목록이 GitHub에 영구 저장되었습니다!");
      } catch (e) {
        showToast(`저장 실패: ${e.message}`);
      } finally {
        btn.disabled = false;
        btn.textContent = "GitHub 저장";
      }
    }

    boot();
  </script>
</body>
</html>
"""


def build_dashboard(data_dir: Path, docs_dir: Path) -> Path:
    """data/*.json을 docs/data/로 복사하고 정적 모바일 대시보드(docs/index.html)를 생성한다."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    docs_data = docs_dir / "data"
    docs_data.mkdir(parents=True, exist_ok=True)

    now_label = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    defaults = {
        "jobs.json": {"updated_at_kst": now_label, "run_status": "성공", "failed_channels": [], "blocked_count": 0, "stats": {}, "jobs": []},
        "ledger.json": {"updated_at_kst": now_label, "entries": {}},
        "companies.json": {"updated_at_kst": now_label, "companies": {}},
        "research_queue.json": {"updated_at_kst": now_label, "pending": []},
    }
    for fname, fallback in defaults.items():
        src = data_dir / fname
        dst = docs_data / fname
        if src.exists():
            shutil.copy2(src, dst)
        else:
            dst.write_text(json.dumps(fallback, ensure_ascii=False, indent=2), encoding="utf-8")

    (docs_dir / "manifest.webmanifest").write_text(
        json.dumps(PWA_MANIFEST, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    index_path = docs_dir / "index.html"
    index_path.write_text(DASHBOARD_HTML, encoding="utf-8")
    return index_path
