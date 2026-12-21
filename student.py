"""AgentSwitch 交换核心。只依赖 Python 3.12 标准库和教师提供的 baselines.py。"""
import heapq
import random

from baselines import choose

# custom 策略的系数来自评分公式 P = 0.40R + 0.25(1-L) + R(0.20·min(1,4/C) + 0.15J)，
# 每派发一个任务，按它让 P 增减多少来比较节点。推导见 report/REPORT.docx 第 4 节。
LATENCY_WEIGHT = 0.25       # 归一化时延每增加 1，P 的分子减少 0.25
COST_WEIGHT = 0.80          # 0.20 × 4，对 4/C 求导后除以 C 的平方
FAIR_WEIGHT = 0.15          # Jain 指数每增加 1，P 的分子增加 0.15
COST_REFERENCE = 4.0        # 均价低于 4 后成本项封顶
WARMUP = 10                 # 估算均价时，先按 10 次平均报价起步，避免开头几次派发左右结果
SETTLE = 5.0                # 估算利用率时给在线时长垫 5 秒，避免刚上线时除以接近 0 的数


def jain(total, square, size):
    """Jain 公平指数。全组都还没有负载时按最不均衡的 1/size 计。"""
    return total ** 2 / (size * square) if square > 1e-12 else 1 / size


class Node:
    """注册表中的一个服务节点。下线后对象仍保留，恢复时接着累计利用率。"""

    def __init__(self, info, now):
        self.id = info["id"]
        self.busy = 0
        self.used = 0           # 已派出的占用时间
        self.offered = 0        # 已提供的容量时间，结算到 since 为止
        self.capacity = 0
        self.update(info, now)

    def settle(self, now):
        self.offered += self.capacity * (now - self.since)
        self.since = now

    def update(self, info, now):
        """重复注册只更新能力、容量、时延和费用，占用数不变。"""
        self.skills = set(info["skills"])
        self.capacity = info["capacity"]
        self.delay = info["delay"]
        self.cost = info["cost"]
        self.since = now

    def capacity_time(self, now):
        return self.offered + self.capacity * (now - self.since + SETTLE)


class Task:
    """一个尚未结束的任务。node 为 None 表示在等待队列中。"""

    def __init__(self, info, now):
        self.id = info["id"]
        self.skill = info["skill"]
        self.deadline = info["deadline"]
        self.deps = list(info["deps"])
        self.target = info["target"]
        self.node = None
        self.finish = None      # 本次派发的预计完成时刻，用来识别旧回执
        self.window = max(1, self.deadline - now)   # 允许时长
        self.shed = False       # custom 策略判断做不完而放到最后的任务


class Switch:
    def __init__(self):
        self.nodes = {}            # 在线节点：编号 -> Node
        self.waiting = {}          # 等待队列：编号 -> Task，字典保持入队顺序
        self.active = {}           # 活动会话：编号 -> Task
        self.outcome = {}          # 见过的任务：编号 -> None（未结束）或终态名称
        self.children = {}         # 依赖索引：前驱编号 -> 等它的任务编号
        self.known = {}            # 注册过的全部节点，含已下线的
        self.cursor = 0            # 轮询游标，等于累计派发次数
        self.spent = 0             # 累计派发费用
        self.skill_starts = {}     # 每种能力的累计派发次数
        self.rng = random.Random(42)

    def step(self, event):
        """处理一个事件，返回动作列表：先终态动作，后派发动作。"""
        now, kind = event["time"], event["type"]
        if kind == "discover":
            return [["found", self._match(event["skill"], event["target"])]]
        actions = self._expire(now)
        getattr(self, "_on_" + kind)(event, now, actions)
        self._dispatch(event.get("mode", "custom"), now, actions)
        return actions

    def snapshot(self):
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": {key: task.node for key, task in self.active.items()},
        }

    # ---- 事件处理 ----

    def _on_tick(self, event, now, actions):
        """到期任务已在 step 开头清理。"""

    def _on_register(self, event, now, actions):
        info = event["agent"]
        key = info["id"]
        if key in self.nodes:
            self.nodes[key].settle(now)
        if key in self.known:
            self.known[key].update(info, now)
        else:
            self.known[key] = Node(info, now)
        self.nodes[key] = self.known[key]

    def _on_offline(self, event, now, actions):
        node = self.nodes.pop(event["id"], None)
        if node is None:
            return
        node.settle(now)
        node.busy = 0
        for task in [t for t in self.active.values() if t.node == node.id]:
            node.used -= task.finish - now      # 没做完的部分不算占用
            del self.active[task.id]
            task.node = None
            self.waiting[task.id] = task

    def _on_request(self, event, now, actions):
        task = Task(event["task"], now)
        if task.id in self.outcome:
            return
        self.outcome[task.id] = None
        self.waiting[task.id] = task
        if task.deadline <= now:
            self._finish(task.id, "expire", actions)
        elif not self._match(task.skill, task.target) or any(
                self.outcome.get(d) not in (None, "result") for d in task.deps):
            self._finish(task.id, "reject", actions)
        else:
            for d in task.deps:
                self.children.setdefault(d, []).append(task.id)

    def _on_done(self, event, now, actions):
        """节点编号对不上，或早于本次派发的预计完成时刻，都是以前某次执行的旧回执。"""
        task = self.active.get(event["id"])
        if task and task.node == event["agent"] and now >= task.finish:
            self._finish(task.id, "result", actions)

    def _on_cancel(self, event, now, actions):
        if event["id"] in self.waiting or event["id"] in self.active:
            self._finish(event["id"], "cancelled", actions)

    # ---- 状态维护 ----

    def _match(self, skill, target):
        return sorted(n.id for n in self.nodes.values()
                      if skill in n.skills and target in (None, n.id))

    def _expire(self, now):
        actions = []
        for table in (self.active, self.waiting):
            for key in [k for k, t in table.items() if t.deadline <= now]:
                if key in table:            # 可能刚随到期的前驱一起被拒绝
                    self._finish(key, "expire", actions)
        return actions

    def _finish(self, key, name, actions):
        """任务进入终态，归还并发位。没有成功的任务，后继逐级拒绝。"""
        task = self.active.pop(key, None) or self.waiting.pop(key)
        if task.node is not None:
            self.nodes[task.node].busy -= 1
            task.node = None
        self.outcome[key] = name
        actions.append([name, key])
        blocked = [] if name == "result" else [key]
        for failed in blocked:              # 边遍历边追加，相当于广度优先
            for child in self.children.pop(failed, []):
                if child in self.waiting:
                    del self.waiting[child]
                    self.outcome[child] = "reject"
                    actions.append(["reject", child])
                    blocked.append(child)

    # ---- 调度 ----

    def _ready(self, task):
        return all(self.outcome.get(d) == "result" for d in task.deps)

    def _free_nodes(self, task):
        return [n for n in self.nodes.values()
                if task.skill in n.skills and n.busy < n.capacity
                and task.target in (None, n.id)]

    def _dispatch(self, mode, now, actions):
        """按入队顺序逐个尝试，跳过前驱未完成或暂时没有空位的任务。"""
        ready = [t for t in self.waiting.values() if self._ready(t)]
        if mode == "custom":
            groups = {}
            for task in ready:
                groups.setdefault(task.skill, []).append(task)
            for skill, tasks in groups.items():
                self._dispatch_custom(skill, tasks, now, actions)
            return
        for task in ready:
            free = [dict(id=n.id, busy=n.busy, capacity=n.capacity)
                    for n in self._free_nodes(task)]
            picked = choose(free, mode, self.cursor, self.rng)
            if picked:
                self._start(task, self.nodes[picked["id"]], now, actions)

    def _start(self, task, node, now, actions):
        del self.waiting[task.id]
        self.active[task.id] = task
        task.node = node.id
        task.finish = now + node.delay
        node.busy += 1
        node.used += node.delay
        self.cursor += 1
        self.spent += node.cost
        self.skill_starts[task.skill] = self.skill_starts.get(task.skill, 0) + 1
        actions.append(["start", task.id, node.id])

    # ---- custom 策略：按对 P 的边际影响排计划 ----

    def _dispatch_custom(self, skill, tasks, now, actions):
        """为同一能力的就绪任务排一份计划，只执行其中现在就能开始的部分。

        忙节点也参加比较。计划里要等的任务不发动作，等占用它的任务结束或
        节点上下线时，会有新事件触发重排，所以不会一直等下去。
        """
        pool = [n for n in self.nodes.values() if skill in n.skills and n.capacity > 0]
        if not any(n.busy < n.capacity for n in pool):
            return
        fastest = min(n.delay for n in pool)
        tasks = [t for t in tasks if now + fastest < t.deadline]
        tasks.sort(key=lambda t: t.deadline)            # 先到期的先排
        kept = [t for t in tasks if not t.shed]
        price, fair = self._price(), self._fair_gain(skill, pool, now)
        while True:
            plan, missed = self._plan(kept, pool, price, fair, now)
            if missed is None:
                break
            # 排不下就说明过载。放弃允许时长最短的一个，把并发位留给其余任务。
            drop = min(kept[:missed + 1], key=lambda t: (t.window * self._followers(t), t.id))
            drop.shed = True
            kept.remove(drop)
        # 放弃的任务留在队列里，计划之外还有空位时再做。
        for task, node, start in plan:
            if start <= now and node.busy < node.capacity:
                self._start(task, node, now, actions)
        for task in tasks:
            if task.shed:
                spare = [n for n in pool if n.busy < n.capacity
                         and task.target in (None, n.id) and now + n.delay < task.deadline]
                if spare:
                    self._start(task, min(spare, key=lambda n: (n.delay, n.id)), now, actions)

    def _plan(self, tasks, pool, price, fair, now):
        """逐个把任务放到代价最小的并发位。返回计划，以及第一个来不及完成的任务下标。"""
        slots = {}
        for node in pool:       # 每个并发位最早何时空出来
            times = [max(now, t.finish) for t in self.active.values() if t.node == node.id]
            times += [now] * (node.capacity - node.busy)
            slots[node.id] = sorted(times)[-node.capacity:]
        plan = []
        for index, task in enumerate(tasks):
            best = None
            for node in pool:
                finish = slots[node.id][0] + node.delay
                if task.target not in (None, node.id) or finish >= task.deadline:
                    continue
                loss = (LATENCY_WEIGHT * self._followers(task) * (finish - now) / task.window
                        + price * node.cost - FAIR_WEIGHT * fair[node.id])
                if best is None or (loss, node.id) < best[:2]:
                    best = (loss, node.id, node, finish)
            if best is None:
                return plan, index
            node, finish = best[2:]
            plan.append((task, node, heapq.heapreplace(slots[node.id], finish)))
        return plan, None

    def _followers(self, task):
        """自己加上直接等它的任务数。前驱晚完成一秒，后继也跟着晚一秒。"""
        return 1 + len(self.children.get(task.id, ()))

    def _price(self):
        """费用每多 1，P 的分子减少多少。均价降到 3.5 以下就不再考虑费用。"""
        quoted = sum(n.cost for n in self.nodes.values()) / len(self.nodes)
        average = (self.spent + WARMUP * quoted) / (self.cursor + WARMUP)
        share = min(1.0, max(0.0, average - (COST_REFERENCE - 0.5)))
        return share * COST_WEIGHT / max(COST_REFERENCE, average) ** 2

    def _fair_gain(self, skill, pool, now):
        """各节点再接一个任务时，本能力组 Jain 指数的变化，乘以组内累计派发次数。"""
        size, count = len(pool), self.skill_starts.get(skill, 0) + 1
        load = {n.id: n.used / n.capacity_time(now) for n in pool}
        total, square = sum(load.values()), sum(x * x for x in load.values())
        current = jain(total, square, size)
        gain = {}
        for node in pool:
            old = load[node.id]
            new = old + node.delay / node.capacity_time(now)
            after = jain(total - old + new, square - old ** 2 + new ** 2, size)
            gain[node.id] = count * (after - current)
        return gain
