"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。"""

import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.waiting = []
        self.active = {}
        self.live = {}
        self.completed = set()
        self.arrival = {}
        self.serial = 0
        self.cursor = 0
        self.rng = random.Random(42)

    def step(self, event):
        kind = event["type"]
        now = event.get("time", 0)

        if kind == "register":
            agent = dict(event["agent"])
            agent_id = agent["id"]
            busy = sum(1 for node in self.active.values() if node == agent_id)
            agent["busy"] = busy
            self.nodes[agent_id] = agent
            return self._schedule(event.get("mode", "custom"))

        if kind == "offline":
            node_id = event["id"]
            agent = self.nodes.pop(node_id, None)
            if agent is not None:
                moved = [task_id for task_id, owner in self.active.items()
                         if owner == node_id]
                for task_id in moved:
                    del self.active[task_id]
                    if task_id not in self.waiting:
                        self.waiting.append(task_id)
            return self._schedule(event.get("mode", "custom"))

        if kind == "discover":
            skill = event.get("skill")
            target = event.get("target")
            found = []
            for node_id, agent in self.nodes.items():
                if target is not None and node_id != target:
                    continue
                if skill is not None and skill not in agent["skills"]:
                    continue
                found.append(node_id)
            return [["found", sorted(found)]]

        if kind == "request":
            task = dict(event["task"])
            task_id = task["id"]
            if task_id in self.live:
                return []
            self.serial += 1
            self.live[task_id] = task
            self.arrival[task_id] = self.serial
            return self._enqueue_or_dispatch(task, event.get("mode", "custom"))

        if kind == "done":
            task_id = event["id"]
            owner = event["agent"]
            if (task_id not in self.live or task_id not in self.active
                    or self.active[task_id] != owner):
                return []
            del self.active[task_id]
            task = self.live.pop(task_id)
            self.completed.add(task_id)
            actions = [["result", task_id]]
            actions.extend(self._schedule(event.get("mode", "custom")))
            return actions

        if kind == "cancel":
            task_id = event["id"]
            if task_id not in self.live:
                return []
            self.live.pop(task_id)
            self.active.pop(task_id, None)
            if task_id in self.waiting:
                self.waiting.remove(task_id)
            actions = [["cancelled", task_id]]
            actions.extend(self._schedule(event.get("mode", "custom")))
            return actions

        if kind == "tick":
            candidates = list(self.live)
            expired = []
            for candidate in candidates:
                task = self.live.get(candidate)
                if task is not None and now >= task["deadline"]:
                    expired.append(candidate)
            actions = []
            for candidate in expired:
                self.live.pop(candidate, None)
                self.active.pop(candidate, None)
                if candidate in self.waiting:
                    self.waiting.remove(candidate)
                actions.append(["expire", candidate])
            actions.extend(self._schedule(event.get("mode", "custom")))
            return actions

        return []

    def snapshot(self):
        waiting = sorted(self.waiting, key=lambda task_id: self.arrival.get(task_id, 0))
        active = {task_id: self.active[task_id]
                  for task_id in sorted(self.active)}
        return {
            "online": sorted(self.nodes),
            "waiting": waiting,
            "active": active,
        }

    def _can_route(self, task):
        target = task.get("target")
        if target is not None:
            agent = self.nodes.get(target)
            if agent is None or task["skill"] not in agent["skills"]:
                return False
            return True
        return any(task["skill"] in agent["skills"] for agent in self.nodes.values())

    def _busy(self, node_id):
        return sum(1 for owner in self.active.values() if owner == node_id)

    def _eligible(self, task):
        result = []
        target = task.get("target")
        for node_id, agent in self.nodes.items():
            if target is not None and node_id != target:
                continue
            if task["skill"] not in agent["skills"]:
                continue
            busy = self._busy(node_id)
            if busy < agent["capacity"]:
                result.append(dict(agent, busy=busy))
        return result

    def _enqueue_or_dispatch(self, task, mode):
        task_id = task["id"]
        if not all(dep in self.completed for dep in task.get("deps", [])):
            if task_id not in self.waiting:
                self.waiting.append(task_id)
            return []

        if not self._can_route(task):
            self.live.pop(task_id, None)
            self.arrival.pop(task_id, None)
            return [["reject", task_id]]

        eligible = self._eligible(task)
        if eligible:
            selected = self._choose(task, eligible, mode)
            if selected is not None:
                if mode == "round_robin":
                    self.cursor += 1
                return self._start(task_id, selected["id"])

        if task_id not in self.waiting:
            self.waiting.append(task_id)
        return []

    def _choose(self, task, candidates, mode):
        if mode == "static":
            pool = sorted(candidates, key=lambda agent: agent["id"])
            return pool[0] if pool else None
        if mode == "round_robin":
            selected = choose(candidates, mode, self.cursor, self.rng)
            return selected
        if mode in ("random", "least_load"):
            return choose(candidates, mode, self.cursor, self.rng)
        return self._choose_custom(task, candidates)

    def _choose_custom(self, task, candidates):
        if not candidates:
            return None
        max_delay = max(float(agent["delay"]) for agent in candidates)
        max_cost = max(float(agent["cost"]) for agent in candidates)
        max_delay = max(1.0, max_delay)
        max_cost = max(1.0, max_cost)
        return min(
            candidates,
            key=lambda agent: (
                0.45 * agent["busy"] / agent["capacity"]
                + 0.35 * agent["delay"] / max_delay
                + 0.20 * agent["cost"] / max_cost,
                agent["id"],
            ),
        )

    def _start(self, task_id, node_id):
        if task_id in self.waiting:
            self.waiting.remove(task_id)
        self.active[task_id] = node_id
        return [["start", task_id, node_id]]

    def _schedule(self, mode):
        actions = []
        changed = True
        while changed:
            changed = False
            waiting = sorted(self.waiting, key=lambda task_id: self.arrival.get(task_id, 0))
            for task_id in waiting:
                task = self.live.get(task_id)
                if task is None:
                    self.waiting.remove(task_id)
                    changed = True
                    continue
                if not all(dep in self.completed for dep in task.get("deps", [])):
                    continue
                if not self._can_route(task):
                    self.waiting.remove(task_id)
                    self.live.pop(task_id, None)
                    self.arrival.pop(task_id, None)
                    actions.append(["reject", task_id])
                    changed = True
                    break
                eligible = self._eligible(task)
                if not eligible:
                    continue
                selected = self._choose(task, eligible, mode)
                if selected is None:
                    continue
                actions.extend(self._start(task_id, selected["id"]))
                if mode == "round_robin":
                    self.cursor += 1
                changed = True
                break
        return actions
