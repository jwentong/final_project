/* AgentSwitch 操作台前端。所有状态来自服务器的真实 Switch 事件与 snapshot。 */
const $ = (id) => document.getElementById(id);

const STATUS_LABELS = {
  completed: "已完成",
  rejected: "无路由",
  expired: "已过期",
  cancelled: "已取消",
  active: "执行中",
  waiting: "等待中",
};

const STATUS_CLASSES = {
  completed: "status-completed",
  rejected: "status-rejected",
  expired: "status-expired",
  cancelled: "status-cancelled",
  active: "status-active",
  waiting: "status-waiting",
};

let currentState = null;
let toastTimer = null;
let fetchFailed = false;

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

function fmtTime(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toFixed(1);
}

function fmtNumber(value, digits = 1) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toFixed(digits);
}

function showToast(message, kind = "info", duration = 2800) {
  const element = $("toast");
  element.textContent = message;
  element.className = `toast show ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    element.className = "toast";
  }, duration);
}

async function api(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
  let data;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error("服务器返回格式异常");
  }
  if (!response.ok) {
    throw new Error(data.error || `请求失败（${response.status}）`);
  }
  return data;
}

/* ------------------------------------------------------------------
 * 渲染
 * ------------------------------------------------------------------ */
function render(data) {
  currentState = data;
  renderHeader(data);
  renderMetrics(data);
  renderQueue(data);
  renderActive(data);
  renderResults(data);
  renderLogs(data);
  renderRoutes(data);
  renderFormOptions(data);
  renderNodeControls(data.nodes);
  renderTopology(data);
}

function renderHeader(data) {
  $("clock").textContent = fmtTime(data.time);
  $("autoToggle").textContent = data.auto ? "自动运行：开" : "自动运行：关";
  const speed = $("speedSelect");
  if (document.activeElement !== speed) {
    speed.value = String(Math.round(data.speed));
  }
  const mode = $("modeSelect");
  if (document.activeElement !== mode) {
    mode.value = data.mode;
  }
}

function renderMetrics(data) {
  const m = data.metrics;
  const cards = [
    { label: "已交付", value: m.completed, sub: `请求总数 ${m.requests}`, tone: "green" },
    { label: "等待队列", value: m.waiting, sub: "按首次入队顺序", tone: "amber" },
    { label: "执行中", value: m.active, sub: `在线节点 ${m.online}`, tone: "blue" },
    { label: "请求总数", value: m.requests, sub: "已进入交换机", tone: "" },
    { label: "无路由 / 拒绝", value: m.rejected, sub: "没有在线匹配节点", tone: "red" },
    { label: "过期 / 取消", value: m.expired + m.cancelled, sub: `过期 ${m.expired} · 取消 ${m.cancelled}`, tone: "violet" },
    { label: "累计派发费用", value: fmtNumber(m.total_cost, 2), sub: "每次 start 计费", tone: "" },
    { label: "单位成功成本", value: m.cost_per_success === null ? "—" : fmtNumber(m.cost_per_success, 2), sub: "总费用 ÷ 已交付", tone: "blue" },
  ];
  $("metrics").innerHTML = cards.map((card) => `
    <div class="metric-card ${card.tone ? "accent-" + card.tone : ""}">
      <div class="metric-label">${esc(card.label)}</div>
      <div class="metric-value">${esc(card.value)}</div>
      <div class="metric-sub">${esc(card.sub)}</div>
    </div>
  `).join("");
}

function renderQueue(data) {
  const waiting = data.snapshot.waiting || [];
  $("queueCount").textContent = String(waiting.length);
  const container = $("queueList");
  if (!waiting.length) {
    container.innerHTML = '<div class="empty-state">当前没有等待任务</div>';
    return;
  }
  const tasks = new Map(data.tasks.map((task) => [task.id, task]));
  const visible = waiting.slice(0, 40);
  let html = visible.map((id) => {
    const task = tasks.get(id) || {};
    const deps = task.deps && task.deps.length ? ` · deps ${task.deps.join(",")}` : "";
    return `<div class="chip">
      <strong>${esc(id)}</strong>
      <span>${esc(task.skill ?? "—")}</span>
      <small>deadline ${fmtTime(task.deadline)}${esc(deps)}</small>
    </div>`;
  }).join("");
  if (waiting.length > visible.length) {
    html += `<div class="empty-state">另有 ${waiting.length - visible.length} 个等待任务</div>`;
  }
  container.innerHTML = html;
}

function renderActive(data) {
  const active = data.snapshot.active || {};
  const entries = Object.entries(active);
  $("activeCount").textContent = String(entries.length);
  const container = $("activeList");
  if (!entries.length) {
    container.innerHTML = '<div class="empty-state">当前没有活动会话</div>';
    return;
  }
  const tasks = new Map(data.tasks.map((task) => [task.id, task]));
  entries.sort((a, b) => {
    const ta = tasks.get(a[0])?.seq ?? 0;
    const tb = tasks.get(b[0])?.seq ?? 0;
    return ta - tb;
  });
  container.innerHTML = entries.map(([taskId, nodeId]) => {
    const task = tasks.get(taskId) || {};
    const remaining = task.finish_at === null || task.finish_at === undefined
      ? "—" : Math.max(0, task.finish_at - data.time).toFixed(1);
    return `<div class="active-row">
      <span class="active-route">${esc(taskId)} → ${esc(nodeId)}</span>
      <small>${esc(task.skill ?? "—")} · 剩余 ${remaining}s</small>
    </div>`;
  }).join("");
}

function renderResults(data) {
  const body = $("resultsBody");
  const results = data.results || [];
  if (!results.length) {
    body.innerHTML = '<tr><td colspan="9"><div class="empty-state">暂无终态任务</div></td></tr>';
    return;
  }
  const rows = results.slice(0, 60).map((task) => {
    const status = task.status;
    return `<tr>
      <td><span class="task-id">${esc(task.id)}</span></td>
      <td>${esc(task.skill ?? "—")}</td>
      <td><span class="status-pill ${STATUS_CLASSES[status] || ""}">${esc(STATUS_LABELS[status] || status)}</span></td>
      <td>${esc(task.node ?? "—")}</td>
      <td>${fmtTime(task.arrival)}</td>
      <td>${fmtTime(task.deadline)}</td>
      <td>${fmtTime(task.finished_at)}</td>
      <td>${fmtNumber(task.cost, 2)}</td>
      <td>${esc(task.dispatches)}</td>
    </tr>`;
  }).join("");
  body.innerHTML = rows;
}

function formatAction(action) {
  if (!Array.isArray(action)) return esc(action);
  const op = action[0];
  if (op === "start") return `start ${action[1]} → ${action[2]}`;
  if (op === "found") return `found [${(action[1] || []).join(", ")}]`;
  if (action.length > 1) return `${op} ${action.slice(1).join(" ")}`;
  return op;
}

function renderLogs(data) {
  const logs = (data.logs || []).slice(-120).reverse();
  const container = $("logList");
  if (!logs.length) {
    container.innerHTML = '<div class="empty-state">尚无事件</div>';
    return;
  }
  container.innerHTML = logs.map((log) => {
    const type = log.type || "event";
    const actions = Array.isArray(log.actions) ? log.actions : [];
    const actionHtml = actions.length
      ? actions.map((action) => {
          const op = Array.isArray(action) ? action[0] : "";
          const cls = ["start", "result", "expire", "reject", "cancelled", "found"].includes(op)
            ? `act-${op}` : "";
          return `<span class="act ${cls}">${esc(formatAction(action))}</span>`;
        }).join("")
      : '<span class="act">无动作</span>';
    return `<div class="log-item">
      <div class="log-top">
        <span class="log-time">t = ${fmtTime(log.time)}</span>
        <span class="log-type type-${esc(type)}">${esc(type)}</span>
      </div>
      <div class="log-summary">${esc(log.summary)}</div>
      <div class="log-actions">${actionHtml}</div>
    </div>`;
  }).join("");
}

function renderRoutes(data) {
  const routes = [];
  for (const log of (data.logs || [])) {
    if (!Array.isArray(log.actions)) continue;
    for (const action of log.actions) {
      if (Array.isArray(action) && action[0] === "start") {
        routes.push({ time: log.time, task: action[1], node: action[2] });
      }
    }
  }
  const recent = routes.slice(-10).reverse();
  const container = $("recentRoutes");
  if (!recent.length) {
    container.innerHTML = '<span class="empty-state">尚无派发记录</span>';
    return;
  }
  container.innerHTML = recent.map((route) => `
    <span class="route-chip">
      <small>t=${fmtTime(route.time)}</small>
      <strong>${esc(route.task)}</strong> → ${esc(route.node)}
    </span>
  `).join("");
}

function renderFormOptions(data) {
  const skills = data.skills || [];
  const skillSelect = $("skillSelect");
  const skillSignature = JSON.stringify(skills);
  if (skillSelect.dataset.signature !== skillSignature) {
    const previous = skillSelect.value;
    skillSelect.innerHTML = skills.map((skill) =>
      `<option value="${esc(skill)}">${esc(skill)}</option>`).join("");
    skillSelect.dataset.signature = skillSignature;
    if (skills.includes(previous)) {
      skillSelect.value = previous;
    } else if (skills.includes("math")) {
      skillSelect.value = "math";
    }
  }

  const nodeIds = (data.nodes || []).map((node) => node.id);
  const targetSelect = $("targetSelect");
  const targetSignature = JSON.stringify(nodeIds);
  if (targetSelect.dataset.signature !== targetSignature) {
    const previous = targetSelect.value;
    targetSelect.innerHTML = '<option value="">任意匹配节点</option>' +
      nodeIds.map((id) => `<option value="${esc(id)}">${esc(id)}</option>`).join("");
    targetSelect.dataset.signature = targetSignature;
    if (nodeIds.includes(previous)) targetSelect.value = previous;
  }
}

function renderNodeControls(nodes) {
  const container = $("nodeControls");
  const existing = Array.from(container.querySelectorAll(".node-row"));
  if (existing.length !== nodes.length) {
    container.innerHTML = nodes.map((node) => `
      <div class="node-row" data-id="${esc(node.id)}">
        <div class="node-row-head">
          <div class="node-name"><span class="status-dot"></span><span class="node-id"></span></div>
          <button class="small-btn toggle-node" type="button"></button>
        </div>
        <div class="node-meta node-skills"></div>
        <div class="node-meta node-load"></div>
        <div class="node-control-row">
          <label>容量</label>
          <input class="capacity-input" type="number" min="1" max="64" step="1">
          <button class="small-btn apply-capacity" type="button">应用</button>
        </div>
      </div>
    `).join("");
  }
  for (const node of nodes) {
    const row = Array.from(container.querySelectorAll(".node-row"))
      .find((element) => element.dataset.id === node.id);
    if (!row) continue;
    row.classList.toggle("offline", !node.online);
    row.querySelector(".node-id").textContent = node.id;
    const toggle = row.querySelector(".toggle-node");
    toggle.textContent = node.online ? "下线" : "上线";
    toggle.title = node.online ? "模拟节点故障下线" : "重新注册节点";
    row.querySelector(".node-skills").innerHTML = node.skills.map((skill) =>
      `<span class="skill-tag">${esc(skill)}</span>`).join("");
    row.querySelector(".node-load").textContent =
      `负载 ${node.load}/${node.capacity} · 延时 ${node.delay}s · 费用 ${node.cost}`;
    const input = row.querySelector(".capacity-input");
    if (document.activeElement !== input) {
      input.value = node.capacity;
    }
  }
}

/* ------------------------------------------------------------------
 * SVG 拓扑
 * ------------------------------------------------------------------ */
function renderTopology(data) {
  const svg = $("topology");
  const nodes = (data.nodes || []).slice().sort((a, b) => String(a.id).localeCompare(String(b.id)));
  const active = data.snapshot.active || {};
  if (!nodes.length) {
    svg.setAttribute("viewBox", "0 0 900 300");
    svg.innerHTML = '<text x="450" y="155" text-anchor="middle" fill="#94a3b8" font-size="16">暂无节点</text>';
    return;
  }
  const rows = Math.ceil(nodes.length / 2);
  const height = Math.max(380, 208 + (rows - 1) * 150);
  const switchX = 36;
  const switchW = 215;
  const switchH = 150;
  const switchY = height / 2 - switchH / 2;
  const switchRight = switchX + switchW;
  const switchCenterY = height / 2;
  const cardW = 178;
  const cardH = 120;
  const x0 = 470;
  const y0 = 58;
  const colGap = 205;
  const rowGap = 150;

  const tasksByNode = {};
  for (const [taskId, nodeId] of Object.entries(active)) {
    (tasksByNode[nodeId] ||= []).push(taskId);
  }

  let defs = `
    <defs>
      <linearGradient id="switchGrad" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#0b223d"/>
        <stop offset="55%" stop-color="#10385a"/>
        <stop offset="100%" stop-color="#0d4a67"/>
      </linearGradient>
      <filter id="soft-shadow" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="#0f2742" flood-opacity="0.25"/>
      </filter>
      <filter id="node-shadow" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="4" stdDeviation="6" flood-color="#0f2742" flood-opacity="0.10"/>
      </filter>
    </defs>`;

  let edges = "";
  let cards = "";
  nodes.forEach((node, index) => {
    const col = index % 2;
    const row = Math.floor(index / 2);
    const x = x0 + col * colGap;
    const y = y0 + row * rowGap;
    const nodeCenterY = y + cardH / 2;
    const activeTasks = tasksByNode[node.id] || [];
    const ratio = node.capacity > 0 ? node.load / node.capacity : 1;
    const path = `M ${switchRight} ${switchCenterY} C ${switchRight + 75} ${switchCenterY}, ${x - 75} ${nodeCenterY}, ${x} ${nodeCenterY}`;
    edges += `<path class="edge-base" d="${path}"${node.online ? "" : ' stroke-dasharray="7 6"'} />`;
    if (activeTasks.length) {
      edges += `<path class="edge-active" d="${path}" />`;
      const label = activeTasks.length <= 2
        ? activeTasks.join(", ")
        : `${activeTasks.slice(0, 2).join(", ")} +${activeTasks.length - 2}`;
      const mx = (switchRight + x) / 2;
      const my = (switchCenterY + nodeCenterY) / 2;
      const width = Math.min(138, 26 + label.length * 7.2);
      edges += `
        <g>
          <rect x="${mx - width / 2}" y="${my - 11}" width="${width}" height="22" rx="11"
                fill="#eff6ff" stroke="#93c5fd" />
          <text class="edge-label" x="${mx}" y="${my + 4}" text-anchor="middle" fill="#1d4ed8">${esc(label)}</text>
        </g>`;
    }

    const stroke = !node.online ? "#cbd5e1" : (ratio >= 1 ? "#f59e0b" : (activeTasks.length ? "#60a5fa" : "#bfdbfe"));
    const fill = node.online ? "#ffffff" : "#f8fafc";
    const textColor = node.online ? "#17324f" : "#94a3b8";
    const mutedColor = node.online ? "#647b94" : "#a7b6c7";
    const statusColor = node.online ? "#059669" : "#94a3b8";
    const barColor = ratio >= 1 ? "#ef4444" : (ratio >= 0.75 ? "#f59e0b" : "#3b82f6");
    const barWidth = Math.max(0, Math.min(1, ratio)) * (cardW - 36);
    const skills = (node.skills || []).join(" · ");
    cards += `
      <g class="node-card">
        <rect x="${x}" y="${y}" width="${cardW}" height="${cardH}" rx="14"
              fill="${fill}" stroke="${stroke}" stroke-width="${activeTasks.length ? 2.4 : 1.4}"
              ${node.online ? "" : 'stroke-dasharray="7 5"'} />
        <circle cx="${x + 18}" cy="${y + 22}" r="5" fill="${statusColor}" />
        <text x="${x + 31}" y="${y + 28}" fill="${textColor}" font-size="21" font-weight="750">${esc(node.id)}</text>
        <text x="${x + cardW - 14}" y="${y + 27}" text-anchor="end" fill="${statusColor}" font-size="11">${node.online ? "在线" : "离线"}</text>
        <text x="${x + 18}" y="${y + 50}" fill="${mutedColor}" font-size="12">${esc(skills)}</text>
        <text x="${x + 18}" y="${y + 71}" fill="${mutedColor}" font-size="11.5">负载 ${node.load}/${node.capacity} · 延时 ${node.delay}s</text>
        <text x="${x + 18}" y="${y + 90}" fill="${mutedColor}" font-size="11.5">费用 ${node.cost} / 次${activeTasks.length ? " · 执行中" : ""}</text>
        <rect class="node-load-bar-bg" x="${x + 18}" y="${y + 103}" width="${cardW - 36}" height="5" rx="2.5" />
        <rect class="node-load-bar" x="${x + 18}" y="${y + 103}" width="${barWidth}" height="5" rx="2.5" fill="${barColor}" />
      </g>`;
  });

  const onlineCount = data.snapshot.online.length;
  const waitingCount = data.snapshot.waiting.length;
  const activeCount = Object.keys(active).length;
  const switchBlock = `
    <g class="switch-box">
      <rect x="${switchX}" y="${switchY}" width="${switchW}" height="${switchH}" rx="24" fill="url(#switchGrad)" />
      <circle cx="${switchX + 28}" cy="${switchY + 30}" r="5.5" fill="#34d399" />
      <circle cx="${switchX + 28}" cy="${switchY + 30}" r="10" fill="none" stroke="#34d399" stroke-opacity="0.28" />
      <text x="${switchX + switchW / 2}" y="${switchY + 48}" text-anchor="middle" fill="#f8fbff" font-size="20" font-weight="750">AgentSwitch</text>
      <text x="${switchX + switchW / 2}" y="${switchY + 68}" text-anchor="middle" fill="#a9cde6" font-size="11">应用层任务交换机</text>
      <line x1="${switchX + 34}" y1="${switchY + 83}" x2="${switchX + switchW - 34}" y2="${switchY + 83}"
            stroke="#9fc6e0" stroke-opacity="0.28" />
      <text x="${switchX + switchW / 2}" y="${switchY + 104}" text-anchor="middle" fill="#e6f4ff" font-size="12">在线 ${onlineCount} · 等待 ${waitingCount} · 活动 ${activeCount}</text>
      <text x="${switchX + switchW / 2}" y="${switchY + 125}" text-anchor="middle" fill="#9cc4df" font-size="10.5">策略 ${esc(data.mode)}</text>
    </g>`;

  svg.setAttribute("viewBox", `0 0 900 ${height}`);
  svg.innerHTML = `${defs}${edges}${switchBlock}${cards}`;
}

/* ------------------------------------------------------------------
 * 交互
 * ------------------------------------------------------------------ */
$("requestForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await api("/api/request", {
      skill: $("skillSelect").value,
      deadline: Number($("deadlineInput").value),
      target: $("targetSelect").value || null,
      deps: $("depsInput").value.trim() || null,
    });
    render(data);
    const newTask = data.tasks[data.tasks.length - 1];
    if (newTask) {
      if (newTask.status === "rejected") {
        showToast(`任务 ${newTask.id} 已提交，但无匹配节点，已拒绝`, "error", 3600);
      } else {
        showToast(`任务 ${newTask.id} 已提交并进入交换机`, "success");
      }
    }
    $("depsInput").value = "";
  } catch (error) {
    showToast(error.message, "error", 3600);
  }
});

$("nodeControls").addEventListener("click", async (event) => {
  const row = event.target.closest(".node-row");
  if (!row) return;
  const nodeId = row.dataset.id;
  const node = currentState?.nodes.find((item) => item.id === nodeId);
  if (!node) return;
  try {
    if (event.target.closest(".toggle-node")) {
      const data = await api("/api/node", { id: nodeId, online: !node.online });
      render(data);
      showToast(`节点 ${nodeId} 已${node.online ? "下线" : "上线"}`, "success");
    } else if (event.target.closest(".apply-capacity")) {
      const value = Number(row.querySelector(".capacity-input").value);
      if (!Number.isInteger(value) || value < 1) {
        showToast("容量必须是正整数", "error");
        return;
      }
      const data = await api("/api/node", { id: nodeId, capacity: value });
      render(data);
      showToast(`节点 ${nodeId} 容量更新为 ${value}`, "success");
    }
  } catch (error) {
    showToast(error.message, "error", 3600);
  }
});

$("autoToggle").addEventListener("click", async () => {
  if (!currentState) return;
  try {
    render(await api("/api/clock", { auto: !currentState.auto }));
  } catch (error) {
    showToast(error.message, "error");
  }
});

$("speedSelect").addEventListener("change", async (event) => {
  try {
    render(await api("/api/clock", { speed: Number(event.target.value) }));
  } catch (error) {
    showToast(error.message, "error");
  }
});

$("modeSelect").addEventListener("change", async (event) => {
  try {
    render(await api("/api/mode", { mode: event.target.value }));
  } catch (error) {
    showToast(error.message, "error");
  }
});

$("advanceBtn").addEventListener("click", async () => {
  try {
    render(await api("/api/clock", { advance: 1 }));
  } catch (error) {
    showToast(error.message, "error");
  }
});

$("resetBtn").addEventListener("click", async () => {
  try {
    render(await api("/api/reset", {}));
    showToast("操作台已重置", "success");
  } catch (error) {
    showToast(error.message, "error");
  }
});

/* ------------------------------------------------------------------
 * 定时拉取
 * ------------------------------------------------------------------ */
async function poll() {
  try {
    const response = await fetch("/api/state", { cache: "no-store" });
    if (!response.ok) throw new Error("状态读取失败");
    render(await response.json());
    fetchFailed = false;
  } catch (error) {
    if (!fetchFailed) {
      showToast("无法连接操作台服务器，请确认 python frontend/server.py 正在运行", "error", 5000);
      fetchFailed = true;
    }
  }
  setTimeout(poll, 350);
}

poll();
