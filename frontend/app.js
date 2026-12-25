const STATUS_LABEL = {
  waiting: "等待",
  active: "执行中",
  delivered: "按时完成",
  rejected: "拒绝",
  expired: "超时",
  cancelled: "取消",
};
const TERMINAL_STATUSES = new Set(["delivered", "rejected", "expired", "cancelled"]);
const ESCAPE_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

let state = null;
let taskMap = new Map();
let autoRun = false;
let busy = false;
let toastTimer = null;
let actionQueue = Promise.resolve();

const $ = (id) => document.getElementById(id);

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ESCAPE_MAP[character]);
}

function fmtTime(value) {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(1) : "—";
}

function statusLabel(status) {
  return STATUS_LABEL[status] || status || "—";
}

async function api(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    data = null;
  }
  if (!response.ok) {
    throw new Error((data && data.error) || `请求失败（${response.status}）`);
  }
  return data;
}

async function refresh() {
  const response = await fetch("/api/state", { cache: "no-store" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "读取状态失败");
  render(data);
}

function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("show"), 2800);
}

function setAuto(value) {
  autoRun = Boolean(value);
  const button = $("autoBtn");
  button.textContent = autoRun ? "暂停自动" : "自动运行";
  button.classList.toggle("active", autoRun);
}

function runAction(action, message) {
  const task = async () => {
    try {
      const next = await action();
      if (next) render(next);
      if (message) toast(typeof message === "function" ? message(next) : message);
    } catch (error) {
      toast(error.message || String(error));
      console.error(error);
    }
  };
  actionQueue = actionQueue.then(task, task);
  return actionQueue;
}

function render(next) {
  state = next;
  taskMap = new Map((state.tasks || []).map((task) => [task.id, task]));
  renderClock();
  renderFormOptions();
  renderTopology();
  renderNodes();
  renderWaiting();
  renderActive();
  renderResults();
  renderEvents();
}

function renderClock() {
  $("clock").textContent = fmtTime(state.now);
  let detail = "没有待处理事件";
  if (state.pending_count > 0) {
    detail = `待处理 ${state.pending_count} 个事件`;
    if (state.next_event_time !== null && state.next_event_time !== undefined) {
      detail += ` · 下一事件 ${fmtTime(state.next_event_time)}s`;
    }
  }
  $("clockDetail").textContent = detail;
}

function renderFormOptions() {
  const nodes = state.nodes || [];
  const skills = Array.from(
    new Set(nodes.flatMap((node) => node.skills || []))
  ).sort();

  const skillSelect = $("reqSkill");
  const skillValue = skillSelect.value;
  skillSelect.innerHTML = skills
    .map((skill) => `<option value="${esc(skill)}">${esc(skill)}</option>`)
    .join("");
  if (skills.includes(skillValue)) {
    skillSelect.value = skillValue;
  } else if (skills.includes("math")) {
    skillSelect.value = "math";
  } else if (skills.length > 0) {
    skillSelect.value = skills[0];
  }

  const targetSelect = $("reqTarget");
  const targetValue = targetSelect.value;
  targetSelect.innerHTML = [
    '<option value="">任意节点</option>',
    ...nodes.map(
      (node) =>
        `<option value="${esc(node.id)}">${esc(node.id)}${node.online ? "" : "（离线）"}</option>`
    ),
  ].join("");
  if (Array.from(targetSelect.options).some((option) => option.value === targetValue)) {
    targetSelect.value = targetValue;
  }

  if (state.last_found === null || state.last_found === undefined) {
    $("discoverInfo").textContent = "尚未查询";
  } else if (state.last_found.length === 0) {
    $("discoverInfo").textContent = "无匹配节点（含忙节点）";
  } else {
    $("discoverInfo").textContent = state.last_found.join("、");
  }

  $("lastRequest").textContent = state.last_request_id
    ? `最近请求：${state.last_request_id}`
    : "";
}

function renderTopology() {
  const nodes = state.nodes || [];
  const width = 640;
  const height = 360;
  const centerX = 320;
  const centerY = 180;
  const radiusX = 238;
  const radiusY = 126;
  const nodeWidth = 124;
  const nodeHeight = 64;
  const routeNode = state.last_route ? state.last_route.node : null;
  const waitingCount = (state.snapshot.waiting || []).length;
  const activeCount = Object.keys(state.snapshot.active || {}).length;

  if (nodes.length === 0) {
    $("topology").innerHTML = '<div class="empty">暂无节点</div>';
    return;
  }

  const positions = nodes.map((node, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / nodes.length;
    return {
      node,
      x: centerX + radiusX * Math.cos(angle),
      y: centerY + radiusY * Math.sin(angle),
    };
  });

  const parts = [];
  parts.push(
    `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="AgentSwitch 节点拓扑">`
  );

  positions.forEach(({ node, x, y }) => {
    let linkClass = "link";
    if (!node.online) {
      linkClass += " link-offline";
    } else if (node.id === routeNode) {
      linkClass += " link-route";
    } else if (node.busy > 0) {
      linkClass += " link-busy";
    }
    parts.push(
      `<line x1="${centerX}" y1="${centerY}" x2="${x}" y2="${y}" class="${linkClass}" />`
    );
  });

  parts.push(
    `<rect class="switch-box" x="${centerX - 76}" y="${centerY - 36}" width="152" height="72" rx="18" />`,
    `<text class="switch-title" x="${centerX}" y="${centerY - 5}" text-anchor="middle">AgentSwitch</text>`,
    `<text class="switch-meta" x="${centerX}" y="${centerY + 18}" text-anchor="middle">${waitingCount} 等待 · ${activeCount} 活动</text>`
  );

  positions.forEach(({ node, x, y }) => {
    let boxClass = "node-box";
    if (!node.online) {
      boxClass += " node-offline";
    } else if (node.id === routeNode) {
      boxClass += " node-route";
    } else if (node.busy > 0) {
      boxClass += " node-busy";
    } else {
      boxClass += " node-online";
    }
    const skills = (node.skills || []).join("/");
    parts.push(
      `<g class="${node.online ? "" : "node-group-offline"}">`,
      `<rect class="${boxClass}" x="${x - nodeWidth / 2}" y="${y - nodeHeight / 2}" width="${nodeWidth}" height="${nodeHeight}" rx="16" />`,
      `<text class="node-text" x="${x}" y="${y - 7}" text-anchor="middle">${esc(node.id)}</text>`,
      `<text class="node-meta" x="${x}" y="${y + 15}" text-anchor="middle">${esc(skills)} · ${node.busy}/${node.capacity}</text>`,
      `</g>`
    );
  });
  parts.push("</svg>");
  $("topology").innerHTML = parts.join("");

  const route = state.last_route;
  if (route) {
    const task = taskMap.get(route.task);
    const badge = task
      ? `<span class="badge ${esc(task.status)}">${esc(statusLabel(task.status))}</span>`
      : "";
    const target = route.target ? esc(route.target) : "任意";
    $("routeInfo").innerHTML = `<strong>最近派发</strong>：<span class="mono">${esc(route.task)}</span> <span class="route-meta">· ${esc(route.skill)} · ${esc(route.mode)} · 目标 ${target}</span> → <span class="route-node">${esc(route.node)}</span> ${badge}`;
  } else {
    $("routeInfo").textContent = "尚未派发任务。发起请求后在此显示路径。";
  }
}

function renderNodes() {
  const nodes = state.nodes || [];
  const onlineCount = nodes.filter((node) => node.online).length;
  $("nodeSummary").textContent = `在线 ${onlineCount} / ${nodes.length}`;

  if (nodes.length === 0) {
    $("nodes").innerHTML = '<div class="empty">暂无节点</div>';
    return;
  }

  $("nodes").innerHTML = nodes
    .map((node) => {
      const ratio = node.capacity > 0 ? node.busy / node.capacity : 0;
      const width = Math.min(100, ratio * 100);
      const over = node.busy > node.capacity ? " over" : "";
      const offlineClass = node.online ? "" : " offline";
      const statusClass = node.online ? "" : " offline";
      const skills = (node.skills || [])
        .map((skill) => `<span class="chip">${esc(skill)}</span>`)
        .join("");
      const minusDisabled = node.capacity <= 1 ? " disabled" : "";
      const plusDisabled = node.capacity >= 8 ? " disabled" : "";
      const toggleLabel = node.online ? "下线" : "上线";
      const toggleTarget = node.online ? "false" : "true";
      return `
        <div class="node-card${offlineClass}">
          <div class="node-top">
            <span class="node-id">${esc(node.id)}</span>
            <span class="node-status${statusClass}">${node.online ? "在线" : "离线"}</span>
          </div>
          <div class="skills">${skills || '<span class="muted">无技能</span>'}</div>
          <div class="load-row">
            <span>并发占用</span>
            <span>${node.busy} / ${node.capacity}</span>
          </div>
          <div class="load-track"><div class="load-fill${over}" style="width:${width}%"></div></div>
          <div class="node-meta">
            <span>delay ${esc(node.delay)}s</span>
            <span>cost ${esc(node.cost)}</span>
          </div>
          <div class="node-actions">
            <button type="button" class="btn small" data-node-action="toggle" data-node="${esc(node.id)}" data-online="${toggleTarget}">${toggleLabel}</button>
            <span class="cap-control">
              <span>容量</span>
              <button type="button" class="btn tiny" data-node-action="capacity" data-node="${esc(node.id)}" data-capacity="${node.capacity - 1}"${minusDisabled}>−</button>
              <span class="cap-value">${node.capacity}</span>
              <button type="button" class="btn tiny" data-node-action="capacity" data-node="${esc(node.id)}" data-capacity="${node.capacity + 1}"${plusDisabled}>＋</button>
            </span>
          </div>
        </div>
      `;
    })
    .join("");
}

function taskRow(taskId, kind) {
  const task = taskMap.get(taskId) || { id: taskId };
  const status = kind === "active" ? "active" : "waiting";
  const meta = [];
  if (kind === "active" && task.node) {
    meta.push(`节点 <span class="task-assigned">${esc(task.node)}</span>`);
  }
  if (task.skill) meta.push(`技能 ${esc(task.skill)}`);
  if (task.deadline !== undefined && task.deadline !== null) {
    meta.push(`截止 ${fmtTime(task.deadline)}s`);
  }
  if (kind === "waiting") {
    meta.push(`目标 ${task.target ? esc(task.target) : "任意"}`);
  }
  if (task.mode) meta.push(`策略 ${esc(task.mode)}`);
  if (kind === "waiting" && task.deps && task.deps.length > 0) {
    meta.push(`前驱 ${esc(task.deps.join(", "))}`);
  }
  return `
    <div class="task-row${kind === "active" ? " active-row" : ""}">
      <div class="task-main">
        <div class="task-title">
          <span class="task-id">${esc(task.id || taskId)}</span>
          <span class="badge ${status}">${statusLabel(status)}</span>
        </div>
        <div class="task-meta">${meta.join(" · ")}</div>
      </div>
      <div class="task-actions">
        <button type="button" class="btn tiny danger" data-cancel="${esc(taskId)}">取消</button>
      </div>
    </div>
  `;
}

function renderWaiting() {
  const waiting = state.snapshot.waiting || [];
  $("waitingCount").textContent = String(waiting.length);
  $("waitingList").innerHTML = waiting.length
    ? waiting.map((taskId) => taskRow(taskId, "waiting")).join("")
    : '<div class="empty">当前没有等待任务</div>';
}

function renderActive() {
  const activeEntries = Object.entries(state.snapshot.active || {});
  $("activeCount").textContent = String(activeEntries.length);
  $("activeList").innerHTML = activeEntries.length
    ? activeEntries.map(([taskId]) => taskRow(taskId, "active")).join("")
    : '<div class="empty">当前没有活动任务</div>';
  const waitingCount = (state.snapshot.waiting || []).length;
  $("taskSummary").textContent = `等待 ${waitingCount} · 活动 ${activeEntries.length}`;
}

function renderResults() {
  const terminal = (state.tasks || [])
    .filter((task) => TERMINAL_STATUSES.has(task.status))
    .sort(
      (left, right) =>
        (right.finished_at ?? right.arrival ?? 0) -
        (left.finished_at ?? left.arrival ?? 0)
    )
    .slice(0, 60);
  $("resultSummary").textContent = `共 ${terminal.length} 条`;
  $("resultEmpty").style.display = terminal.length ? "none" : "block";
  $("resultRows").innerHTML = terminal
    .map(
      (task) => `
        <tr>
          <td>${esc(task.id)}</td>
          <td>${esc(task.skill || "—")}</td>
          <td><span class="badge ${esc(task.status)}">${esc(statusLabel(task.status))}</span></td>
          <td>${esc(task.node || "—")}</td>
          <td>${esc(task.mode || "—")}</td>
          <td>${fmtTime(task.finished_at)}</td>
          <td>${fmtTime(task.deadline)}</td>
        </tr>
      `
    )
    .join("");
}

function describeEvent(event) {
  if (!event) return "";
  switch (event.type) {
    case "register": {
      const agent = event.agent || {};
      return `agent=${agent.id} skills=[${(agent.skills || []).join(", ")}] capacity=${agent.capacity} delay=${agent.delay} cost=${agent.cost}`;
    }
    case "offline":
      return `id=${event.id}`;
    case "discover":
      return `skill=${event.skill}${event.target ? ` target=${event.target}` : ""}`;
    case "request": {
      const task = event.task || {};
      return `task=${task.id} skill=${task.skill} deadline=${fmtTime(task.deadline)} deps=[${(task.deps || []).join(", ")}] target=${task.target || "任意"} mode=${event.mode}`;
    }
    case "done":
      return `id=${event.id} agent=${event.agent}`;
    case "cancel":
      return `id=${event.id}`;
    case "tick":
      return `id=${event.id || "-"}`;
    default:
      return "";
  }
}

function renderEvents() {
  const events = (state.events || []).slice(-80).reverse();
  $("eventSummary").textContent = `最近 ${events.length} 条`;
  $("eventRows").innerHTML = events
    .map((entry) => {
      const event = entry.event || {};
      const type = String(event.type || "event").replace(/[^a-z_]/gi, "");
      const actions = JSON.stringify(entry.actions ?? []);
      const raw = JSON.stringify(event, null, 2);
      return `
        <tr>
          <td class="mono">${fmtTime(entry.time)}</td>
          <td>
            <details class="event-details">
              <summary><span class="event-chip ${esc(type)}">${esc(type)}</span>${esc(describeEvent(event))}</summary>
              <pre>${esc(raw)}</pre>
            </details>
          </td>
          <td class="mono">${esc(actions)}</td>
        </tr>
      `;
    })
    .join("");
}

function init() {
  $("advanceBtn").addEventListener("click", () => {
    runAction(() => api("/api/advance", { seconds: 1 }));
  });

  $("nextBtn").addEventListener("click", () => {
    runAction(() => api("/api/advance", { next: true }));
  });

  $("autoBtn").addEventListener("click", () => {
    setAuto(!autoRun);
  });

  $("resetBtn").addEventListener("click", () => {
    setAuto(false);
    runAction(() => api("/api/reset", {}), "已重置为初始 4 个节点");
  });

  $("requestForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const skill = $("reqSkill").value;
    const mode = $("reqMode").value;
    const allowance = Number($("reqAllowance").value);
    const target = $("reqTarget").value || null;
    const depsText = $("reqDeps").value.trim();
    const deps = depsText
      ? depsText.split(/[,，\s]+/).filter(Boolean)
      : [];
    runAction(
      () => api("/api/request", { skill, allowance, mode, target, deps }),
      (next) => `已发起 ${next.last_request_id || "任务"}（${skill}）`
    );
  });

  $("discoverBtn").addEventListener("click", () => {
    const skill = $("reqSkill").value;
    const target = $("reqTarget").value || null;
    runAction(
      () => api("/api/discover", { skill, target }),
      (next) => {
        const found = next.last_found || [];
        return found.length
          ? `匹配节点：${found.join("、")}`
          : "没有匹配节点（含忙节点）";
      }
    );
  });

  $("nodes").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-node-action]");
    if (!button) return;
    const nodeId = button.dataset.node;
    if (button.dataset.nodeAction === "toggle") {
      const online = button.dataset.online === "true";
      runAction(
        () => api("/api/node", { id: nodeId, online }),
        `节点 ${nodeId} 已${online ? "上线" : "下线"}`
      );
    } else if (button.dataset.nodeAction === "capacity") {
      const capacity = Number(button.dataset.capacity);
      runAction(
        () => api("/api/node", { id: nodeId, capacity }),
        `节点 ${nodeId} 容量改为 ${capacity}`
      );
    }
  });

  document.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-cancel]");
    if (!button) return;
    const taskId = button.dataset.cancel;
    runAction(
      () => api("/api/cancel", { id: taskId }),
      `已请求取消 ${taskId}`
    );
  });

  refresh().catch((error) => {
    toast(error.message || String(error));
    console.error(error);
  });
}

window.setInterval(() => {
  if (!autoRun || busy) return;
  busy = true;
  runAction(() => api("/api/advance", { seconds: 1 }))
    .catch((error) => {
      setAuto(false);
      toast(error.message || String(error));
      console.error(error);
    })
    .finally(() => {
      busy = false;
    });
}, 700);

init();
