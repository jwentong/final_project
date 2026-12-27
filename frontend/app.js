/* AgentSwitch 操作台前端：只调用本地 /api，不保存第二份业务状态。 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  let current = null;
  let autoTimer = null;
  let inflight = false;
  let toastTimer = null;

  const STATUS = { idle: "空闲", busy: "部分占用", full: "满载", offline: "离线" };
  const RESULT_CLASS = { "已完成": "", "已拒绝": "reject", "已超时": "expire", "已取消": "cancelled" };
  const MODE_LABEL = { custom: "custom（本文）", least_load: "least_load（最小负载）", round_robin: "round_robin（轮询）", random: "random（随机）", static: "static（静态）" };

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  }
  function num(value, digits = 1) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toFixed(digits).replace(/\.0+$/, "");
  }
  function clock(value) {
    const v = Number(value);
    return Number.isInteger(v) ? String(v) : v.toFixed(1).replace(/\.0$/, "");
  }
  function toast(message, isError = false) {
    const el = $("toast");
    el.textContent = message;
    el.className = "toast show" + (isError ? " error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = "toast"; }, 3200);
  }
  function conn(ok, message) {
    const el = $("connState");
    el.textContent = message;
    el.className = ok ? "" : "error";
  }

  async function api(path, body) {
    const options = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const response = await fetch(path, options);
    let data;
    try { data = await response.json(); } catch (err) { throw new Error("操作台返回了无法解析的数据"); }
    if (!response.ok || data.ok === false) throw new Error(data.error || "请求失败");
    return data;
  }

  function renderNodes(state) {
    const grid = $("nodeGrid");
    if (!state.nodes.length) {
      grid.innerHTML = '<div class="empty-hint">尚无节点。点击右上角“载入示例拓扑”，或在下方表单注册节点。</div>';
    } else {
      grid.innerHTML = state.nodes.map((n) => {
        const pct = Math.min(100, Math.round((n.load || 0) * 100));
        const action = n.online ? "offline" : "online";
        const label = n.online ? "下线" : "上线";
        const skillChips = n.skills.map((s) => `<span class="chip">${esc(s)}</span>`).join("");
        const running = n.running.length ? `<b>${esc(n.running.join("、"))}</b>` : "无";
        return `<article class="node-card status-${n.status}" data-node="${esc(n.id)}">
          <div class="node-top"><span class="node-id"><i></i>${esc(n.id)}</span><span class="node-status">${STATUS[n.status]}</span></div>
          <div class="node-skills">${skillChips || '<span class="chip">未声明能力</span>'}</div>
          <div class="node-meta"><span>容量 <b>${n.capacity}</b></span><span>时延 <b>${num(n.delay)} s</b></span><span>费用 <b>${num(n.cost)}</b></span><span>占用 <b>${n.busy}/${n.capacity}</b></span></div>
          <div class="load-row"><div class="load-track"><div class="load-fill" style="width:${pct}%"></div></div><span class="load-text">${pct}%</span></div>
          <div class="node-running">执行：${running}</div>
          <button class="btn tiny node-action ${n.online ? "node-off" : "node-on"}" data-node-action="${action}" data-id="${esc(n.id)}">${n.online ? "⏻ 下线" : "⏻ 上线"}</button>
        </article>`;
      }).join("");
    }
    const skills = new Set();
    state.nodes.forEach((n) => n.skills.forEach((s) => skills.add(s)));
    $("skillsList").innerHTML = [...skills].sort().map((s) => `<option value="${esc(s)}"></option>`).join("");
    const target = $("targetSelect");
    const previous = target.value;
    target.innerHTML = '<option value="">自动选路</option>' + state.nodes.filter((n) => n.online).map((n) => `<option value="${esc(n.id)}">${esc(n.id)}${n.status === "full" ? "（满载）" : ""}</option>`).join("");
    if ([...target.options].some((o) => o.value === previous)) target.value = previous;
  }

  function renderSessions(state) {
    const active = $("activeList");
    active.innerHTML = state.active_cards.length ? state.active_cards.map((t) => `
      <div class="session-card">
        <div class="session-top"><span class="task-name">${esc(t.id)}</span><small>${esc(t.skill)} · 到达 ${clock(t.arrived)} s · 截止 ${clock(t.deadline)} s</small></div>
        <div class="path-line"><span>请求方</span><span class="arrow">→</span><span>AgentSwitch</span><span class="arrow">→</span><span class="node-tag">${esc(t.node)}</span><span>执行中</span></div>
        <div class="session-foot"><span>会话归属：${esc(t.node)} · 并发位已占用</span><button class="link-btn" data-cancel="${esc(t.id)}">取消任务</button></div>
      </div>`).join("") : '<div class="empty-mini">暂无执行中的任务<br>提交请求并推进时钟观察 start / done / result</div>';
    const wait = $("waitList");
    wait.innerHTML = state.waiting_cards.length ? state.waiting_cards.map((t) => `
      <div class="session-card waiting">
        <div class="session-top"><span class="task-name wait">${esc(t.id)}</span><small>${esc(t.skill)} · 到达 ${clock(t.arrived)} s · 截止 ${clock(t.deadline)} s</small></div>
        <div class="path-line"><span>请求方</span><span class="arrow">→</span><span>AgentSwitch</span><span class="arrow">⇢</span><span>等待队列</span>${t.target ? ` · 指定 <span class="node-tag">${esc(t.target)}</span>` : ""}</div>
        <div class="session-foot"><span>原因：${esc(t.reason)}${t.blocked_by && t.blocked_by.length ? "（" + esc(t.blocked_by.join("、")) + "）" : ""}</span><button class="link-btn" data-cancel="${esc(t.id)}">取消任务</button></div>
      </div>`).join("") : '<div class="empty-mini">等待队列为空<br>满载时新请求会按入队顺序显示在这里</div>';
    const body = $("resultBody");
    if (!state.results.length) {
      body.innerHTML = '<tr><td colspan="7"><div class="empty-mini" style="min-height:75px">尚无终态；完成、拒绝、超时、取消的实际结果将出现在这里</div></td></tr>';
    } else {
      body.innerHTML = state.results.map((r) => {
        const elapsed = (r.status === "已完成" && r.arrived !== null && r.arrived !== undefined && r.finished !== null) ? (r.finished - r.arrived) : null;
        return `<tr><td><b>${esc(r.task)}</b></td><td>${esc(r.skill || "—")}</td><td><span class="status-chip ${RESULT_CLASS[r.status] || ""}">${esc(r.status)}</span></td><td>${esc(r.node || "—")}</td><td>${clock(r.arrived)} s</td><td>${clock(r.finished)} s</td><td>${elapsed === null ? "—" : num(elapsed, 2) + " s"}</td></tr>`;
      }).join("");
    }
  }

  function eventDetail(e) {
    switch (e.type) {
      case "reset": return "创建全新的 Switch 实例";
      case "register": { const a = e.agent; return `节点 ${esc(a.id)} · 能力 [${esc(a.skills.join(", "))}] · 容量 ${a.capacity} · 时延 ${num(a.delay)} s · 费用 ${num(a.cost)}`; }
      case "offline": return `节点 ${esc(e.id)} 下线，其执行中任务退回等待并尝试改派`;
      case "request": { const t = e.task; return `任务 ${esc(t.id)} 需要 ${esc(t.skill)} · 截止 ${clock(t.deadline)} s${t.target ? " · 指定 " + esc(t.target) : ""}${t.deps && t.deps.length ? " · 前驱 " + esc(t.deps.join("、")) : ""}`; }
      case "done": return `节点 ${esc(e.agent)} 交付任务 ${esc(e.id)} 的执行回执`;
      case "tick": return `截止检查${e.id ? " · 时钟任务 " + esc(e.id) : ""}`;
      case "cancel": return `请求取消任务 ${esc(e.id)}`;
      default: return esc(JSON.stringify(e));
    }
  }
  function renderLog(state) {
    $("logCount").textContent = state.log.length;
    const list = $("logList");
    const items = state.log.slice().reverse();
    list.innerHTML = items.map((entry) => {
      const e = entry.event;
      const actions = entry.actions || [];
      return `<div class="log-entry"><span class="log-time">${clock(entry.time)} s</span><span><span class="log-verb ${esc(e.type)}">${esc(e.type)}</span></span><span class="log-detail">${eventDetail(e)}<span class="log-actions ${actions.length ? "" : "empty"}">→ ${actions.length ? esc(JSON.stringify(actions)) : "[]"}</span></span></div>`;
    }).join("");
  }

  function setState(state) {
    current = state;
    const s = state.summary;
    $("statTime").textContent = clock(state.time) + " s";
    $("statRequests").textContent = s.requests;
    $("statSuccess").textContent = s.success;
    $("statRate").textContent = s.requests ? num(s.completion_pct, 1) + "%" : "—";
    $("statQueues").textContent = s.active + " / " + s.waiting;
    $("statCost").textContent = num(s.paid_cost, 1);
    $("reqCount").textContent = s.requests;
    $("hubOnline").textContent = state.snapshot.online.length;
    $("hubActive").textContent = s.active;
    $("hubWaiting").textContent = s.waiting;
    $("activeCount").textContent = s.active;
    $("waitCount").textContent = s.waiting;
    $("resultCount").textContent = s.terminated;
    $("modeBadge").textContent = state.mode;
    if ($("modeSelect").value !== state.mode) $("modeSelect").value = state.mode;
    renderNodes(state);
    renderSessions(state);
    renderLog(state);
  }
  function summarize(actions) {
    if (!actions || !actions.length) return "已处理，Switch 返回空动作列表 []";
    return "Switch 动作：" + JSON.stringify(actions);
  }

  async function refresh() {
    if (inflight) return;
    inflight = true;
    try {
      const state = await api("/api/state");
      setState(state);
      conn(true, "● 已连接本地操作台");
    } catch (err) {
      conn(false, "● 连接中断：" + err.message);
    } finally { inflight = false; }
  }
  async function post(path, body, success) {
    if (inflight) return null;
    inflight = true;
    try {
      const data = await api(path, body);
      setState(data.state);
      conn(true, "● 已连接本地操作台");
      if (success) toast(typeof success === "function" ? success(data) : success);
      return data;
    } catch (err) {
      toast(err.message, true);
      conn(false, "● 操作未执行：" + err.message);
      return null;
    } finally { inflight = false; }
  }

  $("demoBtn").addEventListener("click", () => post("/api/demo", {}, "已载入示例拓扑：A、B 支持 math/analysis，C、D 支持 code/search。"));
  $("resetBtn").addEventListener("click", () => post("/api/reset", {}, "已创建全新的 Switch 实例，虚拟时钟归零。"));
  $("modeSelect").addEventListener("change", (ev) => post("/api/mode", { mode: ev.target.value }, (d) => "后续事件使用策略：" + d.state.mode));
  $("taskForm").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const deps = $("depsInput").value.split(/[,，\s]+/).map((x) => x.trim()).filter(Boolean);
    post("/api/request", { skill: $("skillInput").value.trim(), window: Number($("windowInput").value), target: $("targetSelect").value || null, deps }, (d) => summarize(d.actions));
  });
  $("nodeForm").addEventListener("submit", (ev) => {
    ev.preventDefault();
    post("/api/register", { id: $("nodeId").value.trim(), skills: $("nodeSkills").value, capacity: Number($("nodeCapacity").value), delay: Number($("nodeDelay").value), cost: Number($("nodeCost").value) }, (d) => summarize(d.actions));
  });
  $("nodeGrid").addEventListener("click", (ev) => {
    const button = ev.target.closest("[data-node-action]");
    if (!button || !current) return;
    const node = current.nodes.find((n) => n.id === button.dataset.id);
    if (!node) return;
    if (button.dataset.nodeAction === "offline") {
      post("/api/offline", { id: node.id }, (d) => "节点 " + node.id + " 下线；" + summarize(d.actions));
    } else {
      post("/api/register", { id: node.id, skills: node.skills, capacity: node.capacity, delay: node.delay, cost: node.cost }, (d) => "节点 " + node.id + " 重新上线；" + summarize(d.actions));
    }
  });
  document.querySelector(".flow-grid").addEventListener("click", (ev) => {
    const button = ev.target.closest("[data-cancel]");
    if (!button) return;
    post("/api/cancel", { id: button.dataset.cancel }, (d) => "取消 " + button.dataset.cancel + "：" + summarize(d.actions));
  });
  document.querySelectorAll("[data-advance]").forEach((button) => {
    button.addEventListener("click", () => post("/api/advance", { dt: Number(button.dataset.advance) }, (d) => "时钟推进到 " + clock(d.state.time) + " s；" + summarize(d.actions)));
  });
  function stopAuto() {
    if (autoTimer) clearInterval(autoTimer);
    autoTimer = null;
    $("autoBtn").classList.remove("running");
    $("autoBtn").textContent = "▶ 自动运行";
  }
  $("autoBtn").addEventListener("click", () => {
    if (autoTimer) { stopAuto(); return; }
    $("autoBtn").classList.add("running");
    $("autoBtn").textContent = "⏸ 暂停";
    autoTimer = setInterval(async () => {
      if (inflight) return;
      inflight = true;
      try {
        const data = await api("/api/advance", { dt: 1 });
        setState(data.state);
        conn(true, "● 已连接本地操作台");
      } catch (err) {
        toast(err.message, true); stopAuto();
      } finally { inflight = false; }
    }, 720);
  });

  refresh();
  setInterval(refresh, 2800);
})();
