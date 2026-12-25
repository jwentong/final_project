"""AgentSwitch：面向 AI 智能体的应用层交换机。

只依赖 Python 3.12 标准库和教师提供的 baselines.py。标准输出留给协议，本文件不打印。
每个场景创建一个独立的 Switch；step() 只依据当前事件和已经维护的状态做在线决策。

协议层：注册表与能力索引、等待队列、活动会话、前驱约束、重复请求、取消、超时、
故障改路与旧回执过滤，对五种模式一致。
策略层：static / random / round_robin / least_load 按协议先到先服务；
custom 按评测公式 P = 0.40R + 0.25(1-L) + R[0.20 min(1,4/C) + 0.15J] 的边际收益选路。
"""
import math
import random

from baselines import choose

__all__ = ["Switch"]

# 任务状态
WAITING, RUNNING, DONE, EXPIRED, REJECTED, CANCELLED = range(6)
FAILED = (EXPIRED, REJECTED, CANCELLED)


class _Task:
    __slots__ = ("id", "skill", "deadline", "deps", "target", "arrival", "state", "node",
                 "finish", "queued")

    def __init__(self, spec, now):
        self.id = spec["id"]
        self.skill = spec.get("skill")
        self.deadline = spec["deadline"]
        self.deps = list(spec.get("deps") or [])
        self.target = spec.get("target")
        self.arrival = now
        self.state = WAITING
        self.node = None
        self.finish = None
        self.queued = 0       # 最近一次进入等待队列的序号


class _Node:
    __slots__ = ("id", "skills", "capacity", "delay", "cost", "busy", "busy_time", "cap_time",
                 "running")

    def __init__(self, agent):
        self.running = {}     # 本节点任务编号 -> 预计完成时刻，按派发顺序
        self.busy = 0
        self.busy_time = 0.0      # 累计占用并发位·秒（与评测中 Jain 指数的分子同口径）
        self.cap_time = 0.0       # 累计在线容量时间 = Σ 在线时长 × capacity
        self.update(agent)

    def update(self, agent):
        """重复注册：更新能力、容量、时延与费用；调用方负责保留 busy。"""
        self.id = agent["id"]
        self.skills = set(agent.get("skills") or [])
        self.capacity = agent.get("capacity", 1)
        self.delay = agent.get("delay", 0)
        self.cost = agent.get("cost", 0)


class Switch:
    # ---- custom 策略参数 ----
    ROOT_LAT = 0.20    # 已观察到依赖时，优先缩短潜在根任务的耗时
    BRANCH_LAT = 0.03  # 单前驱任务可能影响下游汇合，适度提高速度权重
    TAU = 15.0          # 紧迫度时间常数（仿真秒）：有效截止越近，越优先派发
    CHAIN_BONUS = 0.5   # 该节点无法让后继任务也按时完成时，紧迫度加成的保留比例
    S_PRIOR = 10.0      # 成功数先验：控制成本项在运行早期的强度
    T_PRIOR = 20.0      # 在线时长先验（秒）：运行初期用它估计容量时间，使公平项从第一批任务起生效
    SPEED_BONUS = 5.0   # 有多个空闲候选时，紧迫任务更偏向快速节点
    W_LAT = 2.0         # 单个空闲候选时的时延权重
    W_FAIR = 0.2
    FAIR_TOTAL = 1.6   # 限制所有能力组的公平项权重之和
    W_COST = 1.5
    W_URG = 1.0

    def __init__(self):
        self.nodes = {}        # 在线节点 id -> _Node
        self.known = {}        # 注册过的全部节点（含已离线），保留利用率统计
        self.by_skill = {}     # 能力索引：skill -> 在线节点 id 集合
        self.tasks = {}        # 任务编号 -> _Task（含终态，用于识别重复请求）
        self.wait_by_skill = {}  # 能力 -> 有序等待队列，和全局队列共享任务对象
        self.waiting = {}      # 等待队列，按入队顺序
        self.active = {}       # 运行中任务编号 -> 执行节点编号
        self.completed = set()
        self.dependents = {}   # 前驱编号 -> 后继编号列表
        self.mode = "custom"
        self.rng = random.Random(42)
        self.cursor = 0
        self.now = 0
        self.mean_cost = 5.0
        self.cost_total = 0
        self.n_requests = 0
        self.seq = 0
        self.next_due = math.inf
        self.changed_skills = set()  # 本事件中新入队、解锁后继或出现空位的能力

    # ------------------------------------------------------------------ 对外接口
    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        kind = event["type"]
        if event.get("mode") and event["mode"] != self.mode:
            self.changed_skills.update(self.by_skill)
            self.mode = event["mode"]
        if kind == "discover":
            return [self._discover(event)]
        now = event.get("time", self.now)
        self._advance(now)
        actions = []
        self._expire_due(now, actions)          # 同一时刻先处理到期
        if kind == "register":
            self._register(event["agent"])
        elif kind == "offline":
            self._offline(event.get("id"))
        elif kind == "request":
            self._request(event["task"], now, actions)
        elif kind == "done":
            self._done(event.get("id"), event.get("agent"), actions)
        elif kind == "cancel":
            self._cancel(event.get("id"), actions)
        elif kind != "tick":
            return actions                      # 未知事件：不做调度
        self._schedule(now, actions)
        self.changed_skills.clear()
        return actions

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        return {"online": sorted(self.nodes),
                "waiting": list(self.waiting),
                "active": dict(self.active)}

    # ------------------------------------------------------------------ 时间推进
    def _advance(self, now):
        dt = now - self.now
        if dt <= 0:
            return
        for n in self.nodes.values():
            n.cap_time += dt * n.capacity
            n.busy_time += dt * n.busy
        self.now = now

    def _expire_due(self, now, actions):
        """把已到截止时间的存活任务置为到期：释放占用，并拒绝再也无法执行的后继。"""
        # next_due 是最早到期时刻的下界。提前完成只会多触发一次扫描。
        if now < self.next_due:
            return
        self.next_due = math.inf
        live = [self.tasks[k] for k in self.active] + list(self.waiting.values())
        for task in live:
            if task.state in (WAITING, RUNNING) and task.deadline <= now:
                actions.append(["expire", task.id])
                if task.state == RUNNING:
                    self._release(task)
                else:
                    self._dequeue(task)
                task.state = EXPIRED
                self._cascade(task.id, actions)
            elif task.state in (WAITING, RUNNING) and task.deadline < self.next_due:
                self.next_due = task.deadline

    # ------------------------------------------------------------------ 事件处理
    def _register(self, agent):
        node = self.known.get(agent["id"])
        if node is None:
            node = _Node(agent)
            self.known[node.id] = node
        else:
            if node.id in self.nodes:           # 在线期间能力变化：重建索引
                for s in node.skills:
                    self.by_skill.get(s, set()).discard(node.id)
            node.update(agent)
        self.nodes[node.id] = node
        self.mean_cost = self._mean_cost()
        self.changed_skills.update(node.skills)
        for s in node.skills:
            self.by_skill.setdefault(s, set()).add(node.id)

    def _offline(self, nid):
        node = self.nodes.pop(nid, None)
        if node is None:
            return
        for s in node.skills:
            self.by_skill.get(s, set()).discard(nid)
        self.mean_cost = self._mean_cost()
        for tid in node.running:
            task = self.tasks[tid]
            del self.active[tid]
            node.busy -= 1
            task.node = None
            task.state = WAITING
            self._enqueue(task)                # 回到等待队列末尾，允许立即改路
        node.running.clear()

    def _discover(self, event):
        skill, target = event.get("skill"), event.get("target")
        if target is not None:
            n = self.nodes.get(target)
            ids = [target] if n is not None and skill in n.skills else []
        else:
            ids = sorted(self.by_skill.get(skill, ()))
        return ["found", ids]

    def _request(self, spec, now, actions):
        tid = spec["id"]
        if tid in self.tasks:                   # 重复编号：不重复派发
            return
        task = _Task(spec, now)
        self.tasks[tid] = task
        self.n_requests += 1
        for dep in task.deps:
            self.dependents.setdefault(dep, []).append(tid)
        if now >= task.deadline:
            task.state = EXPIRED
            actions.append(["expire", tid])
        elif not self._has_match(task) or any(
                d in self.tasks and self.tasks[d].state in FAILED for d in task.deps):
            task.state = REJECTED              # 无路由，或前驱已失败
            actions.append(["reject", tid])
        else:
            self._enqueue(task)

    def _enqueue(self, task):
        """进入等待队列末尾；记录入队序号，作为 custom 平局时先到先服务的依据。"""
        self.seq += 1
        task.queued = self.seq
        self.waiting[task.id] = task
        self.wait_by_skill.setdefault(task.skill, {})[task.id] = task
        self.next_due = min(self.next_due, task.deadline)
        self.changed_skills.add(task.skill)

    def _dequeue(self, task):
        del self.waiting[task.id]
        del self.wait_by_skill[task.skill][task.id]

    def _done(self, tid, agent, actions):
        task = self.tasks.get(tid)
        if task is None or task.state != RUNNING or task.node != agent:
            return                              # 旧回执：当前执行者不符
        actions.append(["result", tid])
        self._release(task)
        task.state = DONE
        self.completed.add(tid)
        for cid in self.dependents.get(tid, ()):
            self.changed_skills.add(self.tasks[cid].skill)

    def _cancel(self, tid, actions):
        task = self.tasks.get(tid)
        if task is None or task.state not in (WAITING, RUNNING):
            return
        actions.append(["cancelled", tid])
        if task.state == RUNNING:
            self._release(task)
        else:
            self._dequeue(task)
        task.state = CANCELLED
        self._cascade(tid, actions)

    # ------------------------------------------------------------------ 状态操作
    def _release(self, task):
        node = self.nodes.get(task.node)
        if node is not None:
            node.busy -= 1
            del node.running[task.id]
            self.changed_skills.update(node.skills)
        self.active.pop(task.id, None)
        task.node = None

    def _cascade(self, root, actions):
        """前驱失败后，尚未执行的后继任务不可能再运行，立即拒绝。"""
        stack, seen = [root], {root}
        while stack:
            for cid in self.dependents.get(stack.pop(), ()):
                if cid in seen:
                    continue
                seen.add(cid)
                child = self.tasks[cid]
                if child.state == WAITING:
                    actions.append(["reject", cid])
                    self._dequeue(child)
                    child.state = REJECTED
                stack.append(cid)

    def _start(self, task, node, now, actions):
        actions.append(["start", task.id, node.id])
        node.busy += 1
        self.cost_total += node.cost
        task.state = RUNNING
        task.node = node.id
        task.finish = now + node.delay
        self.active[task.id] = node.id
        node.running[task.id] = task.finish
        self._dequeue(task)

    # ------------------------------------------------------------------ 查询
    def _has_match(self, task):
        if task.target is not None:
            n = self.nodes.get(task.target)
            return n is not None and task.skill in n.skills
        return bool(self.by_skill.get(task.skill))

    def _eligible_all(self, task):
        """能力匹配且满足 target 的在线节点（含忙节点）。"""
        if task.target is not None:
            n = self.nodes.get(task.target)
            return [n] if n is not None and task.skill in n.skills else []
        return [self.nodes[i] for i in sorted(self.by_skill.get(task.skill, ()))]

    def _eligible(self, task):
        """有空闲并发位、能力匹配且满足 target 的在线节点。"""
        return [n for n in self._eligible_all(task) if n.busy < n.capacity]

    def _ready(self, task):
        return all(d in self.completed for d in task.deps)

    # ------------------------------------------------------------------ 调度
    def _schedule(self, now, actions):
        if not self.waiting or not self.changed_skills:
            return
        if self.mode == "custom":
            self._schedule_custom(now, actions)
        else:
            self._schedule_fifo(now, actions)

    def _schedule_fifo(self, now, actions):
        """先到先服务：跳过前驱未完成的任务，按协议规定的四种策略选节点。"""
        for tid in list(self.waiting):
            task = self.tasks[tid]
            if task.state != WAITING or task.deadline <= now or not self._ready(task):
                continue
            cands = [{"id": n.id, "busy": n.busy, "capacity": n.capacity}
                     for n in self._eligible(task)]
            pick = choose(cands, self.mode, self.cursor, self.rng)
            if pick is None:
                continue
            self._start(task, self.nodes[pick["id"]], now, actions)
            self.cursor += 1

    def _eff_deadline(self, task, memo, depth=0):
        """有效截止时间：后继任务更紧急时，把它（扣除最快执行时间）向前传递给前驱。"""
        if task.id in memo:
            return memo[task.id]
        best = task.deadline
        if depth < 6:
            for cid in self.dependents.get(task.id, ()):
                child = self.tasks[cid]
                if child.state != WAITING:
                    continue
                fastest = min((n.delay for n in self._eligible_all(child)), default=0)
                best = min(best, self._eff_deadline(child, memo, depth + 1) - fastest)
        memo[task.id] = best
        return best

    def _mean_cost(self):
        nodes = self.nodes.values()
        return sum(n.cost for n in nodes) / len(nodes) if nodes else 5.0

    def _denom(self, n):
        """容量时间的估计：实际在线容量时间，运行初期以 T_PRIOR × capacity 为下限。"""
        return max(n.cap_time, self.T_PRIOR * n.capacity)

    def _pool_view(self, skill):
        """同能力组各节点的投影利用率（已累积占用 + 运行中任务的剩余占用）。"""
        xs = {}
        for i in sorted(self.by_skill.get(skill, ())):
            n = self.nodes[i]
            denom = self._denom(n)
            pending = sum(max(0, end - self.now) for end in n.running.values())
            xs[i] = (n.busy_time + pending) / denom if denom > 0 else 0.0
        vals = list(xs.values())
        return xs, sum(vals), sum(v * v for v in vals), len(vals)

    def _node_terms(self, skill, nodes, cost_k, succ, cost_term):
        """同一轮中，节点对成本与公平的影响与任务无关，每个节点只算一次。"""
        xs, s, q, m = self._pool_view(skill)
        # J 按组取均值，能力组很多时减小单组公平变化的影响。
        weight = min(self.W_FAIR, self.FAIR_TOTAL / max(1, len(self.by_skill)))
        terms = {}
        for n in nodes:
            fair_gain = 0.0
            if m > 1 and s > 0 and q > 0:
                denom = self._denom(n)
                d = n.delay / denom if denom > 0 else 0.0
                s1, q1 = s + d, q + 2.0 * xs[n.id] * d + d * d
                fair_gain = weight * 0.15 * (s1 * s1 / (m * q1) - s * s / (m * q))
            c1 = (cost_k + n.cost) / (succ + 1.0)
            new_term = min(1.0, 4.0 / c1) if c1 > 0 else 1.0
            terms[n.id] = fair_gain, self.W_COST * 0.20 * (new_term - cost_term)
        return terms

    def _dispatch_last_slot(self, skill, node, now, actions):
        """独立任务竞争最后一个空位。所有可行请求的节点成本和公平增益相同。

        队列积压时，按各并发位的预计空闲时刻估算最晚截止前的可用次数。
        若总需求超过容量，优先考虑截止较晚的可服务子集，再按最早截止派发。
        其余请求留在队中，释放下一并发位时重新计算。
        """
        queue = self.wait_by_skill[skill]
        finish = now + node.delay
        feasible = [t for t in queue.values() if finish < t.deadline
                    and (t.target is None or t.target == node.id)]
        if not feasible:
            return
        if len(feasible) >= 8 and all(t.target is None for t in feasible):
            end = max(t.deadline for t in feasible)
            slots = 0
            for nid in self.by_skill[skill]:
                n = self.nodes[nid]
                if n.delay <= 0:
                    slots = len(feasible)
                    break
                # 每个空闲位从当前时刻起算，忙位从已知的完成时刻起算。
                # 完成恰好等于截止时刻不计入预算。
                slots += max(0, n.capacity - n.busy) * (math.ceil((end - now) / n.delay) - 1)
                for release in n.running.values():
                    slots += max(0, math.ceil((end - max(now, release)) / n.delay) - 1)
            if 0 < slots < len(feasible):
                cutoff = sorted(t.deadline for t in feasible)[-slots]
                feasible = [t for t in feasible if t.deadline >= cutoff]
        # min 在同截止时间下保留入队顺序。
        self._start(min(feasible, key=lambda t: t.deadline), node, now, actions)

    def _schedule_custom(self, now, actions):
        """对就绪任务和可行节点按评分公式的估计边际收益排序，直至无可行对。

        只派发 now + delay < deadline 的任务。多个空闲候选时，紧迫任务
        优先选择快节点。只有一个候选时，降低紧迫任务的时延惩罚，避免
        它因剩余时间很短而在队列中反复让位。独立任务争用最后一位时
        使用 _dispatch_last_slot 的容量估计和截止时间规则。
        """
        # 上轮已派完所有可行组合。单纯推进时间不会带来新的可行组合。
        # 每种能力只查一次空闲节点。最终排名包含节点 ID，不依赖集合的遍历顺序。
        free = {}
        for skill in sorted(self.changed_skills):
            if not self.wait_by_skill.get(skill):
                continue
            available = [self.nodes[i] for i in self.by_skill.get(skill, ())
                         if self.nodes[i].busy < self.nodes[i].capacity]
            if available:
                free[skill] = available
        if not free:
            return
        if len(free) == 1 and not self.dependents:
            skill, nodes = next(iter(free.items()))
            if len(nodes) == 1 and nodes[0].capacity - nodes[0].busy == 1:
                self._dispatch_last_slot(skill, nodes[0], now, actions)
                return
        memo = {}
        n_est = float(max(1, self.n_requests))      # 请求总数的在线估计
        cost_k = self.cost_total + self.mean_cost * self.S_PRIOR
        succ = len(self.completed) + self.S_PRIOR
        cost_term = min(1.0, 4.0 * succ / cost_k) if cost_k > 0 else 1.0
        pools = {}
        while True:
            best = None
            candidates = (t for skill in free for t in self.wait_by_skill[skill].values())
            for task in candidates:
                if task.deps and not self._ready(task):
                    continue
                nodes = free[task.skill]
                if task.target is not None:
                    nodes = [n for n in nodes if n.id == task.target]
                if not nodes:
                    continue
                eff = self._eff_deadline(task, memo) if task.id in self.dependents else task.deadline
                risk = math.exp(-max(0.0, eff - now) / self.TAU)
                weight = (1.0 + self.SPEED_BONUS * risk if len(nodes) > 1
                          else self.W_LAT * (1.0 - risk))
                lat_k = 0.25 * weight / (max(1e-9, task.deadline - task.arrival) * n_est)
                # 仅依据已经观察到的依赖推断角色，不读取后续请求。
                if self.dependents:
                    if not task.deps:
                        lat_k += self.ROOT_LAT / n_est
                    elif len(task.deps) == 1:
                        lat_k += self.BRANCH_LAT / n_est
                if task.skill not in pools:
                    pools[task.skill] = self._node_terms(
                        task.skill, free[task.skill], cost_k, succ, cost_term)
                terms = pools[task.skill]
                for n in nodes:
                    if now + n.delay >= task.deadline:
                        continue
                    key = lat_k * n.delay
                    fair_gain, cost_gain = terms[n.id]
                    key -= fair_gain
                    key -= cost_gain
                    chain = 1.0 if now + n.delay < eff else self.CHAIN_BONUS
                    key -= self.W_URG * 0.40 / n_est * risk * chain
                    rank = (key, task.queued, task.id, n.id)   # 平局时先到先服务，再按编号
                    if best is None or rank < best[0]:
                        best = (rank, task, n)
            if best is None:
                return
            _, task, node = best
            self._start(task, node, now, actions)
            # 多能力节点的占用变化会同时影响所有所属能力组。
            for skill in node.skills:
                pools.pop(skill, None)
                if node.busy >= node.capacity and skill in free:
                    free[skill].remove(node)
                    if not free[skill]:
                        del free[skill]
            if not free:
                return
