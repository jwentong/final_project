"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。"""

import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.tasks = {}
        self.waiting = []
        self.active = {}
        self.completed = set()
        self.seen = set()
        self.cursor = 0
        self.rng = random.Random(42)
        self.seq = 0

    def _candidates(self, task):
        out = []
        for nid in sorted(self.nodes):
            node = self.nodes[nid]
            if task["skill"] not in node["skills"]:
                continue
            if task["target"] is not None and nid != task["target"]:
                continue
            if node["busy"] >= node["capacity"]:
                continue
            out.append(node)
        return out

    def _has_capable(self, task):
        for nid, node in self.nodes.items():
            if task["skill"] in node["skills"] and (task["target"] is None or nid == task["target"]):
                return True
        return False

    def _dispatch(self, mode):
        actions = []
        for tid in list(self.waiting):
            task = self.tasks[tid]
            if not set(task["deps"]) <= self.completed:
                continue
            candidates = self._candidates(task)
            if not candidates:
                continue
            if mode == "custom":
                node = min(candidates, key=lambda n: (n["busy"] / n["capacity"], n["delay"], n["cost"], n["id"]))
            else:
                node = choose(candidates, mode, self.cursor, self.rng)
            node["busy"] += 1
            self.cursor += 1
            self.waiting.remove(tid)
            self.active[tid] = node["id"]
            actions.append(["start", tid, node["id"]])
        return actions

    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        kind = event["type"]
        mode = event.get("mode", "static")
        if kind == "register":
            agent = event["agent"]
            busy = self.nodes.get(agent["id"], {}).get("busy", 0)
            self.nodes[agent["id"]] = {
                "id": agent["id"],
                "skills": list(agent["skills"]),
                "capacity": agent["capacity"],
                "delay": agent["delay"],
                "cost": agent["cost"],
                "busy": busy,
            }
            return self._dispatch(mode)
        if kind == "offline":
            nid = event["id"]
            if nid in self.nodes:
                del self.nodes[nid]
                back = sorted((tid for tid, n in self.active.items() if n == nid),
                              key=lambda tid: self.tasks[tid]["seq"])
                for tid in back:
                    del self.active[tid]
                    self.waiting.append(tid)
                self.waiting.sort(key=lambda tid: self.tasks[tid]["seq"])
            return self._dispatch(mode)
        if kind == "discover":
            skill = event["skill"]
            target = event.get("target")
            found = sorted(nid for nid, node in self.nodes.items()
                           if skill in node["skills"] and (target is None or nid == target))
            return [["found", found]]
        if kind == "request":
            raw = event["task"]
            tid = raw["id"]
            if tid in self.seen:
                return []
            self.seen.add(tid)
            self.seq += 1
            self.tasks[tid] = {
                "id": tid,
                "skill": raw["skill"],
                "deadline": raw["deadline"],
                "deps": list(raw.get("deps") or []),
                "target": raw.get("target"),
                "seq": self.seq,
            }
            if not self._has_capable(self.tasks[tid]):
                return [["reject", tid]]
            self.waiting.append(tid)
            return self._dispatch(mode)
        if kind == "done":
            tid = event["id"]
            agent = event.get("agent")
            if self.active.get(tid) != agent:
                return []
            self._finish(tid, "result")
            self.completed.add(tid)
            return [["result", tid]] + self._dispatch(mode)
        if kind == "tick":
            due = [tid for tid in self.tasks
                   if (tid in self.active or tid in self.waiting)
                   and (self.tasks[tid]["deadline"] <= event["time"] or tid == event.get("id"))]
            actions = [self._finish(tid, "expire")
                       for tid in sorted(due, key=lambda tid: self.tasks[tid]["seq"])]
            return actions + self._dispatch(mode)
        if kind == "cancel":
            tid = event["id"]
            if tid not in self.active and tid not in self.waiting:
                return []
            return [self._finish(tid, "cancelled")] + self._dispatch(mode)
        return []

    def _finish(self, tid, op):
        node_id = self.active.pop(tid, None)
        if node_id in self.nodes:
            self.nodes[node_id]["busy"] -= 1
        if tid in self.waiting:
            self.waiting.remove(tid)
        return [op, tid]

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        return {"online": sorted(self.nodes), "waiting": list(self.waiting), "active": dict(self.active)}
