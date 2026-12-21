"""使用 Python 3.12 标准库和教师基准策略的事件驱动交换机。"""

import random

from baselines import choose


class Switch:
    def __init__(self):
        self._nodes = {}
        self._tasks = {}
        self._active = {}
        self._completed = set()
        self._sequence = 0
        self._cursor = 0
        self._rng = random.Random(42)
        self._now = 0

    def step(self, event):
        """处理当前事件并返回动作列表。"""
        kind = event.get("type")
        self._now = event.get("time", self._now)
        mode = event.get("mode", "static")
        actions = []

        if kind == "register":
            agent = event["agent"]
            agent_id = agent["id"]
            previous = self._nodes.get(agent_id)
            node = dict(agent)
            node["busy"] = previous["busy"] if previous else 0
            self._nodes[agent_id] = node

        elif kind == "offline":
            agent_id = event["id"]
            self._nodes.pop(agent_id, None)
            for task_id, run in list(self._active.items()):
                if run["agent"] == agent_id:
                    del self._active[task_id]
                    self._tasks[task_id]["state"] = "waiting"

        elif kind == "discover":
            skill = event["skill"]
            target = event.get("target")
            found = sorted(
                agent_id
                for agent_id, node in self._nodes.items()
                if skill in node["skills"] and target in (None, agent_id)
            )
            return [["found", found]]

        elif kind == "request":
            task = event["task"]
            task_id = task["id"]
            if task_id in self._tasks:
                return []
            self._sequence += 1
            self._tasks[task_id] = {
                "data": dict(task),
                "sequence": self._sequence,
                "state": "waiting",
            }
            if not self._matching_nodes(task):
                self._tasks[task_id]["state"] = "rejected"
                actions.append(["reject", task_id])

        elif kind == "done":
            task_id = event["id"]
            run = self._active.get(task_id)
            if run and run["agent"] == event.get("agent"):
                self._release(task_id, "completed")
                self._completed.add(task_id)
                actions.append(["result", task_id])

        elif kind == "tick":
            due = []
            if "id" in event:
                task_id = event["id"]
                record = self._tasks.get(task_id)
                if record and record["state"] in ("waiting", "active"):
                    if self._now >= record["data"]["deadline"]:
                        due.append(task_id)
            else:
                due = [
                    task_id
                    for task_id, record in self._tasks.items()
                    if record["state"] in ("waiting", "active")
                    and self._now >= record["data"]["deadline"]
                ]
                due.sort(key=lambda task_id: self._tasks[task_id]["sequence"])
            for task_id in due:
                self._release(task_id, "expired")
                actions.append(["expire", task_id])

        elif kind == "cancel":
            task_id = event["id"]
            record = self._tasks.get(task_id)
            if record and record["state"] in ("waiting", "active"):
                self._release(task_id, "cancelled")
                actions.append(["cancelled", task_id])

        elif kind == "snapshot":
            return self.snapshot()

        actions.extend(self._dispatch(mode))
        return actions

    def snapshot(self):
        """返回在线节点、等待任务和执行任务的快照。"""
        waiting = sorted(
            (
                task_id
                for task_id, record in self._tasks.items()
                if record["state"] == "waiting"
            ),
            key=lambda task_id: self._tasks[task_id]["sequence"],
        )
        return {
            "online": sorted(self._nodes),
            "waiting": waiting,
            "active": {
                task_id: run["agent"] for task_id, run in self._active.items()
            },
        }

    def _matching_nodes(self, task):
        target = task.get("target")
        return [
            node
            for agent_id, node in self._nodes.items()
            if task["skill"] in node["skills"] and target in (None, agent_id)
        ]

    def _dispatch(self, mode):
        actions = []
        waiting = sorted(
            (
                task_id
                for task_id, record in self._tasks.items()
                if record["state"] == "waiting"
            ),
            key=lambda task_id: self._tasks[task_id]["sequence"],
        )
        for task_id in waiting:
            record = self._tasks[task_id]
            task = record["data"]
            if self._now >= task["deadline"]:
                continue
            if not self._completed.issuperset(task.get("deps", [])):
                continue
            candidates = [
                node
                for node in self._matching_nodes(task)
                if node["busy"] < node["capacity"]
            ]
            if not candidates:
                continue
            node = self._select(candidates, mode)
            node["busy"] += 1
            record["state"] = "active"
            self._active[task_id] = {"agent": node["id"]}
            actions.append(["start", task_id, node["id"]])
            self._cursor += 1
        return actions

    def _select(self, candidates, mode):
        pool = sorted(candidates, key=lambda node: node["id"])
        if mode == "custom":
            max_delay = max(node["delay"] for node in pool)
            max_cost = max(node["cost"] for node in pool)

            def score(node):
                load = node["busy"] / node["capacity"]
                delay = node["delay"] / max(1, max_delay)
                cost = node["cost"] / max(1, max_cost)
                return (0.35 * load + 0.4 * delay + 0.25 * cost, node["id"])

            return min(pool, key=score)
        return choose(pool, mode, self._cursor, self._rng)

    def _release(self, task_id, state):
        run = self._active.pop(task_id, None)
        if run:
            node = self._nodes.get(run["agent"])
            if node:
                node["busy"] -= 1
        self._tasks[task_id]["state"] = state
