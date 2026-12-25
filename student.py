"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。"""

import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.waiting = []
        self.active = {}
        self.tasks = {}
        self.completed = set()
        self.known = set()
        self.cursor = 0
        self.rng = random.Random(42)

    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        kind = event["type"]
        now = event.get("time", 0)

        if kind == "register":
            agent = event["agent"]
            old = self.nodes.get(agent["id"])
            busy = old["busy"] if old else 0
            node = dict(agent)
            node["busy"] = busy
            self.nodes[agent["id"]] = node
            return self._schedule(event.get("mode", "custom"), now)

        if kind == "offline":
            node_id = event["id"]
            self.nodes.pop(node_id, None)
            requeued = []
            for task_id, active_node in list(self.active.items()):
                if active_node == node_id:
                    task = self.tasks[task_id]
                    requeued.append(task)
                    del self.active[task_id]
            for task in requeued:
                self.waiting.append(task)
            return self._schedule(event.get("mode", "custom"), now)

        if kind == "discover":
            skill = event["skill"]
            target = event.get("target")
            found = []
            for node_id, node in sorted(self.nodes.items(), key=lambda item: item[0]):
                if target not in (None, node_id):
                    continue
                if skill in node["skills"]:
                    found.append(node_id)
            return [["found", found]]

        if kind == "request":
            task = event["task"]
            task_id = task["id"]
            if task_id in self.known:
                return []
            self.known.add(task_id)
            self.tasks[task_id] = task

            candidates = self._matching_nodes(task)
            if not candidates:
                del self.tasks[task_id]
                self.known.add(task_id)
                return [["reject", task_id]]

            self.waiting.append(task)
            return self._schedule(event.get("mode", "custom"), now)

        if kind == "done":
            task_id = event["id"]
            node_id = event.get("agent")
            if self.active.get(task_id) != node_id:
                return []

            del self.active[task_id]
            node = self.nodes.get(node_id)
            if node:
                node["busy"] = max(0, node["busy"] - 1)
            self.completed.add(task_id)
            del self.tasks[task_id]
            actions = [["result", task_id]]
            actions.extend(self._schedule(event.get("mode", "custom"), now))
            return actions

        if kind == "cancel":
            task_id = event["id"]
            task = self.tasks.get(task_id)
            if task is None:
                return []

            if task_id in self.active:
                node_id = self.active.pop(task_id)
                node = self.nodes.get(node_id)
                if node:
                    node["busy"] = max(0, node["busy"] - 1)
            else:
                self.waiting = [item for item in self.waiting if item["id"] != task_id]

            del self.tasks[task_id]
            actions = [["cancelled", task_id]]
            actions.extend(self._schedule(event.get("mode", "custom"), now))
            return actions

        if kind == "tick":
            actions = []
            expired = []

            for task in list(self.waiting):
                if task["deadline"] <= now:
                    expired.append(task)
                    self.waiting = [item for item in self.waiting if item is not task]
                    del self.tasks[task["id"]]

            for task_id, node_id in list(self.active.items()):
                task = self.tasks.get(task_id)
                if task and task["deadline"] <= now:
                    node = self.nodes.get(node_id)
                    if node:
                        node["busy"] = max(0, node["busy"] - 1)
                    del self.active[task_id]
                    del self.tasks[task_id]
                    expired.append(task)

            for task in sorted(expired, key=lambda item: item["deadline"]):
                actions.append(["expire", task["id"]])
            actions.extend(self._schedule(event.get("mode", "custom"), now))
            return actions

        return []

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        waiting = [task["id"] for task in self.waiting]
        active = dict(sorted(self.active.items()))
        online = sorted(self.nodes)
        return {"online": online, "waiting": waiting, "active": active}

    def _matching_nodes(self, task):
        result = []
        target = task.get("target")
        for node_id, node in self.nodes.items():
            if target is not None and node_id != target:
                continue
            if task["skill"] in node["skills"]:
                result.append(node)
        return result

    def _available(self, task):
        available = []
        target = task.get("target")
        for node_id, node in self.nodes.items():
            if target is not None and node_id != target:
                continue
            if task["skill"] not in node["skills"]:
                continue
            if node["busy"] < node["capacity"]:
                available.append(dict(node))
        return available

    def _choose(self, candidates, mode):
        if not candidates:
            return None
        if mode == "random":
            return choose(candidates, "random", self.cursor, self.rng)
        if mode == "round_robin":
            chosen = choose(candidates, "round_robin", self.cursor, self.rng)
            if chosen:
                self.cursor += 1
            return chosen
        if mode == "least_load":
            return choose(candidates, "least_load", self.cursor, self.rng)
        if mode == "static":
            return choose(candidates, "static", self.cursor, self.rng)

        # 自主策略：优先低负载，同时兼顾延迟、成本和节点稳定性。
        return min(candidates, key=lambda node: (
            node["busy"] / node["capacity"],
            node["delay"] / max(1, node["capacity"] - node["busy"]),
            node["cost"],
            node["id"],
        ))

    def _schedule(self, mode, now):
        actions = []
        remaining = []

        for task in self.waiting:
            task_id = task["id"]
            if task_id not in self.tasks:
                continue
            if now >= task["deadline"]:
                del self.tasks[task_id]
                actions.append(["expire", task_id])
                continue
            if not set(task.get("deps", [])).issubset(self.completed):
                remaining.append(task)
                continue

            candidates = self._available(task)
            if not candidates:
                if not self._matching_nodes(task):
                    del self.tasks[task_id]
                    actions.append(["reject", task_id])
                else:
                    remaining.append(task)
                continue

            chosen = self._choose(candidates, mode)
            if chosen is None:
                remaining.append(task)
                continue

            node_id = chosen["id"]
            node = self.nodes[node_id]
            node["busy"] += 1
            self.active[task_id] = node_id
            actions.append(["start", task_id, node_id])

        self.waiting = remaining
        return actions
