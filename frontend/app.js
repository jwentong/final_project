const SID = (() => {
  let id = sessionStorage.getItem("as_sid");
  if (!id) { id = "s" + Math.random().toString(36).slice(2, 9); sessionStorage.setItem("as_sid", id); }
  return id;
})();

let currentState = null;
let autoTimer = null;
let lastLogKey = "";
let lastAnimatedActions = "";
let toastTimer = null;

const $ = (id) => document.getElementById(id);

function toast(message, isError = false) {
  const el = $("toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

async function api(path, body = {}) {
  const res = await fetch(`/api/${path}?sid=${encodeURIComponent(SID)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data;
  try { data = await res.json(); } catch (e) { data = { error: "服务器返回无法解析" }; }
  if (!res.ok) throw new Error(data.error || `请求失败 (${res.status})`);
  return data;
}

function fmt(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Number(value).toFixed(digits);
}

function pct(value) { return (value * 100).toFixed(1) + "%"; }

function renderMetrics(s) {
  const m = s.metrics;
  const online = s.nodes.filter((n) => n.online).length;
  const activeCount = Object.keys(s.active).length;
  const cards = [
    ["在线节点", `${online}/${s.nodes.length}`, "点击节点可切换上下线", ""],
    ["活动会话", activeCount, "占用并发位", ""],
    ["等待队列", s.waiting.length, "按入队顺序排队", "amber"],
    ["按时完成", `${m.success}/${m.total}`, `完成率 ${pct(m.rate)}`, "emerald"],
    ["平均归一化时延", fmt(m.latency, 3), "L = 耗时 / 允许时长", "violet"],
    ["单位成功成本", m.cost === null ? "无可用数据" : fmt(m.cost, 2), `总费用 ${fmt(m.cost_total, 1)}`, "amber"],
    ["Jain 公平性 J", fmt(m.fairness, 3), "同能力节点利用率均衡", ""],
    ["综合得分 P", fmt(m.score, 4), "按 SCORING.md 公式", "rose"],
  ];
  $("metrics").innerHTML = cards.map(([label, value, sub, cls]) => `
    <div class="metric ${cls}">
      <div class="label">${label}</div>
      <div class="value">${value}</div>
      <div class="sub">${sub}</div>
    </div>`).join("");
}

function renderTopology(s) {
  const grid = $("node-grid");
  grid.innerHTML = s.nodes.map((node) => {
    const busy = node.busy;
    const cls = !node.online ? "offline" : (busy > 0 ? "busy" : "online");
    const status = !node.online ? "离线" : (busy > 0 ? "执行中" : "在线空闲");
    const slots = Array.from({ length: node.capacity }, (_, i) =>
      `<span class="slot ${i < busy ? "on" : ""}"></span>`).join("");
    const chips = node.tasks.map((t) => `<span class="chip">${t}</span>`).join("") || `<span class="chip" style="opacity:.35">空闲</span>`;
    return `
      <div class="node ${cls}" data-node="${node.id}" title="点击切换 ${node.id} 上下线">
        <div class="node-top"><span class="node-id">${node.id}</span><span class="status">${status}</span></div>
        <div><span class="skill">${node.skills.join(" / ")}</span></div>
        <div class="meta">容量 <b>${node.capacity}</b> · 耗时 <b>${node.delay}s</b> · 成本 <b>${node.cost}</b></div>
        <div class="slots">${slots}</div>
        <div class="task-chips">${chips}</div>
      </div>`;
  }).join("") || `<div class="empty">暂无节点，请在右侧注册节点或加载示例</div>`;
  grid.querySelectorAll(".node").forEach((el) => {
    el.addEventListener("click", () => toggleNode(el.dataset.node));
  });

  const skills = [...new Set(s.nodes.flatMap((n) => n.skills))].sort();
  $("skill-options").innerHTML = skills.map((x) => `<option value="${x}">`).join("");
  $("node-options").innerHTML = s.nodes.map((n) => `<option value="${n.id}">`).join("");
  requestAnimationFrame(() => drawLinks(s));
}

function drawLinks(s) {
  const svg = $("links");
  const topology = $("topology");
  const rect = topology.getBoundingClientRect();
  if (!rect.width) return;
  svg.setAttribute("viewBox", `0 0 ${rect.width} ${rect.height}`);
  const hub = $("hub").getBoundingClientRect();
  const sx = hub.left + hub.width / 2 - rect.left;
  const sy = hub.bottom - rect.top;
  const activeNodes = new Set(Object.values(s.active));
  const parts = [];
  s.nodes.forEach((node) => {
    const el = topology.querySelector(`.node[data-node="${node.id}"]`);
    if (!el) return;
    const r = el.getBoundingClientRect();
    const ex = r.left + r.width / 2 - rect.left;
    const ey = r.top - rect.top;
    const isBusy = activeNodes.has(node.id);
    let stroke = "rgba(52, 211, 153, .32)";
    let dash = "5 7";
    let width = 1.3;
    if (!node.online) { stroke = "rgba(100, 116, 139, .25)"; dash = "2 8"; }
    else if (isBusy) { stroke = "rgba(56, 189, 248, .95)"; dash = "none"; width = 2.4; }
    const midX = (sx + ex) / 2;
    const cy = sy + (ey - sy) * 0.5;
    const d = `M ${sx} ${sy} C ${sx} ${cy}, ${ex} ${cy}, ${ex} ${ey}`;
    parts.push(`<path class="link" data-node="${node.id}" d="${d}" fill="none" stroke="${stroke}" stroke-width="${width}" stroke-dasharray="${dash}" stroke-linecap="round"/>`);
    if (isBusy) {
      const task = Object.entries(s.active).find(([, owner]) => owner === node.id)?.[0] || "";
      parts.push(`<circle r="4" fill="#38bdf8"><animateMotion dur="1.8s" repeatCount="indefinite" path="${d}"/></circle>`);
      parts.push(`<text x="${midX}" y="${(sy + ey) / 2}" fill="#38bdf8" font-size="11" font-family="Consolas, monospace" text-anchor="middle">${task}</text>`);
    }
  });
  svg.innerHTML = parts.join("");
}

function renderWaiting(s) {
  $("waiting-count").textContent = s.waiting.length;
  $("waiting-list").innerHTML = s.waiting.length ? s.waiting.map((task, idx) => `
    <div class="row">
      <span class="id">${task.id}</span>
      <span class="tag">skill: ${task.skill}</span>
      <span class="tag ${task.ready ? "ready" : "wait"}">${task.ready ? "前驱已完成" : "等待前驱"}</span>
      ${task.deps.length ? `<span class="tag">deps: ${task.deps.join(",")}</span>` : ""}
      <span class="right">第 ${idx + 1} 位 · deadline ${task.deadline}s</span>
    </div>`).join("") : `<div class="empty">队列为空：当前没有等待任务</div>`;
}

function renderActive(s) {
  const entries = Object.entries(s.active);
  $("active-count").textContent = entries.length;
  $("active-list").innerHTML = entries.length ? entries.map(([tid, node]) => {
    const task = s.tasks.find((t) => t.id === tid) || {};
    return `<div class="row">
      <span class="id">${tid}</span><span class="arrow">→</span><span class="id" style="color:var(--emerald)">${node}</span>
      <span class="tag">skill: ${task.skill || "-"}</span>
      <span class="right">到达 ${task.arrival}s · deadline ${task.deadline}s</span>
    </div>`;
  }).join("") : `<div class="empty">没有正在执行的任务</div>`;
}

function renderResults(s) {
  if (!s.results.length) {
    $("results-list").innerHTML = `<div class="empty">暂无交付结果</div>`;
    return;
  }
  const rows = [...s.results].reverse().map((r) => `
    <tr><td>${r.id}</td><td>${r.node}</td><td class="num">${r.arrival}</td><td class="num">${r.finish}</td><td class="num">${fmt(r.latency, 3)}</td></tr>`).join("");
  $("results-list").innerHTML = `<table><thead><tr><th>任务</th><th>执行节点</th><th class="num">到达(s)</th><th class="num">交付(s)</th><th class="num">归一化时延</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function actionClass(actions) {
  if (!actions.length) return "";
  const first = actions[0][0];
  if (["result", "start", "expire", "reject", "cancelled", "found"].includes(first)) return first;
  return "";
}

function renderLog(s) {
  if (!s.log.length) {
    $("log-list").innerHTML = `<div class="empty">暂无事件</div>`;
    return;
  }
  $("log-list").innerHTML = [...s.log].reverse().map((entry) => {
    const cls = actionClass(entry.actions);
    const actionsText = entry.actions.length ? JSON.stringify(entry.actions) : "[]（无动作）";
    return `<div class="log-entry ${cls}">
      <div class="log-head"><span class="log-time">t=${entry.time}s</span><span class="log-event">${escapeHtml(entry.event)}</span></div>
      <div class="log-actions ${entry.actions.length ? cls : "none"}">${escapeHtml(actionsText)}</div>
    </div>`;
  }).join("");
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

function renderFound(s) {
  if (!s.found) return;
  const list = s.found;
  $("found-result").innerHTML = list.length
    ? `found → ${list.map((x) => `<strong>${x}</strong>`).join(" ")}`
    : `found → <span style="color:var(--rose)">[] 无匹配节点</span>`;
}

function animateAction(kind, nodeId) {
  if (!nodeId) return;
  const svg = $("links");
  const topology = $("topology");
  const rect = topology.getBoundingClientRect();
  const hub = $("hub").getBoundingClientRect();
  const el = topology.querySelector(`.node[data-node="${nodeId}"]`);
  if (!el) return;
  const r = el.getBoundingClientRect();
  const sx = hub.left + hub.width / 2 - rect.left;
  const sy = hub.bottom - rect.top;
  const ex = r.left + r.width / 2 - rect.left;
  const ey = r.top - rect.top;
  const from = kind === "result" ? { x: ex, y: ey } : { x: sx, y: sy };
  const to = kind === "result" ? { x: sx, y: sy } : { x: ex, y: ey };
  const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  dot.setAttribute("r", "6");
  dot.setAttribute("fill", kind === "result" ? "#34d399" : "#38bdf8");
  dot.setAttribute("filter", "drop-shadow(0 0 6px rgba(56,189,248,.9))");
  svg.appendChild(dot);
  const start = performance.now();
  const duration = 650;
  function step(now) {
    const t = Math.min(1, (now - start) / duration);
    const ease = 1 - Math.pow(1 - t, 3);
    dot.setAttribute("cx", from.x + (to.x - from.x) * ease);
    dot.setAttribute("cy", from.y + (to.y - from.y) * ease);
    if (t < 1) requestAnimationFrame(step); else dot.remove();
  }
  requestAnimationFrame(step);
  el.classList.add("pulse");
  setTimeout(() => el.classList.remove("pulse"), 700);
}

function maybeAnimate(s) {
  if (!s.last_event || !s.last_actions || !s.last_actions.length) return;
  const key = `${s.now}|${JSON.stringify(s.last_event)}|${JSON.stringify(s.last_actions)}|${s.log.length}`;
  if (key === lastAnimatedActions) return;
  lastAnimatedActions = key;
  for (const action of s.last_actions) {
    if (action[0] === "start") animateAction("start", action[2]);
    if (action[0] === "result") {
      const task = s.tasks.find((t) => t.id === action[1]);
      if (task && task.node) animateAction("result", task.node);
    }
  }
}

function render(s) {
  currentState = s;
  $("clock").textContent = s.now;
  $("pending-badge").textContent = `${s.pending} 个待处理事件`;
  renderMetrics(s);
  renderTopology(s);
  renderWaiting(s);
  renderActive(s);
  renderResults(s);
  renderLog(s);
  renderFound(s);
  maybeAnimate(s);
}

async function refresh() {
  try { render(await api("state")); } catch (err) { toast(err.message, true); }
}

async function doAdvance() {
  try {
    const s = await api("advance", {});
    render(s);
    if (s.pending === 0) stopAuto();
  } catch (err) { toast(err.message, true); stopAuto(); }
}

function stopAuto() {
  if (autoTimer) { clearInterval(autoTimer); autoTimer = null; }
  $("btn-auto").textContent = "自动运行";
  $("btn-auto").classList.remove("running");
}

function toggleAuto() {
  if (autoTimer) { stopAuto(); return; }
  $("btn-auto").textContent = "停止自动";
  $("btn-auto").classList.add("running");
  doAdvance();
  autoTimer = setInterval(doAdvance, 700);
}

function nextTaskId(s) {
  let max = 0;
  for (const t of s.tasks || []) {
    const m = /^T(\d+)$/.exec(t.id);
    if (m) max = Math.max(max, Number(m[1]));
  }
  return `T${max + 1}`;
}

async function toggleNode(nodeId) {
  const node = currentState.nodes.find((n) => n.id === nodeId);
  if (!node) return;
  try {
    let s;
    if (node.online) {
      s = await api("event", { type: "offline", id: nodeId });
      toast(`${nodeId} 已下线，执行中的任务已回到等待队列`);
    } else {
      s = await api("event", { type: "register", agent: { id: node.id, skills: node.skills, capacity: node.capacity, delay: node.delay, cost: node.cost } });
      toast(`${nodeId} 已恢复在线`);
    }
    render(s);
  } catch (err) { toast(err.message, true); }
}

function bind() {
  $("mode").addEventListener("change", async (e) => {
    try { render(await api("event", { type: "mode", mode: e.target.value })); toast(`策略已切换为 ${e.target.value}`); }
    catch (err) { toast(err.message, true); }
  });
  $("btn-advance").addEventListener("click", doAdvance);
  $("btn-auto").addEventListener("click", toggleAuto);
  $("btn-demo").addEventListener("click", async () => {
    stopAuto();
    try { render(await api("reset", { demo: true })); lastAnimatedActions = ""; toast("已加载示例拓扑与 4 个任务"); }
    catch (err) { toast(err.message, true); }
  });
  $("btn-reset").addEventListener("click", async () => {
    stopAuto();
    try { render(await api("reset", { demo: false })); lastAnimatedActions = ""; toast("已清空，所有状态重置"); }
    catch (err) { toast(err.message, true); }
  });

  $("request-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const s = currentState;
    const id = $("req-id").value.trim() || nextTaskId(s);
    const skill = $("req-skill").value.trim();
    const allowed = Number($("req-allowed").value);
    if (!skill || !(allowed > 0)) { toast("请填写能力与有效的允许时长", true); return; }
    const deps = $("req-deps").value.split(/[,，\s]+/).map((x) => x.trim()).filter(Boolean);
    const target = $("req-target").value.trim() || null;
    try {
      const next = await api("event", {
        type: "request",
        task: { id, skill, deadline: s.now + allowed, deps, target },
      });
      $("req-id").value = "";
      $("req-deps").value = "";
      render(next);
      toast(`请求 ${id} 已提交`);
    } catch (err) { toast(err.message, true); }
  });

  $("node-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const agent = {
      id: $("node-id").value.trim(),
      skills: $("node-skills").value.split(/[,，\s]+/).map((x) => x.trim()).filter(Boolean),
      capacity: Number($("node-cap").value),
      delay: Number($("node-delay").value),
      cost: Number($("node-cost").value),
    };
    if (!agent.id || !agent.skills.length) { toast("请填写节点 ID 与能力", true); return; }
    try {
      render(await api("event", { type: "register", agent }));
      $("node-id").value = "";
      toast(`节点 ${agent.id} 已注册/更新`);
    } catch (err) { toast(err.message, true); }
  });

  $("discover-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const skill = $("disc-skill").value.trim();
    const target = $("disc-target").value.trim() || null;
    if (!skill) return;
    try { render(await api("event", { type: "discover", skill, target })); }
    catch (err) { toast(err.message, true); }
  });

  window.addEventListener("resize", () => { if (currentState) drawLinks(currentState); });
}

bind();
refresh();
