"""AgentSwitch 应用层任务交换机。

只使用 Python 3.12 标准库和教师提供的 baselines.py。
协议见 PROTOCOL.md，设计规格见 docs/SPEC.md。
"""

import random

from baselines import choose


class Switch:
    """在有限并发容量下按能力或目标节点调度任务，并处理故障与超时。"""

    def __init__(self):
        self.nodes = {}
        self.tasks = {}
        self.seen = set()
        self.completed = set()
        self.waiting = []
        self.active = {}
        self.cursor = 0
        self.rng = random.Random(42)
        self._seq = 0

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------
    def step(self, event):
        """处理当前事件，返回动作列表；没有动作时返回空列表。"""
        kind = event.get("type")
        if kind == "register":
            return self._register(event)
        if kind == "offline":
            return self._offline(event)
        if kind == "discover":
            return self._discover(event)
        if kind == "request":
            return self._request(event)
        if kind == "done":
            return self._done(event)
        if kind == "cancel":
            return self._cancel(event)
        if kind == "tick":
            return self._tick(event)
        return []

    def snapshot(self):
        """返回当前状态：在线节点、等待队列和活动任务映射。"""
        online = sorted(
            node_id for node_id, node in self.nodes.items() if node["online"]
        )
        return {
            "online": online,
            "waiting": list(self.waiting),
            "active": dict(self.active),
        }

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------
    def _register(self, event):
        agent = event["agent"]
        node_id = agent["id"]
        node = self.nodes.get(node_id)
        if node is None:
            node = {"id": node_id, "busy": 0}
            self.nodes[node_id] = node
        # 重复注册更新属性，但保留当前已占用的并发位。
        node["skills"] = set(agent.get("skills") or ())
        node["capacity"] = int(agent.get("capacity", 1))
        node["delay"] = agent.get("delay", 0)
        node["cost"] = agent.get("cost", 0)
        node["online"] = True
        return self._schedule(event.get("time", 0))

    def _offline(self, event):
        node_id = event["id"]
        node = self.nodes.get(node_id)
        if node is None or not node["online"]:
            return []
        node["online"] = False
        requeued = [
            task_id
            for task_id, executor in self.active.items()
            if executor == node_id
        ]
        for task_id in requeued:
            task = self.tasks[task_id]
            self.active.pop(task_id, None)
            task["executor"] = None
            task["state"] = "waiting"
            self._enqueue(task)
        node["busy"] = 0
        # 故障任务可立即改派到其他可用节点。
        return self._schedule(event.get("time", 0))

    def _discover(self, event):
        skill = event.get("skill")
        target = event.get("target")
        ids = sorted(
            node_id
            for node_id, node in self.nodes.items()
            if node["online"]
            and skill in node["skills"]
            and (target is None or node_id == target)
        )
        return [["found", ids]]

    def _request(self, event):
        raw = event["task"]
        task_id = raw["id"]
        if task_id in self.seen:
            return []
        self.seen.add(task_id)
        now = event.get("time", 0)
        task = {
            "id": task_id,
            "skill": raw.get("skill"),
            "deadline": raw.get("deadline"),
            "deps": list(raw.get("deps") or ()),
            "target": raw.get("target"),
            "arrival": now,
            "mode": event.get("mode", "custom"),
            "seq": self._seq,
            "state": "waiting",
            "executor": None,
        }
        self._seq += 1
        self.tasks[task_id] = task

        if task["deadline"] is not None and task["deadline"] <= now:
            task["state"] = "rejected"
            return [["reject", task_id]]

        skill = task["skill"]
        target = task["target"]
        has_match = any(
            node["online"]
            and skill in node["skills"]
            and (target is None or node_id == target)
            for node_id, node in self.nodes.items()
        )
        if not has_match:
            task["state"] = "rejected"
            return [["reject", task_id]]

        self._enqueue(task)
        return self._schedule(now)

    def _done(self, event):
        task_id = event.get("id")
        task = self.tasks.get(task_id)
        agent_id = event.get("agent")
        if (
            task is None
            or task["state"] != "active"
            or task["executor"] != agent_id
        ):
            return []

        now = event.get("time", 0)
        self._release(task)
        if now >= task["deadline"]:
            task["state"] = "expired"
            return [["expire", task_id]] + self._schedule(now)

        task["state"] = "delivered"
        self.completed.add(task_id)
        return [["result", task_id]] + self._schedule(now)

    def _cancel(self, event):
        task_id = event.get("id")
        task = self.tasks.get(task_id)
        if task is None or task["state"] not in ("waiting", "active"):
            return []

        if task["state"] == "active":
            self._release(task)
        else:
            try:
                self.waiting.remove(task_id)
            except ValueError:
                pass
        task["state"] = "cancelled"
        return [["cancelled", task_id]] + self._schedule(event.get("time", 0))

    def _tick(self, event):
        now = event.get("time", 0)
        due = [
            task
            for task in self.tasks.values()
            if task["state"] in ("waiting", "active")
            and task["deadline"] is not None
            and task["deadline"] <= now
        ]
        due.sort(key=lambda task: (task["arrival"], task["seq"]))
        actions = []
        for task in due:
            task_id = task["id"]
            if task["state"] == "active":
                self._release(task)
            else:
                try:
                    self.waiting.remove(task_id)
                except ValueError:
                    pass
            task["state"] = "expired"
            actions.append(["expire", task_id])
        return actions + self._schedule(now)

    # ------------------------------------------------------------------
    # 调度与状态辅助
    # ------------------------------------------------------------------
    def _enqueue(self, task):
        """按到达顺序（同刻按登记顺序）放入等待队列。"""
        key = (task["arrival"], task["seq"])
        index = len(self.waiting)
        while index > 0:
            previous = self.tasks[self.waiting[index - 1]]
            if (previous["arrival"], previous["seq"]) <= key:
                break
            index -= 1
        self.waiting.insert(index, task["id"])

    def _available_nodes(self, task):
        """返回在线、技能匹配、目标匹配且仍有空闲并发位的节点。"""
        skill = task["skill"]
        target = task["target"]
        return [
            node
            for node_id, node in self.nodes.items()
            if node["online"]
            and skill in node["skills"]
            and (target is None or node_id == target)
            and node["busy"] < node["capacity"]
        ]

    def _choose(self, task, candidates, now):
        mode = task["mode"]
        if mode == "custom":
            viable = [
                node
                for node in candidates
                if now + node["delay"] < task["deadline"]
            ]
            if not viable:
                return None
            return min(
                viable,
                key=lambda node: (
                    node["busy"] / node["capacity"],
                    node["delay"],
                    node["cost"],
                    node["id"],
                ),
            )
        return choose(candidates, mode, self.cursor, self.rng)

    def _schedule(self, now):
        """按等待顺序派发可执行任务，返回本轮的 start 动作。"""
        actions = []
        index = 0
        while index < len(self.waiting):
            task_id = self.waiting[index]
            task = self.tasks.get(task_id)
            if task is None or task["state"] != "waiting":
                self.waiting.pop(index)
                continue
            if task["deadline"] is not None and now >= task["deadline"]:
                index += 1
                continue
            if not self.completed.issuperset(task["deps"]):
                index += 1
                continue
            candidates = self._available_nodes(task)
            if not candidates:
                index += 1
                continue
            node = self._choose(task, candidates, now)
            if node is None:
                index += 1
                continue
            self.waiting.pop(index)
            self._start(task, node)
            actions.append(["start", task_id, node["id"]])
        return actions

    def _start(self, task, node):
        node["busy"] += 1
        task["state"] = "active"
        task["executor"] = node["id"]
        self.active[task["id"]] = node["id"]
        self.cursor += 1

    def _release(self, task):
        executor = task.get("executor")
        if executor is None:
            return
        node = self.nodes.get(executor)
        if node is not None:
            node["busy"] = max(0, node["busy"] - 1)
        self.active.pop(task["id"], None)
        task["executor"] = None
