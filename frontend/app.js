"use strict";

const $ = (sel) => document.querySelector(sel);

const app = {
  view: "live",
  live: null,
  trace: null,
  rpIndex: 0,
  rpPlaying: false,
  rpTimer: null,
  autoLive: false,
  autoTimer: null,
  discoverResult: "",
  flash: "",
};

function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  let data = {};
  try { data = await res.json(); } catch (err) { data = { error: "响应解析失败" }; }
  if (!res.ok || data.error) {
    app.flash = data.error || `请求失败（${res.status}）`;
  }
  return data;
}

async function post(path, body) {
  const data = await api(path, body);
  if (data && data.state) {
    app.live = data.state;
    render();
  }
  return data;
}

function setOptions(select, html) {
  if (select.dataset.sig === html) return;
  select.dataset.sig = html;
  const value = select.value;
  select.innerHTML = html;
  if ([...select.options].some((o) => o.value === value)) select.value = value;
}

/* ---------------- 渲染：实时操作台 ---------------- */

function renderLive() {
  const s = app.live;
  if (!s) return;
  $("#clock").textContent = s.now.toFixed(1) + " s";
  const modeSel = $("#mode-select");
  if (document.activeElement !== modeSel) modeSel.value = s.mode;

  const skills = s.skills || [];
  const skillHtml = skills.map((k) => `<option value="${esc(k)}">`).join("");
  if ($("#skill-list").dataset.sig !== skillHtml) {
    $("#skill-list").dataset.sig = skillHtml;
    $("#skill-list").innerHTML = skillHtml;
  }
  setOptions($("#req-target"), `<option value="">任意（按策略选路）</option>` +
    s.nodes.filter((n) => n.online).map((n) => `<option value="${esc(n.id)}">${esc(n.id)}</option>`).join(""));
  setOptions($("#node-select"), `<option value="">（新节点）</option>` +
    s.nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.id)}${n.online ? "" : "（离线）"}</option>`).join(""));
  $("#req-id").placeholder = "留空自动编号 " + s.next_task_id;

  $("#upcoming").textContent = s.upcoming.length
    ? "即将到期 / 完成：" + s.upcoming.slice(0, 6)
        .map((u) => `${Number(u.time).toFixed(1)}s ${u.type} ${u.id}`).join("、")
    : "暂无预约的 tick / done 事件";

  $("#discover-result").textContent = app.flash || app.discoverResult;
  app.flash = "";

  renderTopology({ mode: s.mode, nodes: s.nodes, snapshot: s.snapshot });
  renderQueues(s.waiting, s.active, s.now);
  renderStats(s.stats);
  renderLog(s.log);
  $("#metrics").textContent = "";
}

/* ---------------- 渲染：轨迹回放 ---------------- */

function replayView(index) {
  const trace = app.trace;
  const records = trace.events;
  const idx = Math.max(0, Math.min(index, records.length - 1));
  const tasks = {};
  const nodeInfo = {};
  const completed = new Set();
  const stats = {
    requests: 0, starts: 0, results: 0, expired: 0, rejected: 0, cancelled: 0,
    cost: 0, on_time: 0, delivered_latency: 0,
  };
  const log = [];
  for (let i = 0; i <= idx; i++) {
    const rec = records[i];
    const ev = rec.event;
    if (ev.type === "register") nodeInfo[ev.agent.id] = ev.agent;
    if (ev.type === "request" && !(ev.task.id in tasks)) {
      tasks[ev.task.id] = {
        id: ev.task.id, skill: ev.task.skill, deadline: ev.task.deadline,
        deps: ev.task.deps || [], target: ev.task.target, arrival: ev.time,
      };
      stats.requests += 1;
    }
    for (const a of rec.actions || []) {
      const op = a[0];
      if (op === "found") continue;
      const tid = a[1];
      const task = tasks[tid];
      if (op === "start") {
        stats.starts += 1;
        stats.cost += nodeInfo[a[2]] ? nodeInfo[a[2]].cost : 0;
      } else if (op === "result") {
        stats.results += 1;
        completed.add(tid);
        if (task && rec.time < task.deadline) {
          stats.on_time += 1;
          stats.delivered_latency += rec.time - task.arrival;
        }
      } else if (op === "expire") {
        stats.expired += 1;
      } else if (op === "reject") {
        stats.rejected += 1;
      } else if (op === "cancelled") {
        stats.cancelled += 1;
      }
    }
    log.push({ time: rec.time, event: ev, actions: rec.actions });
  }
  const rec = records[idx];
  const snapshot = rec.snapshot;
  const waiting = snapshot.waiting.map((id) => {
    const t = tasks[id] || { id };
    return {
      id, skill: t.skill, deadline: t.deadline, deps: t.deps || [], target: t.target,
      arrival: t.arrival, ready: (t.deps || []).every((d) => completed.has(d)),
    };
  });
  const active = Object.entries(snapshot.active).map(([id, node]) => {
    const t = tasks[id] || { id };
    return { id, node, skill: t.skill, deadline: t.deadline, arrival: t.arrival };
  });
  stats.on_time_rate = stats.requests ? stats.on_time / stats.requests : null;
  stats.avg_latency = stats.on_time ? stats.delivered_latency / stats.on_time : null;
  return { now: rec.time, mode: trace.mode, nodes: rec.nodes, snapshot, waiting, active, stats, log };
}

function renderReplay() {
  const trace = app.trace;
  if (!trace) {
    renderStats(null);
    renderLog([]);
    $("#metrics").textContent = "请选择轨迹并点击“载入轨迹”";
    return;
  }
  const view = replayView(app.rpIndex);
  const last = trace.events.length - 1;
  $("#clock").textContent = Number(view.now).toFixed(1) + " s";
  $("#mode-select").value = trace.mode;
  $("#upcoming").textContent = `轨迹：group ${trace.group} · seed ${trace.seed} · size ${trace.size} · ${trace.mode}`;
  $("#rp-pos").textContent = `${app.rpIndex} / ${last}`;
  $("#rp-slider").max = String(last);
  $("#rp-slider").value = String(app.rpIndex);
  renderTopology(view);
  renderQueues(view.waiting, view.active, view.now);
  renderStats(view.stats);
  renderLog(view.log);
  $("#metrics").textContent = app.rpIndex === last
    ? `仿真指标：rate=${trace.metrics.rate}，latency=${trace.metrics.latency}，cost=${trace.metrics.cost}，fairness=${trace.metrics.fairness}`
    : "";
}

function render() {
  if (app.view === "live") renderLive();
  else renderReplay();
}

/* ---------------- 拓扑图 ---------------- */

function renderTopology(view) {
  const svg = $("#topology");
  const nodes = view.nodes || [];
  const snapshot = view.snapshot || { online: [], waiting: [], active: {} };
  const n = nodes.length;
  const dense = n > 20 ? "mini" : (n > 12 ? "compact" : "");
  const cols = n <= 1 ? 1 : n <= 4 ? 2 : n <= 6 ? 3 : Math.min(6, Math.ceil(Math.sqrt(n)));
  const rows = Math.max(1, Math.ceil(n / cols));
  const cardW = dense === "mini" ? 92 : dense === "compact" ? 112 : 150;
  const cardH = dense === "mini" ? 44 : dense === "compact" ? 52 : 62;
  const gapX = dense === "mini" ? 10 : dense === "compact" ? 14 : 24;
  const gapY = dense === "mini" ? 16 : dense === "compact" ? 20 : 30;
  const areaX = dense ? 480 : 520;
  const gridW = cols * cardW + (cols - 1) * gapX;
  const gridH = rows * cardH + (rows - 1) * gapY;
  const W = areaX + gridW + 24;
  const H = Math.max(340, gridH + (dense === "mini" ? 48 : 92));
  const cy = H / 2;
  const rq = { x: 18, y: cy - 32, w: 130, h: 64 };
  const sw = { x: 230, y: cy - 42, w: 150, h: 84 };
  const gridTop = Math.round((H - gridH) / 2 + 6);
  const parts = [];
  const edges = [];

  parts.push(`<g class="box requester">
    <rect x="${rq.x}" y="${rq.y}" width="${rq.w}" height="${rq.h}" rx="10"/>
    <text x="${rq.x + rq.w / 2}" y="${rq.y + 27}" class="boxtitle">请求方 / 操作台</text>
    <text x="${rq.x + rq.w / 2}" y="${rq.y + 46}" class="boxsub">发起 · 取消 · 查询</text>
  </g>`);
  parts.push(`<g class="box switchbox">
    <rect x="${sw.x}" y="${sw.y}" width="${sw.w}" height="${sw.h}" rx="10"/>
    <text x="${sw.x + sw.w / 2}" y="${sw.y + 28}" class="boxtitle">Switch</text>
    <text x="${sw.x + sw.w / 2}" y="${sw.y + 47}" class="boxsub">模式 ${esc(view.mode)}</text>
    <text x="${sw.x + sw.w / 2}" y="${sw.y + 65}" class="boxsub">在线 ${snapshot.online.length} · 等待 ${snapshot.waiting.length} · 活动 ${Object.keys(snapshot.active).length}</text>
  </g>`);
  parts.push(`<line x1="${rq.x + rq.w}" y1="${cy}" x2="${sw.x}" y2="${cy}" class="link"/>`);

  const activeByNode = {};
  for (const [tid, nid] of Object.entries(snapshot.active)) {
    (activeByNode[nid] = activeByNode[nid] || []).push(tid);
  }

  const sx = sw.x + sw.w;
  nodes.forEach((node, i) => {
    const col = i % cols;
    const row = Math.floor(i / cols);
    const x = areaX + col * (cardW + gapX);
    const y = gridTop + row * (cardH + gapY);
    const tasks = activeByNode[node.id] || [];
    const busy = tasks.length > 0;
    const cls = ["nodecard", dense, node.online ? "online" : "offline", busy ? "busy" : ""].filter(Boolean).join(" ");
    const linkCls = ["link", "node-link", busy ? "active" : "", node.online ? "" : "off"].filter(Boolean).join(" ");
    const ny = y + cardH / 2;
    edges.push(`<path d="M ${sx} ${cy} C ${sx + 64} ${cy}, ${x - 64} ${ny}, ${x} ${ny}" class="${linkCls}"/>`);

    const pad = dense ? 8 : 11;
    const l1 = y + cardH * 0.33;
    const l2 = y + cardH * 0.62;
    const barH = dense === "mini" ? 5 : 7;
    const barY = y + cardH - barH - (dense ? 7 : 9);
    const ratio = node.capacity ? Math.min(1, node.busy / node.capacity) : 0;
    const barW = Math.max(0, (cardW - 2 * pad) * ratio);
    const loadText = node.online ? `${node.busy}/${node.capacity}` : "离线";
    const showTasksInCard = dense === "mini" && busy;
    const rightText = showTasksInCard ? tasks.join(",") : loadText;
    parts.push(`<g class="${cls}">
      <rect x="${x}" y="${y}" width="${cardW}" height="${cardH}" rx="8"/>
      <text x="${x + pad}" y="${l1}" class="nid">${esc(node.id)}</text>
      <text x="${x + cardW - pad}" y="${l1}" class="nskill" text-anchor="end">${esc((node.skills || []).join(","))}</text>
      <text x="${x + pad}" y="${l2}" class="nmeta">d=${node.delay} c=${node.cost}</text>
      <text x="${x + cardW - pad}" y="${l2}" class="nload" text-anchor="end"${showTasksInCard ? ' fill="#d97706"' : ""}>${esc(rightText)}</text>
      <rect x="${x + pad}" y="${barY}" width="${cardW - 2 * pad}" height="${barH}" rx="${barH / 2}" class="bar-bg"/>
      <rect x="${x + pad}" y="${barY}" width="${barW}" height="${barH}" rx="${barH / 2}" class="bar-fill"/>
    </g>`);
    if (busy && dense !== "mini") {
      parts.push(`<text x="${x + cardW / 2}" y="${y + cardH + 13}" class="tasktag">${esc(tasks.join(","))}</text>`);
    }
  });
  if (!n) {
    parts.push(`<text x="${areaX}" y="${gridTop + 40}" class="nmeta">暂无节点，请在左侧注册节点</text>`);
  }
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = parts.slice(0, 3).join("") + edges.join("") + parts.slice(3).join("");
}

/* ---------------- 队列 / 统计 / 日志 ---------------- */

function renderQueues(waiting, active, now) {
  $("#waiting-count").textContent = String(waiting.length);
  $("#active-count").textContent = String(active.length);

  const wl = $("#waiting-list");
  if (!waiting.length) {
    wl.innerHTML = `<div class="empty">队列为空</div>`;
  } else {
    wl.innerHTML = `<table><thead><tr><th>#</th><th>任务</th><th>技能</th><th>截止</th><th>状态</th></tr></thead><tbody>` +
      waiting.map((t, i) => {
        const badges = [];
        if (t.target) badges.push(`<span class="badge node">指定 ${esc(t.target)}</span>`);
        if (t.ready) badges.push(`<span class="badge ok">就绪</span>`);
        else badges.push(`<span class="badge warn">等待前驱 ${esc((t.deps || []).join(","))}</span>`);
        return `<tr><td>${i + 1}</td><td>${esc(t.id)}</td><td>${esc(t.skill)}</td><td>${Number(t.deadline).toFixed(1)}</td><td>${badges.join("")}</td></tr>`;
      }).join("") + `</tbody></table>`;
  }

  const al = $("#active-list");
  if (!active.length) {
    al.innerHTML = `<div class="empty">没有正在执行的任务</div>`;
  } else {
    al.innerHTML = `<table><thead><tr><th>任务</th><th>节点</th><th>技能</th><th>截止</th><th>剩余</th></tr></thead><tbody>` +
      active.map((t) => {
        const left = Number(t.deadline) - Number(now);
        return `<tr><td>${esc(t.id)}</td><td><span class="badge node">${esc(t.node)}</span></td><td>${esc(t.skill)}</td><td>${Number(t.deadline).toFixed(1)}</td><td>${left.toFixed(1)} s</td></tr>`;
      }).join("") + `</tbody></table>`;
  }
}

function renderStats(stats) {
  const el = $("#stats");
  if (!stats) { el.innerHTML = `<div class="empty">暂无数据</div>`; return; }
  const rate = stats.on_time_rate == null ? "—" : (stats.on_time_rate * 100).toFixed(1) + "%";
  const avg = stats.avg_latency == null ? "—" : Number(stats.avg_latency).toFixed(2) + " s";
  const cells = [
    ["请求数", stats.requests],
    ["派发次数", stats.starts],
    ["交付", stats.results],
    ["过期", stats.expired],
    ["拒绝", stats.rejected],
    ["取消", stats.cancelled],
    ["总费用", stats.cost],
    ["按时率", rate],
    ["平均交付时延", avg],
  ];
  el.innerHTML = cells.map(([k, v]) => `<div class="stat"><div class="v">${esc(v)}</div><div class="k">${esc(k)}</div></div>`).join("");
}

function summarizeEvent(ev) {
  switch (ev.type) {
    case "register":
      return `register ${ev.agent.id} [${(ev.agent.skills || []).join(",")}] cap=${ev.agent.capacity} delay=${ev.agent.delay} cost=${ev.agent.cost}`;
    case "offline":
      return `offline ${ev.id}`;
    case "discover":
      return `discover skill=${ev.skill}${ev.target ? " target=" + ev.target : ""}`;
    case "request": {
      const t = ev.task || {};
      return `request ${t.id} skill=${t.skill} deadline=${t.deadline}` +
        (t.deps && t.deps.length ? ` deps=${t.deps.join(",")}` : "") +
        (t.target ? ` target=${t.target}` : "");
    }
    case "done":
      return `done ${ev.id}@${ev.agent}`;
    case "cancel":
      return `cancel ${ev.id}`;
    case "tick":
      return `tick ${ev.id}`;
    default:
      return ev.type;
  }
}

function summarizeActions(actions) {
  if (!actions || !actions.length) return "";
  return actions.map((a) => a[0] === "found" ? `found ${JSON.stringify(a[1])}` : a.join(" ")).join(" | ");
}

function renderLog(entries) {
  const el = $("#log");
  el.innerHTML = entries.map((r) => {
    const acts = summarizeActions(r.actions);
    return `<div class="log-entry"><span class="t">t=${Number(r.time).toFixed(1)}</span>` +
      `<span class="ev ${esc(r.event.type)}">${esc(summarizeEvent(r.event))}</span>` +
      (acts ? `<span class="act">→ ${esc(acts)}</span>` : `<span class="act none">→ []</span>`) + `</div>`;
  }).join("");
  el.scrollTop = el.scrollHeight;
}

/* ---------------- 交互：实时操作台 ---------------- */

function bindLive() {
  $("#request-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const skill = $("#req-skill").value.trim();
    if (!skill) { app.flash = "请填写技能"; render(); return; }
    const data = await post("/api/request", {
      id: $("#req-id").value.trim(),
      skill,
      allowed: Number($("#req-allowed").value) || 20,
      deps: $("#req-deps").value.trim(),
      target: $("#req-target").value,
    });
    const acts = data.actions || [];
    if (acts.length && acts[0][0] === "reject") {
      app.discoverResult = `任务 ${acts[0][1]} 被拒绝：无匹配节点或已过期`;
    } else if (acts.length && acts[0][0] === "start") {
      app.discoverResult = `任务 ${acts[0][1]} 已派发到 ${acts[0][2]}`;
    } else {
      app.discoverResult = "任务已进入等待队列";
    }
    $("#req-id").value = "";
    $("#req-deps").value = "";
    render();
  });

  $("#cancel-btn").addEventListener("click", async () => {
    const id = $("#cancel-id").value.trim();
    if (!id) { app.flash = "请输入要取消的任务 ID"; render(); return; }
    const data = await post("/api/cancel", { id });
    const acts = data.actions || [];
    app.discoverResult = acts.length ? `已取消 ${acts[0][1]}` : `任务 ${id} 不存在或已结束`;
    render();
  });

  $("#discover-btn").addEventListener("click", async () => {
    const skill = $("#discover-skill").value.trim();
    if (!skill) { app.flash = "请输入技能"; render(); return; }
    const data = await post("/api/discover", { skill });
    const acts = data.actions || [];
    if (acts.length && acts[0][0] === "found") {
      const ids = acts[0][1];
      app.discoverResult = ids.length ? `found：${ids.join(", ")}` : `技能 ${skill} 暂无在线节点`;
    }
    render();
  });

  $("#node-select").addEventListener("change", () => {
    const id = $("#node-select").value;
    const node = (app.live ? app.live.nodes : []).find((n) => n.id === id);
    if (!node) return;
    $("#node-id").value = node.id;
    $("#node-skills").value = node.skills.join(",");
    $("#node-capacity").value = node.capacity;
    $("#node-delay").value = node.delay;
    $("#node-cost").value = node.cost;
  });

  $("#node-online").addEventListener("click", async () => {
    const id = $("#node-id").value.trim();
    if (!id) { app.flash = "请填写节点 ID"; render(); return; }
    const data = await post("/api/node/online", {
      id,
      skills: $("#node-skills").value.trim(),
      capacity: Number($("#node-capacity").value) || 1,
      delay: Number($("#node-delay").value) || 0,
      cost: Number($("#node-cost").value) || 0,
    });
    app.discoverResult = `节点 ${id} 已上线/更新` + (data.actions && data.actions.length ? "，并派发了等待任务" : "");
    render();
  });

  $("#node-offline").addEventListener("click", async () => {
    const id = $("#node-id").value.trim();
    if (!id) { app.flash = "请填写要下线的节点 ID"; render(); return; }
    const data = await post("/api/node/offline", { id });
    app.discoverResult = `节点 ${id} 已下线` + (data.actions && data.actions.length ? "，执行中任务已改派" : "");
    render();
  });

  for (const [id, dt] of [["#step-1", 1], ["#step-5", 5], ["#step-10", 10]]) {
    $(id).addEventListener("click", () => post("/api/advance", { dt }));
  }

  $("#auto-advance").addEventListener("click", () => {
    app.autoLive = !app.autoLive;
    $("#auto-advance").textContent = "自动推进：" + (app.autoLive ? "开" : "关");
    if (app.autoTimer) { clearInterval(app.autoTimer); app.autoTimer = null; }
    if (app.autoLive) {
      app.autoTimer = setInterval(() => { if (app.view === "live") post("/api/advance", { dt: 1 }); }, 1000);
    }
  });

  $("#reset-btn").addEventListener("click", async () => {
    app.discoverResult = "";
    await post("/api/reset", { mode: $("#mode-select").value });
  });

  $("#mode-select").addEventListener("change", async () => {
    if (app.view !== "live") return;
    await post("/api/mode", { mode: $("#mode-select").value });
  });
}

/* ---------------- 交互：轨迹回放 ---------------- */

async function loadTraceList() {
  const data = await api("/api/traces");
  const names = data.traces || [];
  const sel = $("#trace-select");
  sel.innerHTML = names.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
  if (names.length && !app.trace) await loadTrace(names[0]);
}

async function loadTrace(name) {
  if (!name) return;
  const data = await api("/api/trace/" + encodeURIComponent(name));
  if (!data || data.error) return;
  stopReplay();
  app.trace = data;
  app.rpIndex = 0;
  if (app.view === "replay") render();
}

function stopReplay() {
  app.rpPlaying = false;
  if (app.rpTimer) { clearInterval(app.rpTimer); app.rpTimer = null; }
  const btn = $("#rp-play");
  if (btn) btn.textContent = "播放";
}

function startReplay() {
  if (!app.trace) return;
  const speed = Number($("#rp-speed").value) || 1;
  app.rpPlaying = true;
  $("#rp-play").textContent = "暂停";
  if (app.rpTimer) clearInterval(app.rpTimer);
  app.rpTimer = setInterval(() => {
    const last = app.trace.events.length - 1;
    if (app.rpIndex >= last) { stopReplay(); return; }
    app.rpIndex += 1;
    renderReplay();
  }, Math.max(60, 700 / speed));
}

function bindReplay() {
  $("#trace-load").addEventListener("click", () => loadTrace($("#trace-select").value));
  $("#rp-prev").addEventListener("click", () => {
    stopReplay();
    app.rpIndex = Math.max(0, app.rpIndex - 1);
    renderReplay();
  });
  $("#rp-next").addEventListener("click", () => {
    stopReplay();
    if (!app.trace) return;
    app.rpIndex = Math.min(app.trace.events.length - 1, app.rpIndex + 1);
    renderReplay();
  });
  $("#rp-play").addEventListener("click", () => {
    if (app.rpPlaying) stopReplay();
    else startReplay();
  });
  $("#rp-slider").addEventListener("input", () => {
    stopReplay();
    app.rpIndex = Number($("#rp-slider").value);
    renderReplay();
  });
  $("#rp-speed").addEventListener("change", () => {
    if (app.rpPlaying) startReplay();
  });
}

function setView(view) {
  app.view = view;
  $("#tab-live").classList.toggle("active", view === "live");
  $("#tab-replay").classList.toggle("active", view === "replay");
  document.querySelector("main").classList.toggle("replay", view === "replay");
  $("#live-controls").classList.toggle("hidden", view !== "live");
  $("#replay-bar").classList.toggle("hidden", view !== "replay");
  $("#mode-select").disabled = view !== "live";
  if (view !== "replay") stopReplay();
  render();
}

async function init() {
  bindLive();
  bindReplay();
  $("#tab-live").addEventListener("click", () => setView("live"));
  $("#tab-replay").addEventListener("click", () => setView("replay"));
  await loadTraceList();
  const data = await api("/api/state");
  if (data && data.snapshot) app.live = data;
  render();
}

init();
