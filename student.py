"""AgentSwitch 的应用层任务交换实现。

仅依赖 Python 标准库和课程提供的 baselines。交换机只根据已经收到的事件
维护状态；仿真器另行计算完成、费用和公平性。
"""

import random

from baselines import choose


class _Node:
    __slots__ = (
        "id", "skills", "capacity", "delay", "cost", "busy",
    )

    def __init__(self, data):
        self.id = data["id"]
        self.skills = tuple(data.get("skills", ()))
        self.capacity = data["capacity"]
        self.delay = data["delay"]
        self.cost = data["cost"]
        self.busy = 0

    def update(self, data):
        self.skills = tuple(data.get("skills", ()))
        self.capacity = data["capacity"]
        self.delay = data["delay"]
        self.cost = data["cost"]

class _Task:
    __slots__ = (
        "id", "skill", "deadline", "deps", "target", "seq",
        "state", "agent", "finish",
    )

    def __init__(self, data, seq):
        self.id = data["id"]
        self.skill = data["skill"]
        self.deadline = data["deadline"]
        self.deps = tuple(data.get("deps") or ())
        self.target = data.get("target")
        self.seq = seq
        self.state = "new"
        self.agent = None
        self.finish = None


class Switch:
    """集中式任务交换机。时间、费用和成功与否由外部仿真器判定。"""

    # custom 策略的参数集中在类属性中，便于对照实验时单独调整。
    LATENCY_WEIGHT = 1.0
    COST_WEIGHT = 0.20
    BALANCE_WEIGHT = 0.80

    def __init__(self):
        self.nodes = {}
        self.live = {}
        self.active = {}
        self.waiting = []
        self.seen = set()
        self.completed = set()
        self.sequence = 0
        self.cursor = 0
        self.rng = random.Random(42)
        self.mode = "static"
        self.total_cost = 0
        self.successes = 0
        self.dispatches = 0

    # ---------- 查询与内部记账 ----------

    def snapshot(self):
        active = {
            key: task.agent
            for key, task in sorted(self.active.items(), key=lambda item: item[1].seq)
        }
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": active,
        }

    def _offer(self, node, task):
        return {
            "id": node.id,
            "capacity": node.capacity,
            "delay": node.delay,
            "cost": node.cost,
            "busy": node.busy,
            "task": task,
        }

    def _matches(self, node, task):
        if task.skill not in node.skills:
            return False
        return task.target is None or node.id == task.target

    def _ready(self, task):
        return all(dep in self.completed for dep in task.deps)

    def _finish_result(self, task, success):
        """结束任务并归还活动会话的并发位；成功时累计已交付数。"""
        if task.state == "active":
            node = self.nodes.get(task.agent)
            if node is not None:
                if node.busy > 0:
                    node.busy -= 1
                if success:
                    self.successes += 1
            self.active.pop(task.id, None)
            task.agent = None
        elif task.state == "waiting":
            try:
                self.waiting.remove(task.id)
            except ValueError:
                pass
        task.state = "finished"

    # ---------- 事件处理 ----------

    def step(self, event):
        """处理一个事件，先结算到期，再处理本事件，最后调度等待队列。"""
        now = event.get("time", 0)
        self.mode = event.get("mode", self.mode)
        actions = self._expire_due(now)
        kind = event.get("type")
        if kind == "register":
            self._register(event["agent"])
        elif kind == "offline":
            self._offline(event.get("id"))
        elif kind == "discover":
            actions.append(self._discover(event.get("skill"), event.get("target")))
        elif kind == "request":
            action = self._request(event["task"], now)
            if action is not None:
                actions.append(action)
        elif kind == "done":
            action = self._done(event.get("id"), event.get("agent"), now)
            if action is not None:
                actions.append(action)
        elif kind == "cancel":
            action = self._cancel_request(event.get("id"), now)
            if action is not None:
                actions.append(action)
        # tick 的到期检查已由 _expire_due 完成。查询也可能遇到时间推进，
        # 因此结算后同样要补派等待任务。
        actions.extend(self._dispatch(now))
        return actions

    def _expire_due(self, now):
        due = [
            task for task in self.live.values()
            if task.deadline <= now
        ]
        due.sort(key=lambda task: task.seq)
        actions = []
        for task in due:
            if task.state not in ("waiting", "active"):
                continue
            self._finish_result(task, False)
            self.live.pop(task.id, None)
            actions.append(["expire", task.id])
        return actions

    def _register(self, data):
        node = self.nodes.get(data["id"])
        if node is None:
            self.nodes[data["id"]] = _Node(data)
        else:
            # 同一节点重注册只更新报价，正在占用的并发位不变。
            node.update(data)

    def _offline(self, node_id):
        node = self.nodes.pop(node_id, None)
        if node is None:
            return
        node.busy = 0
        affected = [
            task for task in self.active.values()
            if task.agent == node_id
        ]
        affected.sort(key=lambda task: task.seq)
        for task in affected:
            self.active.pop(task.id, None)
            task.state = "waiting"
            task.agent = None
            self.waiting.append(task.id)
        if affected:
            order = {task.id: task.seq for task in self.live.values()}
            self.waiting.sort(key=order.__getitem__)

    def _discover(self, skill, target):
        found = sorted(
            node_id for node_id, node in self.nodes.items()
            if skill in node.skills and (target is None or node_id == target)
        )
        return ["found", found]

    def _request(self, data, now):
        task_id = data["id"]
        if task_id in self.seen:
            return None
        self.seen.add(task_id)
        self.sequence += 1
        task = _Task(data, self.sequence)
        if task.deadline <= now:
            task.state = "finished"
            return ["expire", task_id]
        online = [
            node for node in self.nodes.values()
            if task.skill in node.skills
            and (task.target is None or node.id == task.target)
        ]
        if not online:
            task.state = "finished"
            return ["reject", task_id]
        task.state = "waiting"
        self.live[task_id] = task
        self.waiting.append(task_id)
        return None

    def _done(self, task_id, agent, now):
        task = self.live.get(task_id)
        if task is None or task.state != "active" or task.agent != agent:
            return None
        # 回执最早只能在预计完成时刻到达；公开用例允许它稍晚到达。
        if now < task.finish:
            return None
        self._finish_result(task, True)
        self.completed.add(task_id)
        self.live.pop(task_id, None)
        return ["result", task_id]

    def _cancel_request(self, task_id, now):
        task = self.live.get(task_id)
        if task is None:
            return None
        self._finish_result(task, False)
        self.live.pop(task_id, None)
        return ["cancelled", task_id]

    # ---------- 选路与派发 ----------

    def _available(self, task):
        return [
            node for node in self.nodes.values()
            if self._matches(node, task) and node.busy < node.capacity
        ]

    def _dispatch(self, now):
        actions = []
        for task_id in list(self.waiting):
            task = self.live.get(task_id)
            if task is None or task.state != "waiting" or not self._ready(task):
                continue
            candidates = self._available(task)
            if not candidates:
                continue
            if self.mode == "custom":
                candidates = [node for node in candidates if now + node.delay < task.deadline]
                if not candidates:
                    continue
                node = self._custom_choice(candidates, task, now)
            elif self.mode == "least_load":
                node = min(
                    candidates,
                    key=lambda item: (item.busy / item.capacity, item.id),
                )
            elif self.mode == "round_robin":
                pool = sorted(candidates, key=lambda item: item.id)
                node = pool[self.cursor % len(pool)]
                self.cursor += 1
            else:
                node = choose(
                    [self._offer(item, task) for item in candidates],
                    self.mode, self.cursor, self.rng,
                )
                node = self.nodes[node["id"]]
            self._start(task, node, now)
            actions.append(["start", task_id, node.id])
        return actions

    def _start(self, task, node, now):
        self.waiting.remove(task.id)
        task.state = "active"
        task.agent = node.id
        task.finish = now + node.delay
        self.active[task.id] = task
        node.busy += 1
        self.total_cost += node.cost
        self.dispatches += 1

    def _custom_choice(self, candidates, task, now):
        """期限可行的基础上，兼顾剩余时间、费用和当下负载。"""
        window = max(1e-9, task.deadline - now)
        reference_cost = max(1.0, self.total_cost / max(1, self.successes))
        best = None
        best_key = None
        for node in candidates:
            load = node.busy / max(1, node.capacity)
            speed = self.LATENCY_WEIGHT * node.delay / window
            cost = self.COST_WEIGHT * node.cost / reference_cost
            balance = self.BALANCE_WEIGHT * load
            score = speed + cost + balance
            key = (score, node.id)
            if best_key is None or key < best_key:
                best_key = key
                best = node
        return best
