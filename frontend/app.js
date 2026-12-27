/* AgentSwitch 操作台前端：只渲染后端真实 Switch 的 snapshot 与动作日志。 */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const ui = {
    data: null, taskIdTouched: false, sending: false, hovered: null, connected: true,
    toastTimer: null, sourceSignature: "",
  };

  const STATUS = {
    success: "按时交付", expired: "超时", cancelled: "已撤销", rejected: "无路由",
    active: "执行中", queued: "已改派", pending: "等待中",
  };

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[ch]));
  }

  function fixed(value, digits = 1) {
    return Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : "--";
  }

  function integer(value) {
    return Number(value).toLocaleString("zh-CN");
  }

  function toast(message, isError = false) {
    const box = $("toast");
    window.clearTimeout(ui.toastTimer);
    box.textContent = message;
    box.className = "toast show" + (isError ? " error" : "");
    ui.toastTimer = window.setTimeout(() => { box.className = "toast"; }, 3200);
  }

  function setFormMessage(message, tone = "") {
    const box = $("formMessage");
    box.textContent = message;
    box.className = "form-message" + (tone ? " " + tone : "");
  }

  async function post(path, payload) {
    let response;
    try {
      response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
    } catch (error) {
      throw new Error("无法连接本地操作台，请确认服务仍在运行。");
    }
    let body;
    try { body = await response.json(); } catch (error) { throw new Error("操作台返回了无法解析的响应。"); }
    if (!response.ok || !body.ok) throw new Error(body.error || "操作未完成");
    if (body.state) render(body.state);
    return body;
  }

  // ---------- 渲染指标与表单元数据 ----------

  function render(state) {
    ui.data = state;
    $("clock").textContent = fixed(state.clock, 1);
    $("runDot").classList.toggle("paused", !state.running);
    $("runLabel").textContent = state.running ? "实时仿真" : "时钟已暂停";
    $("playBtn").textContent = state.running ? "暂停" : "继续";
    if ($("modeSelect").value !== state.mode) $("modeSelect").value = state.mode;
    document.querySelectorAll(".speed-group button").forEach((button) => {
      button.classList.toggle("active", Math.abs(Number(button.dataset.speed) - state.speed) < 0.01);
    });

    const m = state.metrics;
    const occupied = state.nodes.reduce((sum, node) => sum + node.busy, 0);
    const capacity = state.nodes.reduce((sum, node) => sum + node.capacity, 0);
    $("mTotal").textContent = integer(m.total);
    $("mTotalFoot").textContent = m.total ? `${m.success} 项已交付 · ${m.active} 项执行中` : "等待提交第一项任务";
    $("mRate").textContent = fixed(m.successRate, 1);
    $("mRateFoot").textContent = `${m.success} / ${m.total} 项在截止前交付`;
    $("mActive").textContent = integer(m.active);
    $("mActiveFoot").textContent = `占用 ${occupied} / ${capacity} 个并发位`;
    $("mWaiting").textContent = integer(m.waiting);
    $("mCost").textContent = Number.isInteger(state.metrics.totalCost) ? integer(m.totalCost) : fixed(m.totalCost, 1);
    $("mCostFoot").textContent = `${m.dispatches} 次派发 · 重试同样计费`;
    $("hubActive").textContent = m.active;
    $("hubWaiting").textContent = m.waiting;

    renderControls(state);
    renderTopology(state);
    renderQueue(state);
    renderResults(state);
    renderLog(state);
    renderLatestRoute(state);
    updateDeadlinePreview();
  }

  function renderControls(state) {
    const target = $("target");
    const previous = target.value;
    const signature = state.nodes.map((n) => `${n.id}:${n.online ? 1 : 0}`).join("|");
    if (signature !== ui.sourceSignature) {
      ui.sourceSignature = signature;
      target.innerHTML = '<option value="">任意匹配</option>' + state.nodes.map((node) =>
        `<option value="${esc(node.id)}">${esc(node.id)} · ${esc(node.skills.join(" / "))}${node.online ? "" : " · 离线"}</option>`
      ).join("");
      if ([...target.options].some((option) => option.value === previous)) target.value = previous;
    }
    const skillList = $("skillOptions");
    const skills = [...new Set(state.nodes.flatMap((node) => node.skills))];
    const oldSkills = [...skillList.options].map((option) => option.value).join("|");
    if (skills.join("|") !== oldSkills) {
      skillList.innerHTML = skills.map((skill) => `<option value="${esc(skill)}"></option>`).join("");
    }
    if (!ui.taskIdTouched) $("taskId").value = state.nextTask;
  }

  function renderNode(node, index) {
    const percent = Math.max(0, Math.min(100, 100 * node.busy / Math.max(1, node.capacity)));
    const css = ["node-card", `slot-${index}`];
    if (!node.online) css.push("is-offline");
    else if (node.busy > 0) css.push("is-active");
    const status = !node.online ? "离线" : node.busy > 0 ? "执行中" : "空闲";
    let tasks;
    if (!node.online) tasks = "节点已下线，原任务重新入队";
    else if (node.busy > 0) tasks = `正在执行 <b>${esc(node.tasks.join(" · "))}</b>`;
    else tasks = "空闲，可接单";
    return `
      <article class="${css.join(" ")}" data-node="${esc(node.id)}">
        <div class="node-top">
          <div class="node-identity">
            <span class="node-id">${esc(node.id)}</span>
            <span class="node-state-dot"></span>
            <span class="node-state-text">${status}</span>
          </div>
          <button class="node-toggle" type="button" data-node-toggle="${esc(node.id)}" data-online="${node.online ? "false" : "true"}">${node.online ? "下线" : "恢复上线"}</button>
        </div>
        <div class="node-skills">${node.skills.map((skill) => `<span class="skill-chip">${esc(skill)}</span>`).join("")}</div>
        <div class="node-load-row"><span>并发位占用</span><b>${node.busy} / ${node.capacity}</b></div>
        <div class="load-bar${percent >= 100 ? " high" : ""}"><i style="width:${percent}%"></i></div>
        <div class="node-meta"><span>执行耗时 <b>${fixed(node.delay, 0)}s</b></span><span>单次费用 <b>${fixed(node.cost, 0)}</b></span></div>
        <div class="node-tasks">${tasks}</div>
      </article>`;
  }

  function renderTopology(state) {
    $("nodeLayer").innerHTML = state.nodes.map(renderNode).join("");
    $("hubMode").textContent = state.mode;
    drawEdges(state);
  }

  function drawEdges(state) {
    const topology = $("topology");
    const svg = $("links");
    const width = topology.clientWidth;
    const height = topology.clientHeight;
    if (!width || !height) return;
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    const hub = $("switchHub");
    const hx = hub.offsetLeft + hub.offsetWidth / 2;
    const hy = hub.offsetTop + hub.offsetHeight / 2;
    const latest = state.routes.length ? state.routes[state.routes.length - 1] : null;
    const activeNodes = new Set(Object.values(state.snapshot.active));
    const paths = state.nodes.map((node) => {
      const element = $("nodeLayer").querySelector(`[data-node="${CSS.escape(node.id)}"]`);
      if (!element) return "";
      const nx = element.offsetLeft + element.offsetWidth / 2;
      const ny = element.offsetTop + element.offsetHeight / 2;
      const dx = nx - hx;
      const dy = ny - hy;
      const d = `M ${hx.toFixed(1)} ${hy.toFixed(1)} C ${(hx + dx * 0.44).toFixed(1)} ${hy.toFixed(1)}, ${(nx - dx * 0.32).toFixed(1)} ${ny.toFixed(1)}, ${nx.toFixed(1)} ${ny.toFixed(1)}`;
      const classes = ["edge"];
      classes.push(node.online ? "online" : "offline");
      if (node.online && activeNodes.has(node.id)) classes.push("active");
      if (node.online && latest && latest.node === node.id && activeNodes.has(node.id)) classes.push("latest");
      if (ui.hovered === node.id) classes.push("hover");
      return `<path class="${classes.join(" ")}" d="${d}" data-edge="${esc(node.id)}"></path>`;
    });
    svg.innerHTML = paths.join("");
  }

  function renderLatestRoute(state) {
    const holder = $("latestRoute");
    if (!state.routes.length) {
      holder.textContent = "尚无派发，提交一项任务开始交换。";
      return;
    }
    const route = state.routes[state.routes.length - 1];
    const task = state.tasks.find((item) => item.id === route.task);
    holder.innerHTML = `<b>${esc(route.task)}</b>（第 ${esc(task ? task.attempts : route.attempt)} 次派发）<span class="arrow">请求方 → Switch →</span><span class="route-node">${esc(route.node)}</span><span class="route-mode">${esc(state.mode)} · t = ${fixed(route.time, 1)} s</span>`;
  }

  function queueNote(task, state) {
    const failed = new Set(state.tasks.filter((item) => ["expired", "cancelled", "rejected"].includes(item.status)).map((item) => item.id));
    const missing = task.deps.filter((id) => !state.tasks.some((item) => item.id === id && item.status === "success"));
    if (task.deps.length && missing.some((id) => !failed.has(id))) return `等待前驱完成：${missing.join("、")}`;
    if (missing.length) return `前驱未成功：${missing.join("、")}，汇合不会启动`;
    if (task.target) return `仅指定节点 ${task.target} 可执行，等待其恢复或空闲`;
    return "能力匹配的节点正忙，等待释放并发位";
  }

  function renderQueue(state) {
    const list = $("queueList");
    $("queueCount").textContent = state.snapshot.waiting.length;
    if (!state.snapshot.waiting.length) {
      list.innerHTML = '<div class="empty-note">队列为空。新请求会先探测在线的能力节点，再按策略占用并发位。</div>';
      return;
    }
    list.innerHTML = state.snapshot.waiting.map((id, index) => {
      const task = state.tasks.find((item) => item.id === id);
      if (!task) return "";
      const remaining = Math.max(0, task.deadline - state.clock);
      const urgent = remaining < Math.min(2, task.window * 0.25);
      const route = task.target ? `→ ${esc(task.target)}` : task.deps.length ? `deps: ${esc(task.deps.join(", "))}` : "任意匹配节点";
      return `
        <div class="queue-item">
          <span class="queue-rank">${String(index + 1).padStart(2, "0")}</span>
          <div class="queue-main">
            <span class="queue-id">${esc(task.id)}</span><span class="queue-skill">${esc(task.skill)}</span>
            <span class="queue-note">${esc(queueNote(task, state))}</span>
          </div>
          <div class="queue-meta">
            <span class="queue-deps">${task.deps.length ? "前驱 " : ""}${esc(task.deps.join(", "))||route}</span>
            <span class="queue-deadline${urgent ? " urgent" : ""}">余 ${fixed(remaining, 1)} s</span>
          </div>
        </div>`;
    }).join("");
  }

  function renderResults(state) {
    const terminal = state.tasks.filter((task) => ["success", "expired", "cancelled", "rejected"].includes(task.status));
    $("resultCount").textContent = terminal.length;
    $("resultEmpty").style.display = terminal.length ? "none" : "block";
    $("resultBody").innerHTML = terminal.slice().reverse().map((task) => {
      const status = task.status;
      const duration = task.finished == null ? "—" : `${fixed(task.finished - task.arrived, 2)} s`;
      return `<tr>
        <td class="task-cell">${esc(task.id)}</td>
        <td class="skill-cell">${esc(task.skill)}</td>
        <td><span class="status-pill ${status}">${STATUS[status] || esc(status)}</span></td>
        <td>${task.agent ? esc(task.agent) : "—"}</td>
        <td>${duration}</td>
      </tr>`;
    }).join("");
  }

  function describeEvent(record) {
    const e = record.event || {};
    const type = record.type;
    if (type === "register") {
      const a = e.agent || {};
      return `<span class="log-kind">register</span> <b>${esc(a.id)}</b> <span class="log-args">${esc((a.skills || []).join("/"))} · cap ${esc(a.capacity)} · delay ${esc(a.delay)}s · cost ${esc(a.cost)}</span>`;
    }
    if (type === "request") {
      const t = e.task || {};
      return `<span class="log-kind">request</span> <b>${esc(t.id)}</b> <span class="log-args">${esc(t.skill)} · deadline ${fixed(t.deadline, 1)}s${t.deps && t.deps.length ? " · deps " + esc(t.deps.join(",")) : ""}</span>`;
    }
    if (type === "done") return `<span class="log-kind">done</span> <b>${esc(e.id)}</b> <span class="log-args">← ${esc(e.agent)}</span>`;
    if (type === "tick") return `<span class="log-kind">tick</span> <b>${esc(e.id)}</b> <span class="log-args">到期检查</span>`;
    if (type === "offline") return `<span class="log-kind">offline</span> <b>${esc(e.id)}</b> <span class="log-args">节点下线</span>`;
    if (type === "cancel") return `<span class="log-kind">cancel</span> <b>${esc(e.id)}</b> <span class="log-args">请求方撤销</span>`;
    if (type === "discover") return `<span class="log-kind">discover</span> <span class="log-args">skill=${esc(e.skill)} · target=${esc(e.target ?? "*")}</span>`;
    return `<span class="log-kind">${esc(type)}</span>`;
  }

  function renderAction(action) {
    const op = action[0];
    if (op === "found") {
      return `<span class="act found">found <b>[${esc((action[1] || []).join(", "))}]</b></span>`;
    }
    if (op === "start") {
      return `<span class="act start">start <b>${esc(action[1])}</b> → <b>${esc(action[2])}</b></span>`;
    }
    return `<span class="act ${esc(op)}">${esc(op)} <b>${esc(action[1])}</b></span>`;
  }

  function renderLog(state) {
    const holder = $("eventLog");
    if (!state.logs.length) {
      holder.innerHTML = '<div class="log-empty">还没有交换事件。</div>';
      return;
    }
    holder.innerHTML = state.logs.slice().reverse().map((record) => {
      const actions = (record.actions || []).map(renderAction).join("");
      return `<div class="log-entry${record.actions && record.actions.length ? " has-action" : ""}">
        <span class="log-time">${fixed(record.time, 1)}s</span>
        <div>
          <div class="log-input">${describeEvent(record)}</div>
          <div class="log-actions">${actions || '<span class="log-noop">[] 没有动作</span>'}</div>
        </div>
      </div>`;
    }).join("");
  }

  function updateDeadlinePreview() {
    const state = ui.data;
    const allowed = Number($("allowed").value);
    $("deadlinePreview").textContent = state && Number.isFinite(allowed) && allowed > 0
      ? `${fixed(state.clock + allowed, 1)} s` : "--";
  }

  // ---------- 交互 ----------

  $("playBtn").addEventListener("click", async () => {
    if (!ui.data) return;
    try { await post("/api/control", { action: ui.data.running ? "pause" : "play" }); }
    catch (error) { toast(error.message, true); }
  });

  $("stepBtn").addEventListener("click", async () => {
    try {
      await post("/api/control", { action: "step" });
    } catch (error) { toast(error.message, true); }
  });

  async function reset(announce) {
    try {
      ui.taskIdTouched = false;
      await post("/api/control", { action: "reset", value: $("modeSelect").value });
      setFormMessage("仿真已重置。新请求可以开始提交。");
      if (announce) toast(`已切换到 ${ui.data.mode}，时钟与任务重新开始`);
    } catch (error) { toast(error.message, true); }
  }

  $("resetBtn").addEventListener("click", () => reset(true));
  $("modeSelect").addEventListener("change", () => reset(true));

  document.querySelectorAll(".speed-group button").forEach((button) => {
    button.addEventListener("click", async () => {
      try { await post("/api/control", { action: "speed", value: button.dataset.speed }); }
      catch (error) { toast(error.message, true); }
    });
  });

  $("taskId").addEventListener("input", () => { ui.taskIdTouched = true; });
  $("allowed").addEventListener("input", updateDeadlinePreview);

  $("requestForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (ui.sending) return;
    const taskId = $("taskId").value.trim();
    const skill = $("skill").value.trim();
    const allowed = Number($("allowed").value);
    const target = $("target").value || null;
    const deps = $("deps").value.split(/[,，]/).map((item) => item.trim()).filter(Boolean);
    ui.sending = true;
    $("dispatchBtn").disabled = true;
    try {
      await post("/api/request", { id: taskId, skill, allowed, target, deps });
      ui.taskIdTouched = false;
      $("taskId").value = "";
      $("deps").value = "";
      const task = ui.data.tasks.find((item) => item.id === taskId);
      const receipt = task && task.status === "active"
        ? `已派给 ${task.agent}，占用 ${task.agent} 的并发位。`
        : task && task.status === "rejected" ? "已拒绝：没有在线的能力匹配节点。"
          : task && task.status === "expired" ? "到达时已超过期限，任务已到期。"
            : "已进入等待队列，调度器会在槽位释放后处理。";
      setFormMessage(`${taskId} 已提交。${receipt}`, task && ["rejected", "expired"].includes(task.status) ? "error" : "ok");
      toast(`${taskId} · ${receipt}`);
    } catch (error) {
      setFormMessage(error.message, "error");
      toast(error.message, true);
    } finally {
      ui.sending = false;
      $("dispatchBtn").disabled = false;
    }
  });

  document.querySelectorAll(".presets button").forEach((button) => {
    button.addEventListener("click", () => {
      $("skill").value = button.dataset.skill;
      $("allowed").value = button.dataset.allowed;
      $("target").value = button.dataset.target;
      $("deps").value = button.dataset.deps;
      updateDeadlinePreview();
      setFormMessage("已填入一组建议参数，可继续修改后提交。");
      $("allowed").focus();
    });
  });

  $("nodeLayer").addEventListener("click", async (event) => {
    const button = event.target.closest("[data-node-toggle]");
    if (!button) return;
    const id = button.dataset.nodeToggle;
    const online = button.dataset.online === "true";
    button.disabled = true;
    try {
      await post("/api/node", { id, online });
      toast(online ? `节点 ${id} 已恢复上线，交换机重新注册了它。` : `节点 ${id} 已下线，运行中的任务会重新入队。`);
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  });

  $("nodeLayer").addEventListener("mouseover", (event) => {
    const card = event.target.closest(".node-card");
    if (!card || ui.hovered === card.dataset.node) return;
    ui.hovered = card.dataset.node;
    if (ui.data) drawEdges(ui.data);
  });

  $("nodeLayer").addEventListener("mouseout", (event) => {
    const card = event.target.closest(".node-card");
    if (!card) return;
    if (event.relatedTarget && card.contains(event.relatedTarget)) return;
    ui.hovered = null;
    if (ui.data) drawEdges(ui.data);
  });

  window.addEventListener("resize", () => { if (ui.data) drawEdges(ui.data); });

  async function poll() {
    try {
      const response = await fetch("/api/state", { cache: "no-store" });
      if (!response.ok) throw new Error("state");
      render(await response.json());
      if (!ui.connected) {
        ui.connected = true;
        toast("操作台连接已恢复");
      }
    } catch (error) {
      if (ui.connected) {
        ui.connected = false;
        $("runLabel").textContent = "连接已中断";
        $("runDot").classList.add("paused");
        toast("无法读取实时状态，后端可能已停止。", true);
      }
    } finally {
      window.setTimeout(poll, 300);
    }
  }

  poll();
})();
