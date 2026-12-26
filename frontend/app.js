/* AgentSwitch Workbench Frontend Controller (Zero external dependencies) */
(function () {
  "use strict";

  let appState = null;
  let playing = false;
  let playTimer = null;
  let busyRequest = false;
  let toastTimer = null;

  const $ = (id) => document.getElementById(id);

  const els = {
    switchBadge: $("switchBadge"),
    clockNow: $("clockNow"),
    pendingCount: $("pendingCount"),
    nextEventChip: $("nextEventChip"),
    policySegmented: $("policySegmented"),
    btnCompare: $("btnCompare"),
    btnStep: $("btnStep"),
    btnAdvance: $("btnAdvance"),
    btnPlay: $("btnPlay"),
    speedSelect: $("speedSelect"),
    btnRunAll: $("btnRunAll"),
    btnReset: $("btnReset"),
    presetButtons: $("presetButtons"),
    btnOpenScenarioModal: $("btnOpenScenarioModal"),
    btnOpenNodeModal: $("btnOpenNodeModal"),
    btnOpenTaskModal: $("btnOpenTaskModal"),
    btnOpenDiscoverModal: $("btnOpenDiscoverModal"),
    alertBanner: $("alertBanner"),
    alertText: $("alertText"),
    btnReloadStudent: $("btnReloadStudent"),

    kpiRate: $("kpiRate"),
    kpiRateSub: $("kpiRateSub"),
    kpiLatency: $("kpiLatency"),
    kpiLatencySub: $("kpiLatencySub"),
    kpiCost: $("kpiCost"),
    kpiCostSub: $("kpiCostSub"),
    kpiFairness: $("kpiFairness"),
    kpiFairnessSub: $("kpiFairnessSub"),
    kpiScoreP: $("kpiScoreP"),
    kpiScoreSub: $("kpiScoreSub"),
    opsDispatches: $("opsDispatches"),
    opsRetries: $("opsRetries"),
    opsRejected: $("opsRejected"),
    opsStale: $("opsStale"),
    opsSub: $("opsSub"),

    snapshotSyncPill: $("snapshotSyncPill"),
    topologySvg: $("topologySvg"),
    queueSummaryPill: $("queueSummaryPill"),
    discoverChip: $("discoverChip"),
    decisionTag: $("decisionTag"),
    decisionHeadline: $("decisionHeadline"),
    decisionTime: $("decisionTime"),
    decisionDetail: $("decisionDetail"),
    decisionCandidates: $("decisionCandidates"),
    activeCountBadge: $("activeCountBadge"),
    waitingCountBadge: $("waitingCountBadge"),
    activeList: $("activeList"),
    waitingList: $("waitingList"),
    nodeCountPill: $("nodeCountPill"),
    nodesTableBody: $("nodesTableBody"),
    eventLogList: $("eventLogList"),
    logSearchInput: $("logSearchInput"),
    logTypeFilter: $("logTypeFilter"),
    logFilters: $("logFilters"),
    snapshotConsistencyDetail: $("snapshotConsistencyDetail"),
    snapshotJsonPre: $("snapshotJsonPre"),
    taskHistoryBody: $("taskHistoryBody"),
    skillOptions: $("skillOptions"),
    taskTargetInput: $("taskTargetInput"),
    discoverResultBox: $("discoverResultBox"),
    compareSubtitle: $("compareSubtitle"),
    compareTableBody: $("compareTableBody"),
    toast: $("toast"),
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToast(msg, isError = false) {
    els.toast.textContent = msg;
    els.toast.classList.toggle("error", Boolean(isError));
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 2800);
  }

  async function apiRequest(url, options = {}) {
    busyRequest = true;
    try {
      const resp = await fetch(url, {
        headers: { "Content-Type": "application/json" },
        ...options,
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (data.state) {
          renderState(data.state);
        }
        throw new Error(data.error || `请求失败 (${resp.status})`);
      }
      return data;
    } finally {
      busyRequest = false;
    }
  }

  async function postAction(url, body = {}) {
    try {
      const state = await apiRequest(url, {
        method: "POST",
        body: JSON.stringify(body),
      });
      renderState(state);
      return state;
    } catch (err) {
      stopPlayback();
      showToast(err.message, true);
      return null;
    }
  }

  function formatPct(val) {
    return val === null || val === undefined ? "—" : `${(val * 100).toFixed(1)}%`;
  }

  function formatNum(val, digits = 3) {
    return val === null || val === undefined ? "—" : Number(val).toFixed(digits);
  }

  function formatNextEvent(ev) {
    if (!ev) return "队列已空";
    const t = `t=${ev.time}s`;
    if (ev.type === "request") return `下步 ${t} req ${ev.task.id}[${ev.task.skill}]`;
    if (ev.type === "done") return `下步 ${t} done ${ev.id}@${ev.agent}`;
    if (ev.type === "offline") return `下步 ${t} offline ${ev.id}`;
    if (ev.type === "register") return `下步 ${t} reg ${ev.agent.id}`;
    if (ev.type === "cancel") return `下步 ${t} cancel ${ev.id}`;
    if (ev.type === "tick") return `下步 ${t} tick ${ev.id || ""}`.trim();
    return `下步 ${t} ${ev.type}`;
  }

  function renderTopbar(state) {
    els.clockNow.textContent = `t = ${state.now}s`;
    els.pendingCount.textContent = String(state.pending_count);
    els.nextEventChip.textContent = formatNextEvent(state.next_event);
    els.nextEventChip.title = state.next_event ? JSON.stringify(state.next_event) : "无待处理事件";

    const ok = state.switch_ready && state.snapshot_consistent && state.protocol_errors.length === 0;
    els.switchBadge.textContent = ok ? "REAL Switch" : "Switch 异常";
    els.switchBadge.className = `status-pill ${ok ? "ok" : "err"}`;

    if (state.switch_error || state.protocol_errors.length > 0) {
      els.alertBanner.classList.remove("hidden");
      els.alertText.textContent = state.switch_error || state.protocol_errors[state.protocol_errors.length - 1];
    } else {
      els.alertBanner.classList.add("hidden");
    }

    // 策略高亮
    els.policySegmented.querySelectorAll("button").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === state.mode);
    });

    els.btnStep.disabled = state.pending_count === 0;
    els.btnRunAll.disabled = state.pending_count === 0;
  }

  function renderPresets(state) {
    const html = state.presets
      .map((p) => {
        const active = p.id === state.preset_id ? "active" : "";
        return `<button type="button" class="preset-pill ${active}" data-preset="${escapeHtml(p.id)}" title="${escapeHtml(p.description)}">${escapeHtml(p.short_title)}</button>`;
      })
      .join("");
    els.presetButtons.innerHTML = html;
  }

  function renderKpis(state) {
    const m = state.metrics;
    els.kpiRate.textContent = formatPct(m.rate);
    els.kpiRateSub.textContent = `完成 ${m.completed} / 请求 ${m.submitted} · 未终态 ${m.live}`;

    els.kpiLatency.textContent = formatNum(m.latency, 3);
    els.kpiLatencySub.textContent =
      m.avg_service_delay === null ? "平均服务时延 —" : `平均服务时延 ${m.avg_service_delay.toFixed(2)}s`;

    els.kpiCost.textContent = m.cost === null ? "—" : m.cost.toFixed(2);
    els.kpiCostSub.textContent = `累计费用 ${m.total_cost} · 参考值 4.0`;

    els.kpiFairness.textContent = formatNum(m.fairness, 3);
    els.kpiFairnessSub.textContent = `容量利用率 ${(m.utilization * 100).toFixed(1)}%`;

    els.kpiScoreP.textContent = formatNum(m.score_p, 3);
    els.kpiScoreSub.textContent =
      m.hidden_est === null ? "隐藏组折算 — / 3.75" : `隐藏组折算 ${m.hidden_est.toFixed(2)} / 3.75`;

    els.opsDispatches.textContent = String(m.dispatches);
    els.opsRetries.textContent = String(m.retries);
    els.opsRejected.textContent = String(m.rejected);
    els.opsStale.textContent = String(m.stale_receipts);
    els.opsSub.textContent = `超时 ${m.expired} · 取消 ${m.cancelled} · 吞吐 ${m.throughput.toFixed(2)}/s`;
  }

  function renderTopology(state) {
    const svg = els.topologySvg;
    const nodes = state.nodes || [];
    const snap = state.snapshot || { online: [], waiting: [], active: {} };
    const foundSet = new Set(state.last_discover ? state.last_discover.found : []);
    const edges = state.last_edges || [];

    const edgeByNode = new Map();
    let reqEdge = null;
    for (const e of edges) {
      if (e.from === "switch" && e.to !== "switch") {
        edgeByNode.set(e.to, e);
      } else if (e.to === "switch" && e.from !== "switch" && e.from !== "requester") {
        edgeByNode.set(e.from, e);
      } else if (e.from === "requester") {
        reqEdge = e;
      }
    }

    els.snapshotSyncPill.textContent = state.snapshot_consistent ? "snapshot 一致" : "snapshot 偏差";
    els.snapshotSyncPill.className = `micro-pill ${state.snapshot_consistent ? "ok" : "warn"}`;

    const W = 840;
    const count = nodes.length;
    const useTwoCols = count > 5;
    const rows = useTwoCols ? Math.ceil(count / 2) : Math.max(1, count);
    const cardH = useTwoCols ? 48 : count <= 3 ? 82 : 62;
    const gapY = useTwoCols ? 7 : 12;
    const totalNodesH = rows * cardH + Math.max(0, rows - 1) * gapY;
    const H = Math.max(332, totalNodesH + 30);
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

    const midY = H / 2;
    const reqBox = useTwoCols
      ? { x: 14, y: midY - 60, w: 132, h: 120 }
      : { x: 18, y: midY - 62, w: 148, h: 124 };
    const swBox = useTwoCols
      ? { x: 182, y: midY - 68, w: 152, h: 136 }
      : { x: 222, y: midY - 70, w: 168, h: 140 };

    const parts = [];
    const labelLayer = [];
    parts.push(`
      <defs>
        <marker id="arrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,1 L9,5 L0,9 z" fill="#2563EB"/>
        </marker>
        <marker id="arrGreen" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,1 L9,5 L0,9 z" fill="#059669"/>
        </marker>
        <marker id="arrAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,1 L9,5 L0,9 z" fill="#D97706"/>
        </marker>
        <marker id="arrRed" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,1 L9,5 L0,9 z" fill="#DC2626"/>
        </marker>
        <filter id="cardShadow" x="-10%" y="-10%" width="120%" height="125%">
          <feDropShadow dx="0" dy="1" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.06"/>
        </filter>
      </defs>
    `);

    // 请求入口 -> Switch 连线
    const reqX2 = reqBox.x + reqBox.w;
    const swX1 = swBox.x;
    const reqLineColor = reqEdge && reqEdge.kind === "reject" ? "#DC2626" : "#94A3B8";
    const reqLineClass = reqEdge ? "edge-animated" : "";
    parts.push(`
      <path d="M ${reqX2} ${midY} L ${swX1 - 3} ${midY}" stroke="${reqLineColor}" stroke-width="${reqEdge ? 2.5 : 1.6}" fill="none" class="${reqLineClass}" marker-end="${reqEdge && reqEdge.kind === "reject" ? "url(#arrRed)" : "url(#arrBlue)"}"/>
    `);
    if (reqEdge) {
      labelLayer.push(`
        <rect x="${(reqX2 + swX1) / 2 - 36}" y="${midY - 24}" width="72" height="17" rx="8" fill="#FEF2F2" stroke="#FECACA"/>
        <text x="${(reqX2 + swX1) / 2}" y="${midY - 12.5}" text-anchor="middle" font-size="10" font-weight="700" fill="#DC2626">${escapeHtml(reqEdge.label)}</text>
      `);
    }

    // 计算每个 Agent 节点位置
    const startY = (H - totalNodesH) / 2;
    const nodePositions = nodes.map((n, idx) => {
      if (useTwoCols) {
        const col = idx % 2;
        const row = Math.floor(idx / 2);
        const w = 176;
        const x = col === 0 ? 464 : 652;
        const y = startY + row * (cardH + gapY);
        return { node: n, col, x, y, w, h: cardH, cy: y + cardH / 2 };
      }
      const w = 304;
      const x = 516;
      const y = startY + idx * (cardH + gapY);
      return { node: n, col: 0, x, y, w, h: cardH, cy: y + cardH / 2 };
    });

    // 绘制 Switch -> Agent 边（所有普通边在底层，活动边居中通道不与卡片重叠）
    const swX2 = swBox.x + swBox.w;
    const activeEdgeEntries = [];
    for (const pos of nodePositions) {
      const n = pos.node;
      const activeEdge = edgeByNode.get(n.id);
      const isOnline = n.online;
      const targetX = pos.x - 4;
      const dx = Math.max(44, (pos.x - swX2) * 0.48);
      const pathForward = `M ${swX2} ${midY} C ${swX2 + dx} ${midY}, ${targetX - dx} ${pos.cy}, ${targetX} ${pos.cy}`;
      const pathReverse = `M ${targetX} ${pos.cy} C ${targetX - dx} ${pos.cy}, ${swX2 + dx} ${midY}, ${swX2 + 3} ${midY}`;

      if (!activeEdge) {
        const baseColor = !isOnline ? "#FCA5A5" : n.busy > 0 ? "#93C5FD" : "#CBD5E1";
        const baseOpacity = useTwoCols && pos.col === 1 ? "0.42" : "0.95";
        const dash = !isOnline ? 'stroke-dasharray="4 4"' : "";
        parts.push(`<path d="${pathForward}" stroke="${baseColor}" stroke-opacity="${baseOpacity}" stroke-width="${n.busy > 0 ? 1.9 : 1.25}" ${dash} fill="none"/>`);
      } else {
        activeEdgeEntries.push({ pos, activeEdge, pathForward, pathReverse });
      }
    }

    // 活动边绘制在普通边之上，并为标签防重叠计算通道坐标
    const usedLabelYs = [];
    for (const item of activeEdgeEntries) {
      const { pos, activeEdge, pathForward, pathReverse } = item;
      let color = "#2563EB";
      let marker = "url(#arrBlue)";
      let pathD = pathForward;
      let bg = "#EFF6FF";
      let bd = "#BFDBFE";
      if (activeEdge.kind === "result") {
        color = "#059669";
        marker = "url(#arrGreen)";
        pathD = pathReverse;
        bg = "#ECFDF5";
        bd = "#A7F3D0";
      } else if (activeEdge.kind === "stale" || activeEdge.kind === "cancelled") {
        color = "#D97706";
        marker = "url(#arrAmber)";
        pathD = pathReverse;
        bg = "#FFFBEB";
        bd = "#FDE68A";
      } else if (activeEdge.kind === "offline" || activeEdge.kind === "expire") {
        color = "#DC2626";
        marker = "url(#arrRed)";
        pathD = pathReverse;
        bg = "#FEF2F2";
        bd = "#FECACA";
      }
      parts.push(`<path d="${pathD}" stroke="${color}" stroke-width="2.5" fill="none" class="edge-animated" marker-end="${marker}"/>`);
      const channelCenterX = useTwoCols ? swX2 + 64 : (swX2 + pos.x) / 2;
      let ly = (midY + pos.cy) / 2 - 4;
      while (usedLabelYs.some((uy) => Math.abs(uy - ly) < 22)) {
        ly += 22;
      }
      usedLabelYs.push(ly);
      const lbl = activeEdge.label.length > 17 ? `${activeEdge.label.slice(0, 16)}…` : activeEdge.label;
      const pillW = Math.min(118, Math.max(74, lbl.length * 6.4 + 14));
      labelLayer.push(`
        <rect x="${channelCenterX - pillW / 2}" y="${ly - 10}" width="${pillW}" height="18" rx="9" fill="${bg}" stroke="${bd}" filter="url(#cardShadow)"/>
        <text x="${channelCenterX}" y="${ly + 2}" text-anchor="middle" font-size="9.8" font-weight="700" fill="${color}" font-family="JetBrains Mono, Consolas, monospace">${escapeHtml(lbl)}</text>
      `);
    }

    // 左侧：请求入口 / 控制面卡片
    parts.push(`
      <g filter="url(#cardShadow)">
        <rect x="${reqBox.x}" y="${reqBox.y}" width="${reqBox.w}" height="${reqBox.h}" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.2"/>
        <rect x="${reqBox.x}" y="${reqBox.y}" width="${reqBox.w}" height="26" rx="10" fill="#F1F5F9"/>
        <rect x="${reqBox.x}" y="${reqBox.y + 18}" width="${reqBox.w}" height="8" fill="#F1F5F9"/>
        <text x="${reqBox.x + 12}" y="${reqBox.y + 17}" font-size="11" font-weight="700" fill="#334155">请求源 / 控制面</text>
        <text x="${reqBox.x + 12}" y="${reqBox.y + 46}" font-size="11" fill="#64748B">已到达任务</text>
        <text x="${reqBox.x + reqBox.w - 12}" y="${reqBox.y + 46}" text-anchor="end" font-size="12" font-weight="700" fill="#0F172A" font-family="JetBrains Mono, monospace">${state.metrics.submitted}</text>
        <text x="${reqBox.x + 12}" y="${reqBox.y + 68}" font-size="11" fill="#64748B">已完成 / 拒绝</text>
        <text x="${reqBox.x + reqBox.w - 12}" y="${reqBox.y + 68}" text-anchor="end" font-size="11.5" font-weight="700" fill="#059669" font-family="JetBrains Mono, monospace">${state.metrics.completed} / ${state.metrics.rejected}</text>
        <text x="${reqBox.x + 12}" y="${reqBox.y + 90}" font-size="11" fill="#64748B">待执行队列</text>
        <text x="${reqBox.x + reqBox.w - 12}" y="${reqBox.y + 90}" text-anchor="end" font-size="11.5" font-weight="700" fill="#2563EB" font-family="JetBrains Mono, monospace">${state.pending_count}</text>
        <rect x="${reqBox.x + 10}" y="${reqBox.y + 100}" width="${reqBox.w - 20}" height="16" rx="4" fill="#EFF6FF"/>
        <text x="${reqBox.x + reqBox.w / 2}" y="${reqBox.y + 111.5}" text-anchor="middle" font-size="10" font-weight="600" fill="#2563EB" font-family="JetBrains Mono, monospace">t = ${state.now}s</text>
      </g>
    `);

    // 中央：AgentSwitch 核心
    const onlineCnt = (snap.online || []).length;
    const activeCnt = Object.keys(snap.active || {}).length;
    const waitingCnt = (snap.waiting || []).length;
    parts.push(`
      <g filter="url(#cardShadow)">
        <rect x="${swBox.x}" y="${swBox.y}" width="${swBox.w}" height="${swBox.h}" rx="12" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.8"/>
        <rect x="${swBox.x}" y="${swBox.y}" width="${swBox.w}" height="32" rx="11" fill="#2563EB"/>
        <rect x="${swBox.x}" y="${swBox.y + 22}" width="${swBox.w}" height="10" fill="#2563EB"/>
        <text x="${swBox.x + swBox.w / 2}" y="${swBox.y + 20}" text-anchor="middle" font-size="12.5" font-weight="700" fill="#FFFFFF">AgentSwitch 核心</text>
        <rect x="${swBox.x + 14}" y="${swBox.y + 42}" width="${swBox.w - 28}" height="21" rx="6" fill="#EFF6FF" stroke="#BFDBFE"/>
        <text x="${swBox.x + swBox.w / 2}" y="${swBox.y + 56}" text-anchor="middle" font-size="11" font-weight="700" fill="#1D4ED8" font-family="JetBrains Mono, monospace">mode: ${escapeHtml(state.mode)}</text>
        <text x="${swBox.x + 14}" y="${swBox.y + 84}" font-size="11" fill="#64748B">online 节点</text>
        <text x="${swBox.x + swBox.w - 14}" y="${swBox.y + 84}" text-anchor="end" font-size="11.5" font-weight="700" fill="#059669" font-family="JetBrains Mono, monospace">${onlineCnt}</text>
        <text x="${swBox.x + 14}" y="${swBox.y + 104}" font-size="11" fill="#64748B">active 会话</text>
        <text x="${swBox.x + swBox.w - 14}" y="${swBox.y + 104}" text-anchor="end" font-size="11.5" font-weight="700" fill="#2563EB" font-family="JetBrains Mono, monospace">${activeCnt}</text>
        <text x="${swBox.x + 14}" y="${swBox.y + 124}" font-size="11" fill="#64748B">waiting 排队</text>
        <text x="${swBox.x + swBox.w - 14}" y="${swBox.y + 124}" text-anchor="end" font-size="11.5" font-weight="700" fill="${waitingCnt > 0 ? "#D97706" : "#64748B"}" font-family="JetBrains Mono, monospace">${waitingCnt}</text>
      </g>
    `);

    // 右侧：Agent 节点卡片
    if (nodePositions.length === 0) {
      parts.push(`
        <rect x="515" y="${midY - 36}" width="260" height="72" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-dasharray="5 4"/>
        <text x="645" y="${midY + 4}" text-anchor="middle" font-size="12" fill="#64748B">暂无已注册节点，请点击上方“+ 注册节点”</text>
      `);
    } else {
      for (const pos of nodePositions) {
        const n = pos.node;
        const isFound = foundSet.has(n.id);
        const isOnline = n.online;
        const fillRatio = n.capacity > 0 ? Math.min(1, n.busy / n.capacity) : 0;
        const barColor = !isOnline ? "#CBD5E1" : n.busy > n.capacity ? "#DC2626" : n.busy >= n.capacity ? "#D97706" : "#2563EB";
        const borderStroke = isFound ? "#4F46E5" : !isOnline ? "#FCA5A5" : n.busy > 0 ? "#93C5FD" : "#CBD5E1";
        const strokeWidth = isFound ? 2.2 : 1.2;
        const dashAttr = !isOnline ? 'stroke-dasharray="4 3"' : "";
        const accentColor = !isOnline ? "#DC2626" : n.busy >= n.capacity ? "#D97706" : "#059669";

        const skillsTxt = n.skills.join(", ");
        const tasksTxt = n.active_tasks.length
          ? n.active_tasks.map((t) => `${t.id}(t=${t.finish_time})`).join(" ")
          : isOnline
            ? "空闲待命"
            : "已下线";

        if (useTwoCols) {
          const barW = pos.w - 22;
          parts.push(`
            <g class="svg-node-card" data-node-id="${escapeHtml(n.id)}" filter="url(#cardShadow)">
              <rect class="svg-node-bg" x="${pos.x}" y="${pos.y}" width="${pos.w}" height="${pos.h}" rx="8" fill="${isOnline ? "#FFFFFF" : "#F8FAFC"}" stroke="${borderStroke}" stroke-width="${strokeWidth}" ${dashAttr}/>
              <rect x="${pos.x}" y="${pos.y}" width="4" height="${pos.h}" rx="2" fill="${accentColor}"/>
              <text x="${pos.x + 11}" y="${pos.y + 16}" font-size="11.5" font-weight="700" fill="${isOnline ? "#0F172A" : "#94A3B8"}" font-family="JetBrains Mono, monospace">${escapeHtml(n.id)}</text>
              <text x="${pos.x + pos.w - 8}" y="${pos.y + 16}" text-anchor="end" font-size="10" font-weight="600" fill="#64748B" font-family="JetBrains Mono, monospace">d=${n.delay} c=${n.cost} · ${n.busy}/${n.capacity}</text>
              <text x="${pos.x + 11}" y="${pos.y + 30}" font-size="10" fill="#475569">${escapeHtml(skillsTxt.slice(0, 14))} · ${escapeHtml(tasksTxt.slice(0, 16))}</text>
              <rect x="${pos.x + 11}" y="${pos.y + 37}" width="${barW}" height="6" rx="3" fill="#E2E8F0"/>
              <rect x="${pos.x + 11}" y="${pos.y + 37}" width="${Math.round(barW * fillRatio)}" height="6" rx="3" fill="${barColor}"/>
            </g>
          `);
        } else {
          const barW = pos.w - 26;
          const compact = pos.h < 70;
          const y1 = compact ? pos.y + 18 : pos.y + 21;
          const y2 = compact ? pos.y + 36 : pos.y + 42;
          const y3 = compact ? pos.y + 48 : pos.y + 56;
          parts.push(`
            <g class="svg-node-card" data-node-id="${escapeHtml(n.id)}" filter="url(#cardShadow)">
              <rect class="svg-node-bg" x="${pos.x}" y="${pos.y}" width="${pos.w}" height="${pos.h}" rx="9" fill="${isOnline ? "#FFFFFF" : "#F8FAFC"}" stroke="${borderStroke}" stroke-width="${strokeWidth}" ${dashAttr}/>
              <rect x="${pos.x}" y="${pos.y}" width="5" height="${pos.h}" rx="2.5" fill="${accentColor}"/>
              <text x="${pos.x + 14}" y="${y1}" font-size="13" font-weight="700" fill="${isOnline ? "#0F172A" : "#94A3B8"}" font-family="JetBrains Mono, monospace">${escapeHtml(n.id)}</text>
              <text x="${pos.x + 56}" y="${y1}" font-size="11" fill="#475569">[${escapeHtml(skillsTxt)}]</text>
              <text x="${pos.x + pos.w - 12}" y="${y1}" text-anchor="end" font-size="10.5" font-weight="700" fill="${isOnline ? "#059669" : "#DC2626"}">${isOnline ? "ONLINE" : "OFFLINE"}</text>
              <text x="${pos.x + 14}" y="${y2}" font-size="11" fill="#64748B" font-family="JetBrains Mono, monospace">delay=${n.delay}s · cost=${n.cost} · cap=${n.busy}/${n.capacity}</text>
              <text x="${pos.x + pos.w - 12}" y="${y2}" text-anchor="end" font-size="10.5" font-weight="600" fill="${n.active_tasks.length ? "#2563EB" : "#94A3B8"}" font-family="JetBrains Mono, monospace">${escapeHtml(tasksTxt.slice(0, 22))}</text>
              <rect x="${pos.x + 14}" y="${y3}" width="${barW}" height="7" rx="3.5" fill="#E2E8F0"/>
              <rect x="${pos.x + 14}" y="${y3}" width="${Math.round(barW * fillRatio)}" height="7" rx="3.5" fill="${barColor}"/>
              ${!compact ? `<text x="${pos.x + pos.w - 12}" y="${pos.y + pos.h - 6}" text-anchor="end" font-size="9.5" fill="#94A3B8">点击编辑节点 · 累计利用率 ${(n.utilization * 100).toFixed(0)}%</text>` : ""}
            </g>
          `);
        }
      }
    }

    // 顶层绘制活动边标签，确保永不被节点卡片遮挡
    parts.push(...labelLayer);
    svg.innerHTML = parts.join("");
  }

  function renderRoutingAndQueues(state) {
    const active = state.active_sessions || [];
    const waiting = state.waiting_queue || [];
    els.queueSummaryPill.textContent = `active ${active.length} · waiting ${waiting.length}`;
    els.activeCountBadge.textContent = String(active.length);
    els.waitingCountBadge.textContent = String(waiting.length);

    if (state.last_discover) {
      els.discoverChip.classList.remove("hidden");
      els.discoverChip.textContent = `discover(${state.last_discover.skill}) → [${state.last_discover.found.join(", ")}]`;
    } else {
      els.discoverChip.classList.add("hidden");
    }

    const dec = state.last_decision;
    if (dec) {
      els.decisionTag.textContent = dec.event_type || "INFO";
      els.decisionTag.className = `event-badge badge-${dec.event_type || "preset"}`;
      els.decisionHeadline.textContent = dec.headline || "";
      els.decisionTime.textContent = `t=${dec.time}s`;
      els.decisionDetail.textContent = dec.detail || "";

      if (dec.candidates && dec.candidates.length > 0) {
        const chosenNode = (dec.actions || []).find((a) => a[0] === "start")?.[2] || null;
        const rows = dec.candidates
          .slice(0, 6)
          .map((c) => {
            const mark = c.id === chosenNode ? "<strong>✓ 选中</strong>" : c.free ? (c.feasible ? "备选" : "预计超时") : "满载";
            return `<tr>
              <td class="mono">${escapeHtml(c.id)}</td>
              <td class="mono">${c.busy}/${c.capacity}</td>
              <td class="mono">${c.delay}s</td>
              <td class="mono">${c.cost}</td>
              <td class="mono">t=${c.est_finish}</td>
              <td>${mark}</td>
            </tr>`;
          })
          .join("");
        els.decisionCandidates.innerHTML = `
          <table class="cand-mini-table">
            <thead><tr><th>候选节点</th><th>占用</th><th>时延</th><th>成本</th><th>预计完成</th><th>判定</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        `;
        els.decisionCandidates.classList.remove("hidden");
      } else {
        els.decisionCandidates.classList.add("hidden");
      }
    }

    // Active sessions
    if (active.length === 0) {
      els.activeList.innerHTML = `<div class="empty-state">当前无在途执行会话</div>`;
    } else {
      els.activeList.innerHTML = active
        .map((s) => {
          const riskCls = s.will_meet_deadline ? "active-ok" : "active-risk";
          return `
            <div class="session-item ${riskCls}">
              <div class="session-top">
                <span class="session-id mono">${escapeHtml(s.id)} → ${escapeHtml(s.node)}</span>
                <button type="button" class="btn btn-xs btn-danger-soft" data-cancel-task="${escapeHtml(s.id)}">取消</button>
              </div>
              <div class="session-meta">
                <span class="skill-chip">${escapeHtml(s.skill)}</span>
                <span class="mono">完成 t=${s.finish_time} / 截止 t=${s.deadline}</span>
                <span class="mono">剩余 ${s.remaining}s</span>
              </div>
            </div>
          `;
        })
        .join("");
    }

    // Waiting queue
    if (waiting.length === 0) {
      els.waitingList.innerHTML = `<div class="empty-state">等待队列为空</div>`;
    } else {
      els.waitingList.innerHTML = waiting
        .map((w, idx) => {
          const cls = w.ready ? "waiting-ready" : "waiting-blocked";
          const depsHtml = w.deps.length
            ? w.deps
                .map((d) => `<span class="dep-chip ${d.done ? "done" : "pending"}">${d.done ? "✓" : "⏳"} ${escapeHtml(d.id)}</span>`)
                .join("")
            : "";
          const targetHtml = w.target ? `<span class="skill-chip">target:${escapeHtml(w.target)}</span>` : "";
          return `
            <div class="session-item ${cls}">
              <div class="session-top">
                <span class="session-id mono">#${idx + 1} ${escapeHtml(w.id)}</span>
                <button type="button" class="btn btn-xs btn-danger-soft" data-cancel-task="${escapeHtml(w.id)}">取消</button>
              </div>
              <div class="session-meta">
                <span class="skill-chip">${escapeHtml(w.skill)}</span>
                ${targetHtml}
                <span class="mono">截止 t=${w.deadline} (余 ${w.remaining}s)</span>
              </div>
              ${depsHtml ? `<div class="session-meta">${depsHtml}</div>` : ""}
            </div>
          `;
        })
        .join("");
    }
  }

  function renderNodesTable(state) {
    const nodes = state.nodes || [];
    const onlineCnt = nodes.filter((n) => n.online).length;
    els.nodeCountPill.textContent = `在线 ${onlineCnt} / 总计 ${nodes.length}`;

    if (nodes.length === 0) {
      els.nodesTableBody.innerHTML = `<tr><td colspan="7" class="empty-state">暂无节点</td></tr>`;
      return;
    }

    els.nodesTableBody.innerHTML = nodes
      .map((n) => {
        const pct = n.capacity > 0 ? Math.min(100, Math.round((n.busy / n.capacity) * 100)) : 0;
        const barCls = n.busy > n.capacity ? "over" : n.busy >= n.capacity ? "full" : "";
        const skillsHtml = n.skills.map((s) => `<span class="skill-chip">${escapeHtml(s)}</span>`).join(" ");
        const toggleBtn = n.online
          ? `<button type="button" class="btn btn-xs btn-danger-soft" data-offline-node="${escapeHtml(n.id)}">下线</button>`
          : `<button type="button" class="btn btn-xs btn-success-soft" data-online-node="${escapeHtml(n.id)}">上线</button>`;

        return `
          <tr class="${n.online ? "" : "row-offline"}">
            <td class="mono"><strong>${escapeHtml(n.id)}</strong></td>
            <td><span class="node-state-badge ${n.online ? "online" : "offline"}">${n.online ? "在线" : "离线"}</span></td>
            <td>${skillsHtml}</td>
            <td>
              <div class="cap-control">
                <div class="slot-bar-track"><div class="slot-bar-fill ${barCls}" style="width:${pct}%"></div></div>
                <span class="mono">${n.busy}/${n.capacity}</span>
                <button type="button" class="stepper-btn" data-cap-delta="-1" data-node-id="${escapeHtml(n.id)}" ${!n.online || n.capacity <= 1 ? "disabled" : ""} title="现场减少容量（保留在途占用）">-</button>
                <button type="button" class="stepper-btn" data-cap-delta="1" data-node-id="${escapeHtml(n.id)}" ${!n.online ? "disabled" : ""} title="现场增加容量（立即触发等待队列派发）">+</button>
              </div>
            </td>
            <td class="mono">${n.delay}s / ${n.cost}</td>
            <td class="mono">${(n.utilization * 100).toFixed(1)}%</td>
            <td class="col-actions">
              <button type="button" class="btn btn-xs btn-ghost" data-edit-node="${escapeHtml(n.id)}">编辑</button>
              ${toggleBtn}
            </td>
          </tr>
        `;
      })
      .join("");

    // 更新 datalist 和 target 下拉框
    els.skillOptions.innerHTML = (state.skills || [])
      .map((s) => `<option value="${escapeHtml(s)}"></option>`)
      .join("");

    const prevTarget = els.taskTargetInput.value;
    els.taskTargetInput.innerHTML =
      `<option value="">自动路由（null）</option>` +
      nodes
        .filter((n) => n.online)
        .map((n) => `<option value="${escapeHtml(n.id)}">${escapeHtml(n.id)} (${escapeHtml(n.skills.join(","))})</option>`)
        .join("");
    els.taskTargetInput.value = prevTarget;
  }

  function renderLogsAndSnapshot(state) {
    const query = (els.logSearchInput.value || "").trim().toLowerCase();
    const typeFilter = els.logTypeFilter.value;
    const logs = (state.event_log || []).filter((item) => {
      if (typeFilter !== "all" && item.category !== typeFilter) return false;
      if (query) {
        const hay = `${item.summary} ${JSON.stringify(item.event)} ${JSON.stringify(item.actions)}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    if (logs.length === 0) {
      els.eventLogList.innerHTML = `<div class="empty-state">暂无匹配的协议事件日志</div>`;
    } else {
      els.eventLogList.innerHTML = logs
        .map((item) => {
          const chips = (item.actions || []).length
            ? item.actions
                .map((a) => `<span class="action-chip op-${escapeHtml(a[0])}">${escapeHtml(JSON.stringify(a))}</span>`)
                .join("")
            : `<span class="action-chip">[]</span>`;
          return `
            <div class="log-item cat-${escapeHtml(item.category)}">
              <div class="log-row-main">
                <span class="log-seq mono">#${item.seq}</span>
                <span class="log-time mono">t=${item.time}s</span>
                <span class="event-badge badge-${escapeHtml(item.category)}">${escapeHtml(item.category)}</span>
                <span class="log-summary">${escapeHtml(item.summary)}</span>
              </div>
              <div class="action-chips">${chips}</div>
              <details class="log-details">
                <summary>查看原始协议 JSON（输入 event / 输出 actions）</summary>
                <pre class="mono">INPUT:  ${escapeHtml(JSON.stringify(item.event))}\nOUTPUT: ${escapeHtml(JSON.stringify(item.actions))}</pre>
              </details>
            </div>
          `;
        })
        .join("");
    }

    // Snapshot JSON
    els.snapshotConsistencyDetail.textContent = state.snapshot_consistent
      ? "实时调用 student.Switch.snapshot() — 与仿真器影子状态 100% 一致"
      : `一致性告警: ${(state.snapshot_notes || []).join(" ; ")}`;
    els.snapshotJsonPre.textContent = JSON.stringify(state.snapshot, null, 2);

    // Task history
    const tasks = [...(state.task_history || [])].reverse();
    if (tasks.length === 0) {
      els.taskHistoryBody.innerHTML = `<tr><td colspan="7" class="empty-state">尚无已提交任务</td></tr>`;
    } else {
      els.taskHistoryBody.innerHTML = tasks
        .map(
          (t) => `
          <tr>
            <td class="mono"><strong>${escapeHtml(t.id)}</strong></td>
            <td><span class="skill-chip">${escapeHtml(t.skill)}</span></td>
            <td><span class="task-status ${escapeHtml(t.status)}">${escapeHtml(t.status)}</span></td>
            <td class="mono">${escapeHtml(t.current_node || "—")}</td>
            <td class="mono">t=${t.submitted_at} / ${t.deadline}</td>
            <td class="mono">${t.attempts}次 / ${t.cost_incurred}</td>
            <td>${escapeHtml(t.last_reason || "")}</td>
          </tr>
        `
        )
        .join("");
    }
  }

  function renderState(state) {
    appState = state;
    renderTopbar(state);
    renderPresets(state);
    renderKpis(state);
    renderTopology(state);
    renderRoutingAndQueues(state);
    renderNodesTable(state);
    renderLogsAndSnapshot(state);
  }

  /* 自动播放控制 */
  function stopPlayback() {
    playing = false;
    clearTimeout(playTimer);
    playTimer = null;
    els.btnPlay.textContent = "播放";
    els.btnPlay.classList.remove("playing");
  }

  async function scheduleNextTick() {
    if (!playing) return;
    if (!appState || appState.pending_count === 0) {
      stopPlayback();
      showToast("当前场景事件已全部回放完毕");
      return;
    }
    const state = await postAction("/api/step", { count: 1 });
    if (!state || !playing) return;
    if (state.pending_count === 0) {
      stopPlayback();
      showToast("当前场景事件已全部回放完毕");
      return;
    }
    const intervalMs = Number(els.speedSelect.value) || 600;
    playTimer = setTimeout(scheduleNextTick, intervalMs);
  }

  function togglePlayback() {
    if (playing) {
      stopPlayback();
      return;
    }
    if (!appState || appState.pending_count === 0) {
      showToast("当前无待执行事件，请重置或提交新任务");
      return;
    }
    playing = true;
    els.btnPlay.textContent = "暂停";
    els.btnPlay.classList.add("playing");
    scheduleNextTick();
  }

  /* 弹窗辅助 */
  function openModal(id) {
    $(id).classList.remove("hidden");
  }

  function closeModal(id) {
    $(id).classList.add("hidden");
  }

  function openEditNodeModal(nodeId) {
    const node = appState?.nodes?.find((n) => n.id === nodeId);
    if (!node) return;
    $("modalNodeTitle").textContent = `现场编辑节点 ${node.id}（热更新 register）`;
    $("nodeIdInput").value = node.id;
    $("nodeSkillsInput").value = node.skills.join(", ");
    $("nodeCapInput").value = node.capacity;
    $("nodeDelayInput").value = node.delay;
    $("nodeCostInput").value = node.cost;
    openModal("modalNode");
  }

  async function openCompareModal() {
    stopPlayback();
    openModal("modalCompare");
    els.compareSubtitle.textContent = "正在使用独立 Switch 实例运行 5 种路由策略…";
    els.compareTableBody.innerHTML = `<tr><td colspan="9" class="empty-state">计算中…</td></tr>`;
    try {
      const data = await apiRequest("/api/compare", { method: "POST", body: "{}" });
      els.compareSubtitle.textContent = `对比场景：${data.preset_title}（统一从全新 Switch 实例运行至全部事件结束）`;
      const okRows = data.results.filter((r) => r.ok && r.metrics.score_p !== null);
      const bestP = okRows.length ? Math.max(...okRows.map((r) => r.metrics.score_p)) : null;
      const bestR = okRows.length ? Math.max(...okRows.map((r) => r.metrics.rate)) : null;

      els.compareTableBody.innerHTML = data.results
        .map((r) => {
          if (!r.ok) {
            return `<tr><td class="mono"><strong>${escapeHtml(r.mode)}</strong></td><td colspan="8" style="color:#dc2626">${escapeHtml(r.error)}</td></tr>`;
          }
          const m = r.metrics;
          const isCustom = r.mode === "custom" ? "custom-row" : "";
          const pBest = bestP !== null && m.score_p !== null && Math.abs(m.score_p - bestP) < 1e-6 ? "best-cell" : "";
          const rBest = bestR !== null && m.rate !== null && Math.abs(m.rate - bestR) < 1e-6 ? "best-cell" : "";
          return `
            <tr class="${isCustom}">
              <td class="mono"><strong>${escapeHtml(r.mode)}</strong></td>
              <td class="mono ${rBest}">${formatPct(m.rate)}</td>
              <td class="mono">${formatNum(m.latency, 3)}</td>
              <td class="mono">${m.avg_service_delay === null ? "—" : `${m.avg_service_delay.toFixed(2)}s`}</td>
              <td class="mono">${m.cost === null ? "—" : m.cost.toFixed(2)}</td>
              <td class="mono">${formatNum(m.fairness, 3)}</td>
              <td class="mono ${pBest}">${formatNum(m.score_p, 3)}</td>
              <td class="mono">${formatPct(m.blocked)}</td>
              <td class="mono">${r.retries}</td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      els.compareTableBody.innerHTML = `<tr><td colspan="9" style="color:#dc2626">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  /* 事件绑定 */
  function bindEvents() {
    els.btnStep.addEventListener("click", () => {
      stopPlayback();
      postAction("/api/step", { count: 1 });
    });
    els.btnAdvance.addEventListener("click", () => {
      stopPlayback();
      postAction("/api/advance", { delta: 1 });
    });
    els.btnPlay.addEventListener("click", togglePlayback);
    els.btnRunAll.addEventListener("click", () => {
      stopPlayback();
      postAction("/api/run_all", { max_steps: 2000 });
    });
    els.btnReset.addEventListener("click", () => {
      stopPlayback();
      postAction("/api/reset", {});
    });
    els.btnReloadStudent.addEventListener("click", () => {
      stopPlayback();
      postAction("/api/reload", {}).then((s) => {
        if (s && s.switch_ready) showToast("已重新加载 student.py");
      });
    });

    // 策略切换
    els.policySegmented.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-mode]");
      if (!btn || !appState) return;
      const newMode = btn.dataset.mode;
      if (newMode === appState.mode) return;
      postAction("/api/mode", { mode: newMode, rerun: false }).then((s) => {
        if (s) showToast(`路由策略已切换为 ${newMode}`);
      });
    });

    els.btnCompare.addEventListener("click", openCompareModal);

    // 预设切换
    els.presetButtons.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-preset]");
      if (!btn) return;
      stopPlayback();
      postAction("/api/preset", { preset_id: btn.dataset.preset, mode: appState?.mode });
    });

    // 打开弹窗按钮
    els.btnOpenNodeModal.addEventListener("click", () => {
      $("modalNodeTitle").textContent = "注册新智能体节点 register";
      $("nodeIdInput").value = "";
      $("nodeSkillsInput").value = appState?.skills?.[0] || "math";
      $("nodeCapInput").value = 2;
      $("nodeDelayInput").value = 3;
      $("nodeCostInput").value = 3;
      openModal("modalNode");
    });

    els.btnOpenTaskModal.addEventListener("click", () => {
      $("taskIdInput").value = "";
      $("taskSkillInput").value = appState?.skills?.[0] || "math";
      $("taskAllowanceInput").value = 12;
      $("taskDepsInput").value = "";
      openModal("modalTask");
    });

    els.btnOpenDiscoverModal.addEventListener("click", () => {
      $("discoverSkillInput").value = appState?.skills?.[0] || "math";
      $("discoverTargetInput").value = "";
      els.discoverResultBox.classList.add("hidden");
      openModal("modalDiscover");
    });

    els.btnOpenScenarioModal.addEventListener("click", () => openModal("modalScenario"));

    // 关闭弹窗
    document.querySelectorAll("[data-close]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.close));
    });
    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) backdrop.classList.add("hidden");
      });
    });

    // 表单提交：注册/编辑节点
    $("formNode").addEventListener("submit", async (e) => {
      e.preventDefault();
      stopPlayback();
      const payload = {
        id: $("nodeIdInput").value.trim(),
        skills: $("nodeSkillsInput").value,
        capacity: Number($("nodeCapInput").value),
        delay: Number($("nodeDelayInput").value),
        cost: Number($("nodeCostInput").value),
      };
      const st = await postAction("/api/node/register", payload);
      if (st) {
        closeModal("modalNode");
        showToast(`已提交节点 ${payload.id} 注册/更新事件`);
      }
    });

    // 表单提交：自定义任务
    $("formTask").addEventListener("submit", async (e) => {
      e.preventDefault();
      stopPlayback();
      const payload = {
        id: $("taskIdInput").value.trim() || null,
        skill: $("taskSkillInput").value.trim(),
        allowance: Number($("taskAllowanceInput").value),
        target: $("taskTargetInput").value || null,
        deps: $("taskDepsInput").value,
      };
      const st = await postAction("/api/task/submit", payload);
      if (st) {
        closeModal("modalTask");
        showToast("已提交任务请求");
      }
    });

    // 表单提交：discover
    $("formDiscover").addEventListener("submit", async (e) => {
      e.preventDefault();
      const skill = $("discoverSkillInput").value.trim();
      const target = $("discoverTargetInput").value.trim() || null;
      const st = await postAction("/api/discover", { skill, target });
      if (st && st.last_discover) {
        const list = st.last_discover.found;
        els.discoverResultBox.classList.remove("hidden");
        els.discoverResultBox.innerHTML = `<strong>Switch 返回：</strong><code>["found", ${escapeHtml(JSON.stringify(list))}]</code>（已在拓扑图中以靛蓝外框高亮）`;
      }
    });

    // 表单提交：H1-H8 场景
    $("formScenario").addEventListener("submit", async (e) => {
      e.preventDefault();
      stopPlayback();
      const payload = {
        group: Number($("simGroupInput").value),
        seed: Number($("simSeedInput").value),
        size: Number($("simSizeInput").value),
        mode: appState?.mode,
      };
      const st = await postAction("/api/preset", payload);
      if (st) {
        closeModal("modalScenario");
        showToast(`已载入 H${payload.group} (seed=${payload.seed}, size=${payload.size})`);
      }
    });

    // 节点表格内联操作（下线、上线、+/- 调容、编辑）
    els.nodesTableBody.addEventListener("click", (e) => {
      const offBtn = e.target.closest("[data-offline-node]");
      if (offBtn) {
        stopPlayback();
        const id = offBtn.dataset.offlineNode;
        postAction("/api/node/offline", { id }).then((s) => {
          if (s) showToast(`节点 ${id} 已下线`);
        });
        return;
      }
      const onBtn = e.target.closest("[data-online-node]");
      if (onBtn) {
        stopPlayback();
        const id = onBtn.dataset.onlineNode;
        postAction("/api/node/online", { id }).then((s) => {
          if (s) showToast(`节点 ${id} 已恢复上线`);
        });
        return;
      }
      const editBtn = e.target.closest("[data-edit-node]");
      if (editBtn) {
        openEditNodeModal(editBtn.dataset.editNode);
        return;
      }
      const capBtn = e.target.closest("[data-cap-delta]");
      if (capBtn) {
        stopPlayback();
        const id = capBtn.dataset.nodeId;
        const delta = Number(capBtn.dataset.capDelta);
        const node = appState?.nodes?.find((n) => n.id === id);
        if (!node) return;
        const nextCap = Math.max(1, node.capacity + delta);
        postAction("/api/node/register", {
          id: node.id,
          skills: node.skills,
          capacity: nextCap,
          delay: node.delay,
          cost: node.cost,
        }).then((s) => {
          if (s) showToast(`节点 ${id} 容量已现场调整为 ${nextCap}（原占用保留）`);
        });
      }
    });

    // 点击拓扑图上的节点卡片可直接编辑
    els.topologySvg.addEventListener("click", (e) => {
      const card = e.target.closest(".svg-node-card[data-node-id]");
      if (card) {
        openEditNodeModal(card.dataset.nodeId);
      }
    });

    // 取消活跃/排队任务
    const handleCancelClick = (e) => {
      const btn = e.target.closest("[data-cancel-task]");
      if (!btn) return;
      stopPlayback();
      const tid = btn.dataset.cancelTask;
      postAction("/api/task/cancel", { id: tid }).then((s) => {
        if (s) showToast(`已撤销任务 ${tid}`);
      });
    };
    els.activeList.addEventListener("click", handleCancelClick);
    els.waitingList.addEventListener("click", handleCancelClick);

    // 日志区域 Tab 切换
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        $("tabLog").classList.toggle("active", target === "log");
        $("tabSnapshot").classList.toggle("active", target === "snapshot");
        $("tabTasks").classList.toggle("active", target === "tasks");
        els.logFilters.classList.toggle("hidden", target !== "log");
      });
    });

    // 日志筛选
    els.logSearchInput.addEventListener("input", () => appState && renderLogsAndSnapshot(appState));
    els.logTypeFilter.addEventListener("change", () => appState && renderLogsAndSnapshot(appState));

    // 快捷键：Space 单步（非输入框焦点时）
    document.addEventListener("keydown", (e) => {
      if (e.target && ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
      if (e.code === "Space" && !busyRequest) {
        e.preventDefault();
        stopPlayback();
        postAction("/api/step", { count: 1 });
      }
    });
  }

  async function init() {
    bindEvents();
    try {
      const state = await apiRequest("/api/state");
      renderState(state);
    } catch (err) {
      showToast(`无法连接操作台后端: ${err.message}`, true);
    }
  }

  init();
})();
