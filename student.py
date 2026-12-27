"""AgentSwitch：只依赖 Python 3.12 标准库与课程 baselines。

每个仿真场景由外部创建独立的 Switch。step(event) 只依据已发生的当前事件
维护在线节点、任务和执行归属，并返回协议动作；snapshot() 只读导出状态。
"""
import random

from baselines import choose


class _Node:
    __slots__ = ("id", "skills", "capacity", "delay", "cost", "running",
                 "busy_seconds", "capacity_seconds", "last_time")

    def __init__(self, data):
        self.id = data["id"]
        self.skills = set(data.get("skills", ()))
        self.capacity = int(data["capacity"])
        self.delay = data["delay"]
        self.cost = data["cost"]
        # 任务编号 -> 按派发时节点时延计算的预计完成时刻（仅用于启发式估计）。
        self.running = {}
        # 仅用于 custom 的利用率估计：已累计的占用槽秒数与在线容量秒数。
        self.busy_seconds = 0.0
        self.capacity_seconds = 0.0
        self.last_time = 0.0


class _Task:
    __slots__ = ("id", "seq", "skill", "deadline", "deps", "target", "arrival",
                 "state", "node", "ever_waited", "attempts")

    def __init__(self, data, seq, now):
        self.id = data["id"]
        self.seq = seq
        self.skill = data["skill"]
        self.deadline = data["deadline"]
        self.deps = tuple(data.get("deps") or ())
        self.target = data.get("target")
        self.arrival = now
        self.state = "waiting"
        self.node = None
        self.ever_waited = False
        self.attempts = 0


_REJECT = object()


class Switch:
    """应用层任务交换机。协议见教师仓库 PROTOCOL.md。"""

    # custom 的在线评分参数。单位与公开指标对齐，仅影响同一次已就绪任务的选路。
    _CUSTOM_POLICY = {
        "latency_weight": 0.25,
        "cost_weight": 0.60,
        "cost_floor": 4.0,
        "fair_weight": 2.50,
    }

    def __init__(self):
        self.nodes = {}          # 在线节点：id -> _Node
        self.waiting = {}        # 等待任务：id -> _Task（按 seq 保持先到先服务）
        self.active = {}         # 活动会话：任务 id -> _Task（task.node 为当前执行节点 id）
        self._known = set()      # 已出现过的请求编号，重复请求永久忽略
        self.completed = set()   # 已成功交付的任务编号，用于前驱判断
        self._seq = 0
        self._rng = random.Random(42)
        self._cursor = 0         # 每次成功 start 后递增，供 round_robin 使用
        self._paid_cost = 0      # 已发起派发的累计费用，仅用于 custom 的成本估计
        self._successes = 0
        self._usage_history = {} # 下线节点的累计利用率近似，供同编号恢复时延续

    # ------------------------------------------------------------------ 接口
    def snapshot(self):
        """返回在线节点、等待队列与当前会话的只读快照。"""
        waiting = sorted(self.waiting.values(), key=lambda t: t.seq)
        active = sorted(self.active.values(), key=lambda t: t.seq)
        return {"online": sorted(self.nodes),
                "waiting": [t.id for t in waiting],
                "active": {t.id: t.node for t in active}}

    def step(self, event):
        """处理一个事件，返回协议动作列表；无动作返回空列表。"""
        now = event.get("time", 0)
        kind = event.get("type")
        mode = event.get("mode", "static")
        actions = []

        self._account(now)
        # 任何事件到达时，deadline <= now 的任务都已经不能交付。tick 是显式
        # 截止检查；其他事件先做同样检查，避免同刻回执、取消或其它输入抢先。
        self._expire_due(now, actions)

        if kind == "register":
            self._register(event["agent"], now)
        elif kind == "offline":
            self._offline(event.get("id"))
        elif kind == "discover":
            actions.append(["found", self._discover(event.get("skill"), event.get("target"))])
        elif kind == "request":
            self._request(event["task"], now)
        elif kind == "done":
            self._done(event.get("id"), event.get("agent"), now, actions)
        elif kind == "cancel":
            self._cancel(event.get("id"), actions)

        # 终态动作先进入 actions；随后只为当前仍有空位的就绪任务追加 start。
        self._dispatch(mode, now, actions)
        return actions

    # -------------------------------------------------------------- 事件处理
    def _register(self, data, now):
        node = self.nodes.get(data["id"])
        if node is None:
            node = _Node(data)
            node.busy_seconds, node.capacity_seconds = self._usage_history.get(
                data["id"], (0.0, 0.0))
            node.last_time = now
            self.nodes[data["id"]] = node
        else:
            # 同一编号仍在线：只更新能力与参数，已有任务和占用保持不变。
            node.skills = set(data.get("skills", ()))
            node.capacity = int(data["capacity"])
            node.delay = data["delay"]
            node.cost = data["cost"]

    def _offline(self, agent):
        node = self.nodes.pop(agent, None)
        if node is None:
            return
        self._usage_history[agent] = (node.busy_seconds, node.capacity_seconds)
        # 已开始的会话失效，但已支付的费用不退回；原任务进入等待集合。
        for tid in list(node.running):
            task = self.active.pop(tid, None)
            if task is not None and task.state == "active":
                task.state = "waiting"
                task.node = None
                task.ever_waited = True
                self.waiting[tid] = task
        node.running.clear()

    def _discover(self, skill, target):
        found = []
        if target is not None:
            node = self.nodes.get(target)
            if node is not None and skill in node.skills:
                found.append(node.id)
        else:
            found = [n.id for n in self.nodes.values() if skill in n.skills]
        return sorted(found)

    def _request(self, data, now):
        tid = data["id"]
        if tid in self._known:
            return
        self._known.add(tid)
        task = _Task(data, self._seq, now)
        self._seq += 1
        self.waiting[tid] = task

    def _done(self, tid, agent, now, actions):
        task = self.active.get(tid)
        # 双重关联：任务编号与回执节点都必须等于当前归属，否则是旧回执。
        if task is None or task.node != agent or now >= task.deadline:
            return
        node = self.nodes.get(agent)
        if node is None:
            return
        node.running.pop(tid, None)
        self.active.pop(tid, None)
        task.node = None
        task.state = "done"
        self.completed.add(tid)
        self._successes += 1
        actions.append(["result", tid])

    def _cancel(self, tid, actions):
        task = self.waiting.pop(tid, None)
        if task is None:
            task = self.active.get(tid)
            if task is None:
                return
            node = self.nodes.get(task.node)
            if node is not None:
                node.running.pop(tid, None)
            self.active.pop(tid, None)
            task.node = None
        task.state = "cancelled"
        actions.append(["cancelled", tid])

    def _expire_due(self, now, actions):
        due = [t for t in self.waiting.values() if t.deadline <= now]
        due.extend(t for t in self.active.values() if t.deadline <= now)
        due.sort(key=lambda t: t.seq)
        for task in due:
            tid = task.id
            if task.state == "waiting":
                self.waiting.pop(tid, None)
            else:
                self.active.pop(tid, None)
                node = self.nodes.get(task.node)
                if node is not None:
                    node.running.pop(tid, None)
                task.node = None
            task.state = "expired"
            actions.append(["expire", tid])

    def _account(self, now):
        """把上次事件以来的忙碌槽秒和在线容量秒记入各节点，仅影响 custom。"""
        for node in self.nodes.values():
            elapsed = now - node.last_time
            if elapsed > 0:
                node.busy_seconds += elapsed * len(node.running)
                node.capacity_seconds += elapsed * node.capacity
            node.last_time = now

    # ---------------------------------------------------------------- 调度层
    def _dispatch(self, mode, now, actions):
        """按到达次序扫描等待任务，跳过前驱未全部成功的任务。"""
        for task in sorted(self.waiting.values(), key=lambda t: t.seq):
            if task.state != "waiting":
                continue
            if task.deadline <= now:
                # 新到达即已截止的任务不能执行，直接拒绝；旧任务由到期检查处理。
                if not task.ever_waited:
                    self.waiting.pop(task.id, None)
                    task.state = "rejected"
                    actions.append(["reject", task.id])
                continue
            if not all(dep in self.completed for dep in task.deps):
                continue

            matching = self._matching(task)
            available = [n for n in matching if len(n.running) < n.capacity]
            if not available:
                if task.ever_waited:
                    continue
                if not matching:
                    # 首次可调度时完全无匹配：立即拒绝。
                    self.waiting.pop(task.id, None)
                    task.state = "rejected"
                    actions.append(["reject", task.id])
                else:
                    # 有匹配节点但均满载：排队，由后续释放/扩容/恢复唤醒。
                    task.ever_waited = True
                continue

            if mode == "custom":
                choice = self._choose_custom(task, available, now)
                if choice is _REJECT:
                    self.waiting.pop(task.id, None)
                    task.state = "rejected"
                    actions.append(["reject", task.id])
                    continue
                if choice is None:
                    task.ever_waited = True
                    continue
                node = choice
            else:
                rows = [{"id": n.id, "busy": len(n.running), "capacity": n.capacity}
                        for n in available]
                picked = choose(rows, mode, self._cursor, self._rng)
                node = self.nodes[picked["id"]]

            task.state = "active"
            task.node = node.id
            task.ever_waited = False
            task.attempts += 1
            self.waiting.pop(task.id, None)
            self.active[task.id] = task
            node.running[task.id] = now + node.delay
            self._paid_cost += node.cost
            self._cursor += 1
            actions.append(["start", task.id, node.id])

    def _matching(self, task):
        if task.target is not None:
            node = self.nodes.get(task.target)
            if node is not None and task.skill in node.skills:
                return [node]
            return []
        return [n for n in self.nodes.values() if task.skill in n.skills]

    # --------------------------------------------------------------- custom
    def _choose_custom(self, task, available, now):
        """在有空位且匹配的节点中按在线评分选择；不启动必然逾期的任务。

        评分只使用当前任务和交换机已观察到的状态，不读取场景或未来事件。
        """
        p = self._CUSTOM_POLICY
        window = task.deadline - task.arrival
        # 已经派发出去且仍可能成功的任务计入分母，降低启动阶段的成本估计偏差。
        expected_successes = self._successes + len(self.active) + 1
        base_cost = self._paid_cost
        feasible = []
        for node in available:
            finish = now + node.delay
            if finish >= task.deadline:
                continue
            # 预计最终利用率：把在途任务的剩余工作量与本次时延计入分子，
            # 以已累计的在线容量秒数为分母；早期容量秒数很小时以本次时延的
            # 满容在线时长作为尺度，避免 0/0 并保留容量差异。
            outstanding = sum(max(0, t - now) for t in node.running.values())
            projected = node.busy_seconds + outstanding + node.delay
            scale = max(node.capacity_seconds, node.capacity * node.delay, 1e-9)
            utilization = projected / scale
            c_est = (base_cost + node.cost) / expected_successes
            if c_est > p["cost_floor"]:
                cost_term = p["cost_weight"] * node.cost / (c_est * c_est)
            else:
                cost_term = 0.0
            score = (p["latency_weight"] * node.delay / max(window, 1e-9)
                     + cost_term
                     + p["fair_weight"] * utilization)
            feasible.append((score, node.delay, node.cost, node.id, node))
        if feasible:
            return min(feasible, key=lambda x: x[:4])[4]

        # 当前有空位的节点都来不及。若某节点在乐观估计的空位时刻可完成，则等待；
        # 否则本任务在此刻已不可能按时完成，拒绝以避免无收益的派发费用。
        for node in self._matching(task):
            if node.capacity <= 0:
                continue
            finishes = sorted(node.running.values())
            # 当活动数 < 容量时现在即有空位，但前面 feasible 已为空，说明时延过大；
            # 满容量时取第 (busy-capacity+1) 个最早释放时刻作为乐观可用时刻。
            if len(node.running) < node.capacity:
                earliest = now
            else:
                index = len(node.running) - node.capacity
                if index >= len(finishes):
                    continue
                earliest = finishes[index]
            if earliest + node.delay < task.deadline:
                return None
        return _REJECT
