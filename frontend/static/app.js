const $ = (sel) => document.querySelector(sel);

let autoTimer = null;
let lastState = { nodes: [], active: [], waiting: [], log: [], stats: {}, time: 0, pending: 0 };

async function api(path, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const res = await fetch(path, options);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function fmtAction(action) {
  const op = action[0];
  if (op === "start") return `start ${action[1]} → ${action[2]}`;
  if (op === "found") return `found [${(action[1] || []).join(", ")}]`;
  if (action.length > 1) return `${op} ${action[1]}`;
  return op;
}

function renderStats(stats) {
  const chips = [
    ["请求数", stats.requests, ""],
    ["按时交付", stats.done, "ok"],
    ["按时率", (stats.ontime_rate * 100).toFixed(0) + "%", stats.ontime_rate > 0.9 ? "ok" : "warn"],
    ["超时", stats.expired, stats.expired ? "warn" : ""],
    ["拒绝", stats.rejected, stats.rejected ? "bad" : ""],
    ["单位成功成本", stats.done ? stats.cost_per_success.toFixed(2) : "无数据", ""]
  ];
  $("#stats").innerHTML = chips
    .map(([label, value, cls]) => `<div class="stat"><span>${label}</span><b class="${cls}">${value}</b></div>`)
    .join("");
}

function renderTopology(state) {
  const svg = $("#topo");
  const nodes = state.nodes;
  const rows = Math.max(1, Math.ceil(nodes.length / 2));
  const H = Math.max(286, 30 + rows * 54);
  const W = 900;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

  const midY = H / 2;
  const swX = 240, swW = 160, swH = 92, swY = midY - swH / 2;
  const parts = [];

  const busyNodes = state.active.length;
  parts.push(`<rect x="14" y="${midY - 34}" width="128" height="68" rx="10" fill="#1d2b3a" stroke="#2a3b4d"/>`);
  parts.push(`<text x="78" y="${midY - 8}" fill="#e6edf3" font-size="13" text-anchor="middle">请求方 / 操作台</text>`);
  parts.push(`<text x="78" y="${midY + 12}" fill="#93a4b5" font-size="11" text-anchor="middle">发出任务 · 查看结果</text>`);

  parts.push(`<rect x="${swX}" y="${swY}" width="${swW}" height="${swH}" rx="12" fill="#17324a" stroke="#2f7db8"/>`);
  parts.push(`<text x="${swX + swW / 2}" y="${swY + 30}" fill="#e6edf3" font-size="14" text-anchor="middle">Switch 交换机</text>`);
  parts.push(`<text x="${swX + swW / 2}" y="${swY + 50}" fill="#93a4b5" font-size="11" text-anchor="middle">注册表 · 等待队列 · 选路</text>`);
  parts.push(`<text x="${swX + swW / 2}" y="${swY + 72}" fill="#9ad8ff" font-size="11" text-anchor="middle">队列 ${state.waiting.length} · 在跑 ${busyNodes}</text>`);

  const linkCls = busyNodes ? "flow" : "";
  parts.push(`<line x1="142" y1="${midY}" x2="${swX}" y2="${midY}" stroke="#2f7db8" stroke-width="2" class="${linkCls}"/>`);

  const colX = [500, 700];
  const nodeW = 184, nodeH = 38;
  const positions = [];

  nodes.forEach((node, i) => {
    positions.push({ node, x: colX[i % 2], y: 16 + Math.floor(i / 2) * 54 });
  });

  positions.forEach(({ node, x, y }) => {
    const tasks = state.active.filter((a) => a.node === node.id).map((a) => a.id);
    const load = node.capacity ? node.busy / node.capacity : 0;
    const stroke = !node.online ? "#4a5568" : load >= 1 ? "#ffb84d" : "#45d09e";
    const dash = node.online ? "" : ' stroke-dasharray="4 4"';
    const opacity = node.online ? 1 : 0.55;
    parts.push(`<line x1="${swX + swW}" y1="${swY + swH / 2}" x2="${x}" y2="${y + nodeH / 2}"
      stroke="${stroke}" stroke-width="${tasks.length ? 2.5 : 1.2}" opacity="${node.online ? (tasks.length ? 0.95 : 0.35) : 0.2}"
      ${tasks.length ? 'class="flow"' : ""}/>`);
    parts.push(`<rect x="${x}" y="${y}" width="${nodeW}" height="${nodeH}" rx="8" fill="#1d2b3a" stroke="${stroke}"${dash} opacity="${opacity}"/>`);
    parts.push(`<rect x="${x + 1}" y="${y + 1}" width="${Math.max(0, (nodeW - 2) * load)}" height="${nodeH - 2}" rx="7" fill="${stroke}" opacity="0.13"/>`);
    parts.push(`<text x="${x + 10}" y="${y + 16}" fill="#e6edf3" font-size="12">${esc(node.id)}</text>`);
    parts.push(`<text x="${x + 10}" y="${y + 30}" fill="#93a4b5" font-size="10">${esc(node.skills.join("/"))} · ${node.busy}/${node.capacity} · d${node.delay} c${node.cost}</text>`);
    if (tasks.length) {
      parts.push(`<text x="${x + nodeW - 10}" y="${y + 24}" fill="#9ad8ff" font-size="11" text-anchor="end">${esc(tasks.join(" "))}</text>`);
    }
  });

  svg.innerHTML = parts.join("");
}

function renderLists(state) {
  const active = state.active;
  $("#active-count").textContent = active.length;
  $("#active-list").innerHTML = active.length
    ? active.map((a) => `<li><span>${esc(a.id)}</span><span class="muted">${esc(a.node)} · 截止 ${a.deadline.toFixed(1)}s</span></li>`).join("")
    : `<li class="empty">没有正在执行的任务</li>`;

  $("#queue-count").textContent = state.waiting.length;
  $("#queue-list").innerHTML = state.waiting.length
    ? state.waiting.map((w, i) => `<li><span>${i + 1}. ${esc(w.id)}</span><span class="muted">${esc(w.skill)} · 截止 ${w.deadline.toFixed(1)}s</span></li>`).join("")
    : `<li class="empty">等待队列为空</li>`;

  const select = $("#req-target");
  const keep = select.value;
  select.innerHTML = `<option value="">不限（按能力选路）</option>` +
    state.nodes.filter((n) => n.online)
      .map((n) => `<option value="${esc(n.id)}">${esc(n.id)}（${esc(n.skills.join("/"))}）</option>`).join("");
  select.value = keep;

  $("#node-list").innerHTML = state.nodes.length
    ? state.nodes.map((n) => `<div class="node-row">
        <span>${esc(n.id)} <span class="meta">${n.online ? `${n.busy}/${n.capacity}` : "离线"}</span></span>
        <button data-node="${esc(n.id)}" data-op="${n.online ? "offline" : "online"}">${n.online ? "下线" : "上线"}</button>
      </div>`).join("")
    : `<div class="node-row"><span class="meta">尚无节点，先注册一个</span></div>`;
}

function renderLog(state) {
  $("#log-body").innerHTML = state.log.map((entry) => {
    const actions = entry.actions.length
      ? entry.actions.map((a) => {
          const terminal = ["result", "expire", "reject", "cancelled"].includes(a[0]);
          return `<code class="${terminal ? "term" : ""}">${esc(fmtAction(a))}</code>`;
        }).join("")
      : `<span class="muted">—</span>`;
    return `<tr><td class="time">${entry.time.toFixed(1)}s</td>
      <td>${esc(entry.detail)}</td><td class="actions">${actions}</td></tr>`;
  }).join("") || `<tr><td colspan="3" class="muted">暂无事件</td></tr>`;
}

function render(state) {
  lastState = state;
  $("#clock").textContent = state.time.toFixed(1) + " s";
  $("#pending").textContent = state.pending;
  renderStats(state.stats);
  renderTopology(state);
  renderLists(state);
  renderLog(state);
}

async function refresh() {
  try {
    render(await api("/api/state"));
  } catch (err) {
    console.error(err);
  }
}

async function act(body) {
  try {
    render(await api("/api/action", body));
  } catch (err) {
    alert(String(err));
  }
}

$("#btn-request").onclick = () => act({
  op: "request",
  skill: $("#req-skill").value,
  duration: Number($("#req-duration").value) || 1,
  target: $("#req-target").value,
  deps: $("#req-deps").value
});

$("#btn-register").onclick = () => act({
  op: "register",
  id: $("#node-id").value,
  skills: $("#node-skills").value,
  capacity: Number($("#node-capacity").value) || 1,
  delay: Number($("#node-delay").value) || 1,
  cost: Number($("#node-cost").value) || 1
});

$("#btn-next").onclick = () => act({ op: "next" });
$("#btn-advance").onclick = () => act({ op: "advance", seconds: 5 });
$("#btn-reset").onclick = () => { stopAuto(); act({ op: "reset" }); };

$("#node-list").addEventListener("click", (event) => {
  const btn = event.target.closest("button[data-node]");
  if (!btn) return;
  const id = btn.dataset.node;
  if (btn.dataset.op === "offline") {
    act({ op: "offline", id });
  } else {
    const node = lastState.nodes.find((n) => n.id === id) || {};
    act({
      op: "register", id,
      skills: (node.skills || ["math"]).join(","),
      capacity: node.capacity || 1,
      delay: node.delay || 2,
      cost: node.cost || 2
    });
  }
});

function stopAuto() {
  if (autoTimer) {
    clearInterval(autoTimer);
    autoTimer = null;
    $("#btn-auto").classList.remove("on");
    $("#btn-auto").textContent = "自动运行";
  }
}

$("#btn-auto").onclick = () => {
  if (autoTimer) return stopAuto();
  $("#btn-auto").classList.add("on");
  $("#btn-auto").textContent = "暂停";
  autoTimer = setInterval(async () => {
    const state = await api("/api/action", { op: "next" });
    render(state);
    if (!state.pending) stopAuto();
  }, 450);
};

refresh();
setInterval(() => { if (!autoTimer) refresh(); }, 1500);