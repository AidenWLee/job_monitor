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
      <div>
        <h1 class="text-sm sm:text-base font-bold tracking-tight flex items-center gap-1.5">
          <span>💼 채용 모니터링 · 관리보드</span>
          <span class="text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 px-1.5 py-0.5 rounded">v2</span>
        </h1>
        <p id="updatedAt" class="text-[11px] text-slate-300">데이터 불러오는 중...</p>
      </div>
      <div class="flex items-center gap-1.5">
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
        📋 채용 공고 보드 <span id="tabJobsCount" class="ml-1 text-[10px] bg-slate-700 px-1.5 py-0.5 rounded-full">0</span>
      </button>
      <button id="tabCompanies" onclick="switchBoard('companies')" class="flex-1 py-2 text-xs font-bold border-b-2 border-transparent text-slate-400 hover:text-slate-200 transition">
        🏢 기업 정보 보드 <span id="tabCompaniesCount" class="ml-1 text-[10px] bg-slate-800 px-1.5 py-0.5 rounded-full">0</span>
      </button>
    </div>
  </header>

  <main class="max-w-3xl mx-auto px-3.5 pt-3 space-y-4">
    <!-- ==================== 1. 채용 공고 보드 ==================== -->
    <div id="boardJobs" class="space-y-4">
      <!-- 요약 지표 -->
      <section class="grid grid-cols-4 gap-2">
        <div class="bg-white rounded-xl p-2.5 border border-slate-200 shadow-xs text-center">
          <div class="text-[11px] text-slate-500">전체 활성</div>
          <div id="statTotal" class="text-lg font-extrabold text-slate-900">0</div>
        </div>
        <div class="bg-white rounded-xl p-2.5 border border-emerald-200 shadow-xs text-center">
          <div class="text-[11px] text-emerald-700 font-medium">오늘 신규</div>
          <div id="statNew" class="text-lg font-extrabold text-emerald-600">0</div>
        </div>
        <div class="bg-white rounded-xl p-2.5 border border-indigo-200 shadow-xs text-center">
          <div class="text-[11px] text-indigo-700 font-medium">적합도 상</div>
          <div id="statHigh" class="text-lg font-extrabold text-indigo-600">0</div>
        </div>
        <div class="bg-white rounded-xl p-2.5 border border-amber-200 shadow-xs text-center">
          <div class="text-[11px] text-amber-700 font-medium">내 관심</div>
          <div id="statPinned" class="text-lg font-extrabold text-amber-600">0</div>
        </div>
      </section>

      <!-- 내 관심 공고 고정 영역 -->
      <section id="pinnedSection" class="hidden space-y-2">
        <div class="flex items-center justify-between">
          <h2 class="text-xs font-bold uppercase tracking-wider text-amber-800 flex items-center gap-1.5">
            <span>📌 내 관심 공고</span>
            <span id="pinnedCount" class="bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded-full text-[11px]">0</span>
          </h2>
          <span class="text-[11px] text-slate-500">관심 · 지원예정 · 지원완료 고정</span>
        </div>
        <div id="pinnedList" class="space-y-2.5"></div>
      </section>

      <!-- 검색 · 정렬 · 필터 컨트롤 -->
      <section class="bg-white rounded-xl p-3 border border-slate-200 shadow-xs space-y-2.5">
        <div class="flex flex-col sm:flex-row gap-2">
          <input id="searchInput" type="search" oninput="render()" placeholder="기업명 · 공고명 · 근무지 · 직급 · 예상기업 검색..." class="flex-1 text-sm bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900" />
          <select id="sortSelect" onchange="render()" class="text-xs font-semibold bg-slate-900 text-white rounded-lg px-2.5 py-2 focus:outline-none">
            <option value="fit">정렬: 추천순 (적합도)</option>
            <option value="deadline">정렬: 마감 임박순 (D-day)</option>
            <option value="newest">정렬: 최신 수집순</option>
            <option value="salary">정렬: 10년차 예상 연봉순</option>
            <option value="pass_prob">정렬: 합격 가능성 높은 순</option>
            <option value="desire">정렬: 가고 싶은 정도 순</option>
          </select>
        </div>

        <!-- 1행 필터: 적합도 + 오늘 신규 -->
        <div class="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5">
          <button onclick="setTierFilter('ALL')" data-tier="ALL" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-900 text-white">전체</button>
          <button onclick="setTierFilter('상')" data-tier="상" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">적합도 상</button>
          <button onclick="setTierFilter('중')" data-tier="중" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">적합도 중</button>
          <button onclick="setTierFilter('하')" data-tier="하" class="tier-btn shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">적합도 하</button>
          <button id="newOnlyBtn" onclick="toggleNewOnly()" class="shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">✨ 오늘 신규만</button>
        </div>

        <!-- 2행 필터: 고용형태 · 트랙 · 상태 -->
        <div class="grid grid-cols-3 gap-1.5">
          <select id="empFilter" onchange="render()" class="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-slate-700">
            <option value="ALL">고용: 전체</option>
            <option value="REGULAR">정규직만 (계약직 제외)</option>
            <option value="CONTRACT">계약직만</option>
            <option value="HEADHUNT">헤드헌팅만</option>
          </select>
          <select id="trackFilter" onchange="render()" class="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-slate-700">
            <option value="ALL">트랙: 전체</option>
            <option value="H1">H1 재단·학술</option>
            <option value="H2">H2 바이오·R&D</option>
            <option value="H3">H3 메디컬·MSL</option>
            <option value="H4">H4 CSR·HR</option>
          </select>
          <select id="statusFilter" onchange="render()" class="text-[11px] bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-slate-700">
            <option value="ALL">상태: 전체</option>
            <option value="미정">미정</option>
            <option value="관심">관심</option>
            <option value="지원예정">지원예정</option>
            <option value="지원완료">지원완료</option>
          </select>
        </div>
      </section>

      <!-- 공고 리스트 -->
      <section class="space-y-2.5">
        <div class="flex items-center justify-between text-xs text-slate-500">
          <span id="listSummary">공고 0건</span>
          <label class="flex items-center gap-1 cursor-pointer select-none">
            <input id="showPassedChk" type="checkbox" onchange="render()" class="rounded border-slate-300" />
            <span>패스 공고 보기</span>
          </label>
        </div>
        <div id="jobList" class="space-y-3"></div>
      </section>
    </div>

    <!-- ==================== 2. 기업 정보 보드 ==================== -->
    <div id="boardCompanies" class="hidden space-y-4">
      <!-- 새 기업 조사 바로 요청 -->
      <section class="bg-white rounded-xl p-3.5 border border-indigo-200 shadow-xs space-y-2">
        <div class="flex items-center justify-between">
          <h2 class="text-xs font-bold text-indigo-900">🔍 새 기업 상세 조사 요청</h2>
          <span class="text-[11px] text-slate-500">개요 · 인지도 · 평균연봉 · 10년차 예상연봉 · 메모</span>
        </div>
        <div class="flex gap-2">
          <input id="newCompanyInput" type="text" placeholder="조사할 기업명 입력 (예: 유한양행, 삼성바이오로직스, 아산사회복지재단)" class="flex-1 text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-600" />
          <button onclick="requestCompanyResearch(document.getElementById('newCompanyInput').value.trim(), '')" class="shrink-0 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white px-3.5 py-2 rounded-lg transition">
            조사 요청
          </button>
        </div>
        <p class="text-[11px] text-slate-500">연동 설정의 PAT에 <strong>Actions: Read and write</strong> 권한이 있으면 즉시 백그라운드 조사가 시작되며 1~2분 뒤 자동 반영됩니다.</p>
      </section>

      <!-- 기업 보드 검색/정렬 -->
      <section class="flex gap-2">
        <input id="companySearch" type="search" oninput="renderCompanies()" placeholder="조사된 기업명 · 업종 · 메모 검색..." class="flex-1 text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-slate-900" />
        <select id="companySort" onchange="renderCompanies()" class="text-xs font-semibold bg-slate-900 text-white rounded-lg px-2.5 py-2">
          <option value="salary">10년차 예상 연봉순</option>
          <option value="updated">최근 조사순</option>
          <option value="name">기업명순</option>
        </select>
      </section>

      <div id="companyBoardList" class="space-y-3"></div>
    </div>
  </main>

  <!-- 기업 상세 리포트 모달 -->
  <div id="companyModal" class="hidden fixed inset-0 z-50 bg-slate-900/60 flex items-end sm:items-center justify-center p-0 sm:p-4">
    <div class="bg-white w-full sm:max-w-lg rounded-t-2xl sm:rounded-2xl p-4 sm:p-5 space-y-3 shadow-xl max-h-[85vh] overflow-y-auto">
      <div class="flex items-start justify-between gap-2 border-b border-slate-100 pb-2.5">
        <div>
          <h3 id="cmTitle" class="text-base font-bold text-slate-900">기업 리포트</h3>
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
        <h3 class="text-sm font-bold text-slate-900">GitHub 연동 설정 (상태 저장 · 기업조사 요청)</h3>
        <button onclick="closeSettings()" class="text-slate-400 hover:text-slate-700 text-lg leading-none">✕</button>
      </div>
      <p class="text-xs text-slate-600 leading-relaxed">
        Fine-grained PAT에 <strong>Contents (Read &amp; write)</strong>를 주면 상태 저장이, <strong>Actions (Read &amp; write)</strong>를 추가하면 웹에서 원클릭 기업 조사 요청이 동작합니다. 토큰은 현재 기기 브라우저에만 저장됩니다.
      </p>
      <div class="space-y-2 text-xs">
        <label class="block">
          <span class="text-slate-600 font-medium">GitHub Owner (아이디)</span>
          <input id="ghOwner" type="text" placeholder="AidenWLee" class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
        <label class="block">
          <span class="text-slate-600 font-medium">Repository 이름</span>
          <input id="ghRepo" type="text" placeholder="job_monitor" class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
        <label class="block">
          <span class="text-slate-600 font-medium">Branch</span>
          <input id="ghBranch" type="text" value="main" class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
        <label class="block">
          <span class="text-slate-600 font-medium">Fine-grained PAT</span>
          <input id="ghToken" type="password" placeholder="github_pat_..." class="mt-1 w-full border border-slate-200 rounded-lg px-2.5 py-2" />
        </label>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button onclick="closeSettings()" class="text-xs px-3 py-2 rounded-lg bg-slate-100 text-slate-700 font-medium">취소</button>
        <button onclick="saveSettings()" class="text-xs px-4 py-2 rounded-lg bg-slate-900 text-white font-semibold">저장</button>
      </div>
    </div>
  </div>

  <!-- 토스트 알림 -->
  <div id="toast" class="hidden fixed bottom-5 left-1/2 -translate-x-1/2 z-50 bg-slate-900 text-white text-xs font-medium px-4 py-2.5 rounded-full shadow-lg max-w-[90vw] text-center"></div>

  <script>
    const STATUS_LIST = ["미정", "관심", "지원예정", "지원완료", "패스"];
    const PASS_REASONS = ["직무무관", "연차", "지역", "처우", "기관", "계약직", "기타"];
    const PINNED_SET = new Set(["관심", "지원예정", "지원완료"]);
    const TIER_WEIGHT = { "상": 3, "중": 2, "하": 1 };
    const STORAGE_LEDGER_KEY = "job_monitor_ledger_v2";
    const STORAGE_GH_KEY = "job_monitor_gh_cfg_v1";

    let JOBS = [];
    let LEDGER = {};
    let COMPANIES = {};
    let TIER_FILTER = "ALL";
    let NEW_ONLY = false;
    let ACTIVE_BOARD = "jobs";
    let HAS_DIRTY = false;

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

    function showToast(msg, ms = 3000) {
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
      if (diff < 0) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-rose-100 text-rose-700 font-bold">⏰ 마감(${esc(deadline)})</span>`;
      if (diff === 0) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-rose-600 text-white font-bold">⏰ D-DAY</span>`;
      if (diff <= 5) return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 border border-rose-200 font-bold">⏰ D-${diff} (${esc(deadline.slice(5))})</span>`;
      return `<span class="text-[11px] px-2 py-0.5 rounded-md bg-sky-50 text-sky-700 font-semibold">⏰ D-${diff} (${esc(deadline.slice(5))})</span>`;
    }

    function elapsedLabel(dateStr) {
      const diff = daysDiff(dateStr);
      if (diff === null) return "";
      const passed = -diff;
      return passed <= 0 ? "오늘 변경" : `경과 +${passed}일`;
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
      const [jobsRes, ledgerRes, compRes] = await Promise.all([
        fetch(`./data/jobs.json?t=${ts}`).then(r => r.json()).catch(() => ({ jobs: [], updated_at_kst: "-" })),
        fetch(`./data/ledger.json?t=${ts}`).then(r => r.json()).catch(() => ({ entries: {} })),
        fetch(`./data/companies.json?t=${ts}`).then(r => r.json()).catch(() => ({ companies: {} })),
      ]);

      JOBS = jobsRes.jobs || [];
      COMPANIES = compRes.companies || {};
      const serverLedger = ledgerRes.entries || {};
      const localLedger = JSON.parse(localStorage.getItem(STORAGE_LEDGER_KEY) || "{}");
      LEDGER = { ...serverLedger, ...localLedger };

      document.getElementById("updatedAt").textContent = `최근 갱신: ${jobsRes.updated_at_kst || "-"}`;
      document.getElementById("tabJobsCount").textContent = JOBS.length;
      document.getElementById("tabCompaniesCount").textContent = Object.keys(COMPANIES).length;

      const cfg = getGhCfg();
      if (cfg.token && Object.keys(localLedger).length > 0) {
        HAS_DIRTY = true;
        document.getElementById("syncBtn").classList.remove("hidden");
      }
      render();
      renderCompanies();
    }

    function getEntry(job) {
      return LEDGER[job.fingerprint] || {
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
    }

    function updateStatus(fp, newStatus) {
      const job = JOBS.find(j => j.fingerprint === fp);
      if (!job) return;
      const entry = getEntry(job);
      entry.status = newStatus;
      entry.status_updated_at = todayKST();
      if (newStatus === "지원완료" && !entry.applied_at) entry.applied_at = todayKST();
      if (newStatus !== "패스") entry.pass_reason = "";
      LEDGER[fp] = entry;
      persistLocal();
      render();
      showToast(`'${newStatus}' 상태로 저장되었습니다.`);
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
    }

    function persistLocal() {
      localStorage.setItem(STORAGE_LEDGER_KEY, JSON.stringify(LEDGER));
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

    function toggleNewOnly() {
      NEW_ONLY = !NEW_ONLY;
      const btn = document.getElementById("newOnlyBtn");
      btn.className = NEW_ONLY
        ? "shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-600 text-white"
        : "shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200";
      render();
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

    function confBadge(conf) {
      if (conf === "VERIFIED") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">VERIFIED</span>`;
      if (conf === "ESTIMATE") return `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">ESTIMATE</span>`;
      return `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">MISSING</span>`;
    }

    function renderCard(job, isPinnedCard = false) {
      const entry = getEntry(job);
      const compReport = findCompanyReport(job);
      const reqComp = targetCompanyName(job);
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
            <span class="font-bold text-violet-900">🔎 예상 기업: ${esc(job.inferred_client || "미특정(단서 부족)")}</span>
            <span class="text-[10px] text-violet-600">${esc(job.headhunter_firm || "서치펌")}</span>
          </div>
          ${job.inferred_evidence ? `<div class="text-[11px] text-violet-800">추정 근거: ${esc(job.inferred_evidence)}</div>` : ""}
          ${job.company_clues ? `<div class="text-[11px] text-slate-600">하단 기업단서: ${esc(job.company_clues)}</div>` : ""}
        </div>` : "";

      const statusBtns = STATUS_LIST.map(st => {
        const active = entry.status === st;
        const activeStyle = st === "패스"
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

      const companyActionBtn = compReport
        ? `<button onclick="openCompanyModal('${esc(compReport.company_key)}')" class="text-[11px] font-bold px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-800 border border-emerald-200 hover:bg-emerald-100">🏢 기업 리포트 보기</button>`
        : `<button onclick="requestCompanyResearch('${esc(reqComp).replace(/'/g, "\\'")}', '${esc(job.id)}')" class="text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100">🔍 기업 조사 요청</button>`;

      const est10y = (compReport && compReport.expected_10y_salary) || job.estimated_salary_10y || "미확인";
      const estConf = (compReport && compReport.salary_confidence) || job.salary_confidence || "MISSING";

      return `
        <article class="bg-white rounded-xl p-3.5 border ${isPinnedCard ? "border-amber-300 ring-1 ring-amber-100" : "border-slate-200"} shadow-xs space-y-2.5">
          <div class="flex items-start justify-between gap-2">
            <div class="space-y-1 min-w-0">
              <div class="flex flex-wrap items-center gap-1">
                <span class="text-[11px] font-bold px-2 py-0.5 rounded-full ${tierColors[job.fit_tier] || tierColors["중"]}">적합도 ${esc(job.fit_tier)} (${job.fit_score})</span>
                ${job.is_new_today ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800">오늘 신규</span>` : ""}
                <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">${esc(job.track_tag)}</span>
                ${job.is_contract ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">계약직</span>` : `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">정규직</span>`}
                ${job.is_headhunter ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-violet-100 text-violet-700">헤드헌팅</span>` : ""}
              </div>
              <div class="text-xs font-bold text-slate-600">${esc(job.company)} <span class="font-normal text-slate-400">· ${(job.channels || []).map(esc).join(", ")}</span></div>
              <h3 class="text-sm font-bold text-slate-900 leading-snug">
                ${job.url ? `<a href="${esc(job.url)}" target="_blank" rel="noopener noreferrer" class="hover:underline text-slate-900">${esc(job.title)} ↗</a>` : esc(job.title)}
              </h3>
            </div>
            <div class="shrink-0 flex flex-col items-end gap-1">
              ${dDayBadge(job.deadline)}
              ${isPinnedCard && entry.status_updated_at ? `<span class="text-[10px] text-amber-700 font-semibold">${esc(elapsedLabel(entry.status_updated_at))}</span>` : ""}
            </div>
          </div>

          <!-- Muse 스타일 핵심 메타 칩 -->
          <div class="flex flex-wrap gap-1.5 text-[11px]">
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700">📍 ${esc(job.location || "미확인")}</span>
            <span class="px-2 py-0.5 rounded-md ${job.is_contract ? "bg-rose-50 text-rose-700 font-semibold" : "bg-slate-100 text-slate-700"}">💼 ${esc(job.employment_type || "미확인")}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700">🎖️ 직급: ${esc(job.position_level || "미기재")}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700">⏳ 경력: ${esc(job.experience_req || "미확인")}</span>
            <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700">💰 공고연봉: ${esc(job.salary_info || "회사내규/미기재")}</span>
          </div>

          <!-- 경력 10년차 예상 연봉 바 -->
          <div class="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
            <div class="flex items-center gap-1.5">
              <span class="font-bold text-slate-800">📊 10년차 예상 연봉:</span>
              <span class="font-extrabold text-indigo-700">${esc(est10y)}</span>
              ${confBadge(estConf)}
            </div>
            ${job.salary_basis ? `<span class="text-[10px] text-slate-500">${esc(job.salary_basis)}</span>` : ""}
          </div>

          <div class="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
            <span>합격가능 <strong class="text-slate-800">${esc(job.pass_probability)}</strong></span>
            <span>·</span>
            <span>선호도 <strong class="text-slate-800">${esc(job.desirability)}</strong></span>
            ${job.link_status_note ? `<span>· ${esc(job.link_status_note)}</span>` : ""}
          </div>

          ${hhBox}
          <ul class="space-y-0.5">${summaryHtml}</ul>

          ${!isCompact && (job.strength_point || job.risk_point) ? `
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-[11px]">
              ${job.strength_point ? `<div class="bg-emerald-50 text-emerald-900 rounded-lg px-2.5 py-1.5"><strong>강점:</strong> ${esc(job.strength_point)}</div>` : ""}
              ${job.risk_point ? `<div class="bg-amber-50 text-amber-900 rounded-lg px-2.5 py-1.5"><strong>체크:</strong> ${esc(job.risk_point)}</div>` : ""}
            </div>` : ""}

          <div class="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-1">${statusBtns}</div>
            <div class="flex items-center gap-1.5">
              ${companyActionBtn}
            </div>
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
          const sa = (ca && ca.expected_10y_min) || a.estimated_salary_10y_min || 0;
          const sb = (cb && cb.expected_10y_min) || b.estimated_salary_10y_min || 0;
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
        // default: fit
        if ((b.fit_score || 0) !== (a.fit_score || 0)) return (b.fit_score || 0) - (a.fit_score || 0);
        return (b.is_new_today ? 1 : 0) - (a.is_new_today ? 1 : 0);
      });
      return arr;
    }

    function render() {
      const q = (document.getElementById("searchInput").value || "").trim().toLowerCase();
      const empMode = document.getElementById("empFilter").value;
      const trackMode = document.getElementById("trackFilter").value;
      const statusMode = document.getElementById("statusFilter").value;
      const showPassed = document.getElementById("showPassedChk").checked;

      // 클라이언트 측에서도 과거 마감일 공고는 한 번 더 안전하게 제외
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
        if (!showPassed && st === "패스") return false;
        if (TIER_FILTER !== "ALL" && j.fit_tier !== TIER_FILTER) return false;
        if (NEW_ONLY && !j.is_new_today) return false;
        if (empMode === "REGULAR" && j.is_contract) return false;
        if (empMode === "CONTRACT" && !j.is_contract) return false;
        if (empMode === "HEADHUNT" && !j.is_headhunter) return false;
        if (trackMode !== "ALL" && j.track_tag !== trackMode) return false;
        if (statusMode !== "ALL" && st !== statusMode) return false;
        if (q) {
          const hay = `${j.company} ${j.title} ${j.location} ${j.position_level} ${j.inferred_client} ${(j.summary_lines || []).join(" ")}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const sorted = sortJobs(filtered);
      document.getElementById("statTotal").textContent = liveJobs.length;
      document.getElementById("statNew").textContent = liveJobs.filter(j => j.is_new_today).length;
      document.getElementById("statHigh").textContent = liveJobs.filter(j => j.fit_tier === "상").length;
      document.getElementById("statPinned").textContent = pinned.length;
      document.getElementById("tabJobsCount").textContent = liveJobs.length;
      document.getElementById("listSummary").textContent = `표시 공고 ${sorted.length}건`;

      const listEl = document.getElementById("jobList");
      if (sorted.length === 0) {
        listEl.innerHTML = `<div class="bg-white rounded-xl p-8 text-center text-sm text-slate-500 border border-slate-200">조건에 맞는 공고가 없습니다.</div>`;
      } else {
        listEl.innerHTML = sorted.map(j => renderCard(j, false)).join("");
      }
    }

    function renderCompanies() {
      const q = (document.getElementById("companySearch").value || "").trim().toLowerCase();
      const sortMode = document.getElementById("companySort").value;
      const list = Object.values(COMPANIES).filter(c => {
        if (!q) return true;
        const hay = `${c.company_name} ${c.overview} ${c.reputation} ${c.position_memo}`.toLowerCase();
        return hay.includes(q);
      });

      list.sort((a, b) => {
        if (sortMode === "salary") return (b.expected_10y_min || 0) - (a.expected_10y_min || 0);
        if (sortMode === "updated") return (b.updated_at || "").localeCompare(a.updated_at || "");
        return (a.company_name || "").localeCompare(b.company_name || "", "ko");
      });

      document.getElementById("tabCompaniesCount").textContent = Object.keys(COMPANIES).length;
      const el = document.getElementById("companyBoardList");
      if (list.length === 0) {
        el.innerHTML = `
          <div class="bg-white rounded-xl p-8 text-center space-y-2 border border-slate-200">
            <div class="text-sm font-bold text-slate-700">아직 조사된 기업 정보가 없습니다</div>
            <p class="text-xs text-slate-500">위 입력창에서 기업명을 입력하거나, 공고 카드의 <strong>🔍 기업 조사 요청</strong> 버튼을 누르면 여기에 리포트가 쌓입니다.</p>
          </div>`;
        return;
      }

      el.innerHTML = list.map(c => {
        const linkedCount = JOBS.filter(j => !j.is_expired && (normKey(j.company) === c.company_key || normKey(j.inferred_client) === c.company_key)).length;
        return `
          <article class="bg-white rounded-xl p-4 border border-slate-200 shadow-xs space-y-2.5">
            <div class="flex items-start justify-between gap-2">
              <div>
                <h3 class="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                  <span>🏢 ${esc(c.company_name)}</span>
                  ${linkedCount > 0 ? `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-indigo-100 text-indigo-800">연결 공고 ${linkedCount}건</span>` : ""}
                </h3>
                <div class="text-[11px] text-slate-400">조사일: ${esc(c.updated_at || "-")}</div>
              </div>
              <button onclick="requestCompanyResearch('${esc(c.company_name).replace(/'/g, "\\'")}', '')" class="text-[11px] font-semibold text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded-lg hover:bg-indigo-100">재조사</button>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
              <div class="bg-slate-50 rounded-lg p-2.5 border border-slate-100">
                <div class="text-[10px] text-slate-500 font-semibold">평균 연봉 (${esc(c.avg_salary_source || "출처 미확인")})</div>
                <div class="text-sm font-extrabold text-slate-900 mt-0.5">${esc(c.avg_salary || "미확인")}</div>
              </div>
              <div class="bg-indigo-50/60 rounded-lg p-2.5 border border-indigo-100">
                <div class="text-[10px] text-indigo-700 font-semibold flex items-center gap-1">경력 10년차 예상 연봉 ${confBadge(c.salary_confidence)}</div>
                <div class="text-sm font-extrabold text-indigo-900 mt-0.5">${esc(c.expected_10y_salary || "미확인")}</div>
              </div>
            </div>
            <div class="text-xs text-slate-700 space-y-1.5">
              <div><strong class="text-slate-900">1) 기업 개요:</strong> ${esc(c.overview)}</div>
              <div><strong class="text-slate-900">2) 업종 인지도:</strong> ${esc(c.reputation)}</div>
              ${c.position_memo ? `<div class="bg-amber-50 text-amber-900 rounded-lg px-2.5 py-1.5"><strong>포지션 메모:</strong> ${esc(c.position_memo)}</div>` : ""}
            </div>
          </article>`;
      }).join("");
    }

    function openCompanyModal(companyKey) {
      const c = COMPANIES[companyKey];
      if (!c) return;
      document.getElementById("cmTitle").textContent = `🏢 ${c.company_name}`;
      document.getElementById("cmDate").textContent = `최근 조사일: ${c.updated_at || "-"}`;
      document.getElementById("cmBody").innerHTML = `
        <div class="grid grid-cols-2 gap-2">
          <div class="bg-slate-50 rounded-lg p-2.5 border border-slate-100">
            <div class="text-[10px] text-slate-500">평균 연봉</div>
            <div class="font-bold text-slate-900 mt-0.5">${esc(c.avg_salary)}</div>
            <div class="text-[10px] text-slate-400 mt-0.5">${esc(c.avg_salary_source)}</div>
          </div>
          <div class="bg-indigo-50 rounded-lg p-2.5 border border-indigo-100">
            <div class="text-[10px] text-indigo-700">10년차 예상 ${confBadge(c.salary_confidence)}</div>
            <div class="font-bold text-indigo-900 mt-0.5">${esc(c.expected_10y_salary)}</div>
          </div>
        </div>
        <div><strong class="text-slate-900">기업 개요:</strong><p class="mt-0.5 leading-relaxed">${esc(c.overview)}</p></div>
        <div><strong class="text-slate-900">업종 내 인지도:</strong><p class="mt-0.5 leading-relaxed">${esc(c.reputation)}</p></div>
        <div class="bg-amber-50 text-amber-900 rounded-lg p-2.5"><strong>포지션 메모:</strong><p class="mt-0.5 leading-relaxed">${esc(c.position_memo)}</p></div>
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

    async function requestCompanyResearch(companyName, jobId) {
      if (!companyName && !jobId) {
        showToast("조사할 기업명을 입력해 주세요.");
        return;
      }
      const cfg = getGhCfg();
      if (!cfg.owner || !cfg.repo || !cfg.token) {
        showToast("연동 설정에서 GitHub PAT를 먼저 저장해 주세요.");
        openSettings();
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
            inputs: { company: companyName || "", job_id: jobId || "" },
          }),
        });
        if (resp.status === 204) {
          showToast(`'${companyName || jobId}' 기업 조사 시작됨! 1~2분 뒤 새로고침하세요.`, 4500);
          const inp = document.getElementById("newCompanyInput");
          if (inp) inp.value = "";
        } else if (resp.status === 403 || resp.status === 404) {
          showToast("PAT에 Actions(Read & write) 권한이 필요합니다. GitHub 토큰 설정을 확인해 주세요.", 5000);
        } else {
          showToast(`조사 요청 실패 (HTTP ${resp.status})`);
        }
      } catch (e) {
        showToast("조사 요청 중 네트워크 오류가 발생했습니다.");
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
        const payload = {
          updated_at_kst: `${todayKST()} (Mobile Sync)`,
          entries: LEDGER,
        };
        const contentB64 = btoa(unescape(encodeURIComponent(JSON.stringify(payload, null, 2))));
        for (const path of ["data/ledger.json", "docs/data/ledger.json"]) {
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
              message: `chore(ledger): mobile status sync (${todayKST()})`,
              content: contentB64,
              branch: cfg.branch,
              ...(sha ? { sha } : {}),
            }),
          });
          if (!putRes.ok) throw new Error(`HTTP ${putRes.status}`);
        }
        HAS_DIRTY = false;
        btn.classList.add("hidden");
        showToast("GitHub에 상태가 영구 저장되었습니다!");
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

    defaults = {
        "jobs.json": {"updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"), "stats": {}, "jobs": []},
        "ledger.json": {"updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"), "entries": {}},
        "companies.json": {"updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"), "companies": {}},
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
