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
  <title>채용 모니터링 · 관리보드</title>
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
        <div class="flex items-center gap-2">
          <h1 class="text-sm sm:text-base font-bold truncate">채용 모니터링 보드</h1>
          <span id="sync-badge" class="text-[10px] px-1.5 py-0.5 rounded bg-slate-700 text-slate-200">로컬</span>
        </div>
        <p id="updated-at" class="text-[11px] text-slate-300 truncate">업데이트 확인 중...</p>
      </div>
      <div class="flex items-center gap-1.5 shrink-0">
        <button id="btn-sync-now" class="text-[11px] px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 font-semibold hidden">GitHub 저장</button>
        <button id="btn-settings" class="text-xs px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700">연동 설정</button>
      </div>
    </div>
    <!-- 슬림 KPI 바 -->
    <div class="max-w-3xl mx-auto px-3.5 pb-2 flex items-center gap-2 text-[11px] overflow-x-auto no-scrollbar">
      <span class="px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">오늘 신규 <b id="kpi-new">0</b></span>
      <span class="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-200 border border-emerald-400/30">내 관심·진행 <b id="kpi-pin">0</b></span>
      <span class="px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-200 border border-rose-400/30">마감임박(D-7) <b id="kpi-soon">0</b></span>
      <span class="px-2 py-0.5 rounded-full bg-slate-700 text-slate-200">활성 전체 <b id="kpi-total">0</b></span>
    </div>
  </header>

  <main class="max-w-3xl mx-auto px-3.5 mt-3 space-y-3.5">
    <!-- 최상단 고정: 내 관심 공고 -->
    <section id="pinned-section" class="hidden">
      <div class="flex items-center justify-between mb-1.5">
        <h2 class="text-xs font-bold text-slate-700 uppercase tracking-wide">내 관심 공고 (관심 · 지원예정 · 지원완료)</h2>
        <span id="pinned-count" class="text-[11px] text-slate-500">0건</span>
      </div>
      <div id="pinned-list" class="space-y-2"></div>
    </section>

    <!-- 독립 필터 & 정렬 바 -->
    <section class="bg-white rounded-2xl p-3 border border-slate-200 shadow-xs space-y-2">
      <div class="grid grid-cols-3 gap-1.5">
        <select id="f-status" class="text-xs border border-slate-200 rounded-lg px-2 py-2 bg-white font-medium">
          <option value="active">상태: 활성 전체</option>
          <option value="all">상태: 패스 포함</option>
          <option value="미정">상태: 미정</option>
          <option value="관심">상태: 관심</option>
          <option value="지원예정">상태: 지원예정</option>
          <option value="지원완료">상태: 지원완료</option>
          <option value="패스">상태: 패스</option>
        </select>
        <select id="f-fit" class="text-xs border border-slate-200 rounded-lg px-2 py-2 bg-white font-medium">
          <option value="all">적합도: 전체</option>
          <option value="new">오늘 신규만</option>
          <option value="상">적합도: 상</option>
          <option value="중">적합도: 중</option>
          <option value="하">적합도: 하</option>
        </select>
        <select id="f-sort" class="text-xs border border-slate-200 rounded-lg px-2 py-2 bg-white font-medium">
          <option value="fit">정렬: 적합도순</option>
          <option value="deadline">정렬: 마감임박순</option>
          <option value="latest">정렬: 최신순</option>
        </select>
      </div>
      <div class="flex items-center justify-between gap-2 pt-0.5">
        <input id="f-search" type="search" placeholder="기업명·직무·키워드 검색..." class="w-full text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-1 focus:ring-indigo-400" />
        <label class="flex items-center gap-1 text-[11px] text-slate-600 shrink-0 cursor-pointer select-none">
          <input id="f-hide-contract" type="checkbox" class="rounded border-slate-300" />
          계약직 숨김
        </label>
      </div>
    </section>

    <!-- 공고 카드 목록 -->
    <section id="jobs-list" class="space-y-2.5"></section>
  </main>

  <!-- 패스 사유 선택 모달 -->
  <div id="pass-modal" class="fixed inset-0 z-40 bg-slate-900/50 hidden items-end sm:items-center justify-center p-3">
    <div class="bg-white w-full max-w-md rounded-2xl p-4 shadow-xl space-y-3">
      <div class="flex items-center justify-between">
        <h3 class="text-sm font-bold text-slate-900">패스 사유 선택</h3>
        <button id="pass-close" class="text-xs text-slate-400 hover:text-slate-600">닫기</button>
      </div>
      <p id="pass-job-title" class="text-xs text-slate-600 truncate"></p>
      <div class="grid grid-cols-3 gap-2" id="pass-reasons">
        <button data-reason="직무무관" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium">직무무관</button>
        <button data-reason="연차" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium">연차</button>
        <button data-reason="지역" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium">지역</button>
        <button data-reason="처우" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium">처우</button>
        <button data-reason="기관" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium">기관</button>
        <button data-reason="계약직" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium">계약직</button>
        <button data-reason="기타" class="pass-chip text-xs py-2 rounded-lg border border-slate-200 hover:bg-rose-50 hover:border-rose-300 font-medium col-span-3">기타</button>
      </div>
    </div>
  </div>

  <!-- GitHub 영구 동기화 설정 모달 -->
  <div id="settings-modal" class="fixed inset-0 z-40 bg-slate-900/50 hidden items-end sm:items-center justify-center p-3">
    <div class="bg-white w-full max-w-md rounded-2xl p-4 shadow-xl space-y-3">
      <div class="flex items-center justify-between">
        <h3 class="text-sm font-bold text-slate-900">GitHub API 영구 동기화 설정</h3>
        <button id="settings-close" class="text-xs text-slate-400 hover:text-slate-600">닫기</button>
      </div>
      <p class="text-[11px] text-slate-500 leading-relaxed">
        모바일에서 변경한 상태(관심/패스)를 리포지토리의 <code>data/ledger.json</code>에 직접 커밋해 다음 날 자동 수집에 반영합니다. 토큰은 이 기기의 브라우저(localStorage)에만 저장됩니다.
      </p>
      <div class="space-y-2">
        <input id="gh-repo" type="text" placeholder="owner/repo (예: aiden/job-monitor)" class="w-full text-xs border border-slate-200 rounded-lg px-2.5 py-2" />
        <input id="gh-branch" type="text" placeholder="브랜치 (기본: main)" class="w-full text-xs border border-slate-200 rounded-lg px-2.5 py-2" />
        <input id="gh-token" type="password" placeholder="Fine-grained PAT (Contents: Read & Write)" class="w-full text-xs border border-slate-200 rounded-lg px-2.5 py-2" />
      </div>
      <div class="flex justify-end gap-2 pt-1">
        <button id="settings-clear" class="text-xs px-3 py-1.5 rounded-lg border border-slate-200 text-slate-600">초기화</button>
        <button id="settings-save" class="text-xs px-3.5 py-1.5 rounded-lg bg-slate-900 text-white font-semibold">저장</button>
      </div>
    </div>
  </div>

  <script>
    const FALLBACK_JOBS = __INLINE_JOBS_JSON__;
    const FALLBACK_LEDGER = __INLINE_LEDGER_JSON__;
    const FALLBACK_COMPANIES = __INLINE_COMPANIES_JSON__;

    const LS_LEDGER_KEY = "job_monitor_ledger_v1";
    const LS_GH_KEY = "job_monitor_gh_cfg_v1";

    let jobsPayload = FALLBACK_JOBS;
    let ledgerEntries = { ...(FALLBACK_LEDGER.entries || {}) };
    let companiesMap = { ...(FALLBACK_COMPANIES.companies || {}) };
    let pendingPassJobId = null;
    let hasUnsavedGhChanges = false;

    function todayKST() {
      const now = new Date(Date.now() + 9 * 3600 * 1000);
      return now.toISOString().slice(0, 10);
    }

    function esc(s) {
      return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function calcDday(deadline) {
      if (!deadline || !/^\d{4}-\d{2}-\d{2}$/.test(deadline)) return { label: deadline || "상시", num: 9999, urgent: false };
      const diff = Math.floor((new Date(deadline + "T00:00:00Z") - new Date(todayKST() + "T00:00:00Z")) / 86400000);
      if (diff < 0) return { label: "마감", num: -1, urgent: false };
      if (diff === 0) return { label: "D-Day", num: 0, urgent: true };
      return { label: `D-${diff}`, num: diff, urgent: diff <= 7 };
    }

    function calcElapsed(dateStr) {
      if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return "";
      const diff = Math.max(0, Math.floor((new Date(todayKST() + "T00:00:00Z") - new Date(dateStr + "T00:00:00Z")) / 86400000));
      return diff === 0 ? "오늘 변경" : `경과 ${diff}일`;
    }

    function loadLocalState() {
      try {
        const saved = JSON.parse(localStorage.getItem(LS_LEDGER_KEY) || "{}");
        ledgerEntries = { ...ledgerEntries, ...saved };
      } catch (_) {}
    }

    function saveLocalState() {
      localStorage.setItem(LS_LEDGER_KEY, JSON.stringify(ledgerEntries));
    }

    function getGhConfig() {
      try { return JSON.parse(localStorage.getItem(LS_GH_KEY) || "{}"); } catch (_) { return {}; }
    }

    function updateSyncUi() {
      const cfg = getGhConfig();
      const badge = document.getElementById("sync-badge");
      const btn = document.getElementById("btn-sync-now");
      if (cfg.repo && cfg.token) {
        badge.textContent = hasUnsavedGhChanges ? "미저장 변경" : "GitHub 연동됨";
        badge.className = hasUnsavedGhChanges
          ? "text-[10px] px-1.5 py-0.5 rounded bg-amber-500 text-slate-950 font-semibold"
          : "text-[10px] px-1.5 py-0.5 rounded bg-emerald-600 text-white";
        btn.classList.toggle("hidden", !hasUnsavedGhChanges);
      } else {
        badge.textContent = "로컬 저장";
        badge.className = "text-[10px] px-1.5 py-0.5 rounded bg-slate-700 text-slate-200";
        btn.classList.add("hidden");
      }
    }

    async function commitLedgerToGitHub() {
      const cfg = getGhConfig();
      if (!cfg.repo || !cfg.token) return;
      const branch = cfg.branch || "main";
      const path = "data/ledger.json";
      const apiUrl = `https://api.github.com/repos/${cfg.repo}/contents/${path}`;
      const headers = {
        Authorization: `Bearer ${cfg.token}`,
        Accept: "application/vnd.github+json",
      };
      try {
        let sha = undefined;
        const getResp = await fetch(`${apiUrl}?ref=${encodeURIComponent(branch)}`, { headers });
        if (getResp.ok) {
          const meta = await getResp.json();
          sha = meta.sha;
        }
        const payload = {
          updated_at_kst: new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 16).replace("T", " ") + " KST",
          entries: ledgerEntries,
        };
        const contentB64 = btoa(unescape(encodeURIComponent(JSON.stringify(payload, null, 2))));
        const putResp = await fetch(apiUrl, {
          method: "PUT",
          headers: { ...headers, "Content-Type": "application/json" },
          body: JSON.stringify({
            message: `chore(ledger): update job status from mobile dashboard (${todayKST()})`,
            content: contentB64,
            branch,
            sha,
          }),
        });
        if (!putResp.ok) throw new Error(`HTTP ${putResp.status}`);
        hasUnsavedGhChanges = false;
        updateSyncUi();
        alert("GitHub data/ledger.json에 영구 반영되었습니다.");
      } catch (err) {
        alert("GitHub 동기화 실패: " + err.message + " (로컬에는 저장되어 있습니다)");
      }
    }

    function getStatus(job) {
      const e = ledgerEntries[job.id];
      return e ? e.status : "미정";
    }

    function setJobStatus(jobId, status, passReason = "") {
      const job = (jobsPayload.jobs || []).find(j => j.id === jobId);
      if (!job) return;
      const prev = ledgerEntries[jobId] || {};
      const today = todayKST();
      ledgerEntries[jobId] = {
        job_id: job.id,
        fingerprint: job.fingerprint,
        company: job.company,
        title: job.title,
        status,
        pass_reason: status === "패스" ? passReason : "",
        memo: prev.memo || "",
        status_updated_at: today,
        applied_at: status === "지원완료" ? (prev.applied_at || today) : (prev.applied_at || ""),
      };
      saveLocalState();
      hasUnsavedGhChanges = true;
      updateSyncUi();
      render();
    }

    function findCompanyReport(companyName) {
      const norm = String(companyName || "").toLowerCase().replace(/[^0-9a-z가-힣]+/g, "");
      if (companiesMap[norm]) return companiesMap[norm];
      return Object.values(companiesMap).find(c => norm && c.company_key && norm.includes(c.company_key));
    }

    function renderCard(job, isPinnedView = false) {
      const entry = ledgerEntries[job.id] || {};
      const status = entry.status || "미정";
      const dday = calcDday(job.deadline);
      const elapsed = calcElapsed(status === "지원완료" ? (entry.applied_at || entry.status_updated_at) : entry.status_updated_at);
      const report = findCompanyReport(job.inferred_client && !job.inferred_client.includes("미특정") ? job.inferred_client : job.company);

      const tierStyle = {
        "상": "bg-emerald-50 text-emerald-700 border-emerald-200",
        "중": "bg-amber-50 text-amber-800 border-amber-200",
        "하": "bg-slate-100 text-slate-600 border-slate-200",
      }[job.fit_tier] || "bg-slate-100 text-slate-600";

      const statusStyle = {
        "관심": "bg-indigo-600 text-white",
        "지원예정": "bg-blue-600 text-white",
        "지원완료": "bg-emerald-600 text-white",
        "패스": "bg-slate-400 text-white",
        "미정": "bg-slate-100 text-slate-600",
      }[status] || "bg-slate-100 text-slate-600";

      const summaryHtml = (job.summary_lines || []).slice(0, job.fit_tier === "상" ? 5 : 3)
        .map(line => `<li class="text-xs text-slate-600 leading-snug">• ${esc(line)}</li>`).join("");

      const hhHtml = job.is_headhunter ? `
        <div class="mt-1.5 text-[11px] bg-violet-50 border border-violet-200 text-violet-900 rounded-lg px-2.5 py-1.5">
          <b>헤드헌팅 원청 추정:</b> ${esc(job.inferred_client || "미특정(단서 부족)")}
          ${job.inferred_evidence ? `<span class="text-violet-700"> — ${esc(job.inferred_evidence)}</span>` : ""}
        </div>` : "";

      const reportHtml = report ? `
        <details class="mt-2 text-[11px] bg-slate-50 border border-slate-200 rounded-lg p-2">
          <summary class="font-semibold text-slate-700 cursor-pointer">기업조사 요약 보기 (${esc(report.salary_confidence)})</summary>
          <div class="mt-1.5 space-y-1 text-slate-600">
            <div><b>개요:</b> ${esc(report.overview)}</div>
            <div><b>인지도:</b> ${esc(report.reputation)}</div>
            <div><b>평균 연봉:</b> ${esc(report.avg_salary)} <span class="text-slate-400">(${esc(report.avg_salary_source)})</span></div>
            <div><b>10년차 예상:</b> ${esc(report.expected_10y_salary)} [${esc(report.salary_confidence)}]</div>
            <div><b>주의점:</b> ${esc(report.position_memo)}</div>
          </div>
        </details>` : "";

      return `
        <article class="bg-white rounded-2xl p-3.5 border ${isPinnedView ? "border-indigo-300 ring-1 ring-indigo-100" : "border-slate-200"} shadow-xs">
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-1 mb-1">
                ${job.is_new_today ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-indigo-600 text-white">오늘 신규</span>` : ""}
                <span class="text-[10px] font-bold px-1.5 py-0.5 rounded border ${tierStyle}">적합 ${esc(job.fit_tier)} (${job.fit_score})</span>
                <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded ${statusStyle}">${esc(status)}${entry.pass_reason ? ` · ${esc(entry.pass_reason)}` : ""}</span>
                ${job.is_contract ? `<span class="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200">계약직</span>` : ""}
                <span class="text-[10px] px-1.5 py-0.5 rounded ${dday.urgent ? "bg-rose-600 text-white font-bold" : "bg-slate-100 text-slate-600"}">${esc(dday.label)}</span>
                ${isPinnedView && elapsed ? `<span class="text-[10px] px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">${esc(elapsed)}</span>` : ""}
              </div>
              <div class="text-xs font-semibold text-slate-500">${esc(job.company)} · ${esc(job.location)} · ${(job.channels || []).map(esc).join(", ")}</div>
              <h3 class="text-sm font-bold text-slate-900 mt-0.5 leading-snug">${esc(job.title)}</h3>
            </div>
            ${job.url ? `<a href="${esc(job.url)}" target="_blank" rel="noopener noreferrer" class="shrink-0 text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-slate-900 text-white hover:bg-slate-700">원문 ↗</a>` : ""}
          </div>

          <ul class="mt-2 space-y-0.5">${summaryHtml}</ul>
          ${job.strength_point || job.risk_point ? `
            <div class="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px]">
              ${job.strength_point ? `<span class="text-emerald-700"><b>강점:</b> ${esc(job.strength_point)}</span>` : ""}
              ${job.risk_point ? `<span class="text-amber-700"><b>리스크:</b> ${esc(job.risk_point)}</span>` : ""}
            </div>` : ""}
          ${hhHtml}
          ${reportHtml}

          <div class="mt-2.5 pt-2 border-t border-slate-100 flex items-center justify-between gap-1.5">
            <div class="flex flex-wrap gap-1">
              <button onclick="setJobStatus('${job.id}','관심')" class="text-[11px] px-2 py-1 rounded-md border ${status === '관심' ? 'bg-indigo-600 text-white border-indigo-600' : 'border-slate-200 text-slate-700 hover:bg-slate-50'}">관심</button>
              <button onclick="setJobStatus('${job.id}','지원예정')" class="text-[11px] px-2 py-1 rounded-md border ${status === '지원예정' ? 'bg-blue-600 text-white border-blue-600' : 'border-slate-200 text-slate-700 hover:bg-slate-50'}">지원예정</button>
              <button onclick="setJobStatus('${job.id}','지원완료')" class="text-[11px] px-2 py-1 rounded-md border ${status === '지원완료' ? 'bg-emerald-600 text-white border-emerald-600' : 'border-slate-200 text-slate-700 hover:bg-slate-50'}">지원완료</button>
              <button onclick="openPassModal('${job.id}')" class="text-[11px] px-2 py-1 rounded-md border ${status === '패스' ? 'bg-rose-600 text-white border-rose-600' : 'border-slate-200 text-rose-600 hover:bg-rose-50'}">패스</button>
              ${status !== '미정' ? `<button onclick="setJobStatus('${job.id}','미정')" class="text-[11px] px-1.5 py-1 rounded-md text-slate-400 hover:text-slate-600">초기화</button>` : ""}
            </div>
            <span class="text-[10px] text-slate-400 shrink-0">${esc(job.experience_req)}</span>
          </div>
        </article>`;
    }

    function openPassModal(jobId) {
      const job = (jobsPayload.jobs || []).find(j => j.id === jobId);
      if (!job) return;
      pendingPassJobId = jobId;
      document.getElementById("pass-job-title").textContent = `${job.company} — ${job.title}`;
      const modal = document.getElementById("pass-modal");
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    }

    function closePassModal() {
      pendingPassJobId = null;
      const modal = document.getElementById("pass-modal");
      modal.classList.add("hidden");
      modal.classList.remove("flex");
    }

    function render() {
      const allJobs = jobsPayload.jobs || [];
      document.getElementById("updated-at").textContent = `최근 갱신: ${jobsPayload.updated_at_kst || "-"}`;

      const pinned = allJobs.filter(j => ["관심", "지원예정", "지원완료"].includes(getStatus(j)));
      const nonPassed = allJobs.filter(j => getStatus(j) !== "패스");

      document.getElementById("kpi-new").textContent = nonPassed.filter(j => j.is_new_today).length;
      document.getElementById("kpi-pin").textContent = pinned.length;
      document.getElementById("kpi-soon").textContent = nonPassed.filter(j => calcDday(j.deadline).urgent).length;
      document.getElementById("kpi-total").textContent = nonPassed.length;

      const pinSec = document.getElementById("pinned-section");
      if (pinned.length > 0) {
        pinSec.classList.remove("hidden");
        document.getElementById("pinned-count").textContent = `${pinned.length}건`;
        document.getElementById("pinned-list").innerHTML = pinned.map(j => renderCard(j, true)).join("");
      } else {
        pinSec.classList.add("hidden");
      }

      const fStatus = document.getElementById("f-status").value;
      const fFit = document.getElementById("f-fit").value;
      const fSort = document.getElementById("f-sort").value;
      const fSearch = document.getElementById("f-search").value.trim().toLowerCase();
      const hideContract = document.getElementById("f-hide-contract").checked;

      let filtered = allJobs.filter(j => {
        const st = getStatus(j);
        if (fStatus === "active" && st === "패스") return false;
        if (fStatus !== "active" && fStatus !== "all" && st !== fStatus) return false;
        if (fFit === "new" && !j.is_new_today) return false;
        if (["상", "중", "하"].includes(fFit) && j.fit_tier !== fFit) return false;
        if (hideContract && j.is_contract) return false;
        if (fSearch) {
          const hay = `${j.company} ${j.title} ${j.location} ${j.inferred_client || ""} ${(j.summary_lines || []).join(" ")}`.toLowerCase();
          if (!hay.includes(fSearch)) return false;
        }
        return true;
      });

      filtered.sort((a, b) => {
        if (fSort === "deadline") return calcDday(a.deadline).num - calcDday(b.deadline).num;
        if (fSort === "latest") return (b.first_seen_date || "").localeCompare(a.first_seen_date || "") || (b.fit_score - a.fit_score);
        return (b.fit_score - a.fit_score) || ((b.is_new_today ? 1 : 0) - (a.is_new_today ? 1 : 0));
      });

      const listEl = document.getElementById("jobs-list");
      listEl.innerHTML = filtered.length
        ? filtered.map(j => renderCard(j, false)).join("")
        : `<div class="bg-white rounded-2xl p-8 text-center text-xs text-slate-400 border border-slate-200">조건에 맞는 공고가 없습니다.</div>`;
    }

    async function tryFetchLatestJson() {
      try {
        const [jResp, lResp, cResp] = await Promise.all([
          fetch("./data/jobs.json?t=" + Date.now()),
          fetch("./data/ledger.json?t=" + Date.now()),
          fetch("./data/companies.json?t=" + Date.now()),
        ]);
        if (jResp.ok) jobsPayload = await jResp.json();
        if (lResp.ok) {
          const remoteLedger = await lResp.json();
          const localSaved = JSON.parse(localStorage.getItem(LS_LEDGER_KEY) || "{}");
          ledgerEntries = { ...(remoteLedger.entries || {}), ...localSaved };
        }
        if (cResp.ok) {
          const remoteComp = await cResp.json();
          companiesMap = remoteComp.companies || {};
        }
      } catch (_) {}
      render();
    }

    // Event bindings
    ["f-status", "f-fit", "f-sort", "f-hide-contract"].forEach(id => {
      document.getElementById(id).addEventListener("change", render);
    });
    document.getElementById("f-search").addEventListener("input", render);
    document.getElementById("pass-close").addEventListener("click", closePassModal);
    document.querySelectorAll(".pass-chip").forEach(btn => {
      btn.addEventListener("click", () => {
        if (pendingPassJobId) setJobStatus(pendingPassJobId, "패스", btn.dataset.reason);
        closePassModal();
      });
    });

    document.getElementById("btn-sync-now").addEventListener("click", commitLedgerToGitHub);
    document.getElementById("btn-settings").addEventListener("click", () => {
      const cfg = getGhConfig();
      document.getElementById("gh-repo").value = cfg.repo || "";
      document.getElementById("gh-branch").value = cfg.branch || "main";
      document.getElementById("gh-token").value = cfg.token || "";
      const m = document.getElementById("settings-modal");
      m.classList.remove("hidden");
      m.classList.add("flex");
    });
    document.getElementById("settings-close").addEventListener("click", () => {
      const m = document.getElementById("settings-modal");
      m.classList.add("hidden");
      m.classList.remove("flex");
    });
    document.getElementById("settings-save").addEventListener("click", () => {
      const cfg = {
        repo: document.getElementById("gh-repo").value.trim(),
        branch: document.getElementById("gh-branch").value.trim() || "main",
        token: document.getElementById("gh-token").value.trim(),
      };
      localStorage.setItem(LS_GH_KEY, JSON.stringify(cfg));
      updateSyncUi();
      const m = document.getElementById("settings-modal");
      m.classList.add("hidden");
      m.classList.remove("flex");
    });
    document.getElementById("settings-clear").addEventListener("click", () => {
      localStorage.removeItem(LS_GH_KEY);
      updateSyncUi();
      const m = document.getElementById("settings-modal");
      m.classList.add("hidden");
      m.classList.remove("flex");
    });

    loadLocalState();
    updateSyncUi();
    render();
    tryFetchLatestJson();
  </script>
</body>
</html>
"""


def build_dashboard(data_dir: Path, docs_dir: Path) -> Path:
    """data/*.json을 docs/data/에 미러링하고, 오프라인/파일열기에서도 작동하는 정적 대시보드 HTML을 생성한다."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    docs_data = docs_dir / "data"
    docs_data.mkdir(parents=True, exist_ok=True)

    defaults = {
        "jobs.json": {"updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"), "jobs": []},
        "ledger.json": {"updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"), "entries": {}},
        "companies.json": {"updated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"), "companies": {}},
    }

    loaded: dict[str, dict] = {}
    for fname, fallback in defaults.items():
        src = data_dir / fname
        if src.exists():
            shutil.copy2(src, docs_data / fname)
            loaded[fname] = json.loads(src.read_text(encoding="utf-8"))
        else:
            (docs_data / fname).write_text(json.dumps(fallback, ensure_ascii=False, indent=2), encoding="utf-8")
            loaded[fname] = fallback

    (docs_dir / "manifest.webmanifest").write_text(
        json.dumps(PWA_MANIFEST, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    html = (
        DASHBOARD_HTML
        .replace("__INLINE_JOBS_JSON__", json.dumps(loaded["jobs.json"], ensure_ascii=False))
        .replace("__INLINE_LEDGER_JSON__", json.dumps(loaded["ledger.json"], ensure_ascii=False))
        .replace("__INLINE_COMPANIES_JSON__", json.dumps(loaded["companies.json"], ensure_ascii=False))
    )
    html_path = docs_dir / "index.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path
