"""初版实现（阶段 1）：注册、发现、请求转发、回执关联、满载排队与超时。
已知不足：故障不重新入队、未处理前驱依赖、取消/完成未继续调度、游标在 start 后未递增。"""
import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.skill_index = {}
        self.tasks = {}
        self.seen = set()
        self.waiting = []
        self.active = {}
        self.cursor = 0
        self.rng = random.Random(42)

    def _index_skills(self, nid, skills):
        for skill in skills:
            self.skill_index.setdefault(skill, set()).add(nid)

    def _unindex_skills(self, nid, skills):
        for skill in skills:
            self.skill_index.get(skill, set()).discard(nid)

    def _candidates(self, task):
        target = task["target"]
        if target is not None:
            node = self.nodes.get(target)
            if node is None or task["skill"] not in node["skills"]:
                return []
            return [node] if node["busy"] < node["capacity"] else []
        out = []
        for nid in self.skill_index.get(task["skill"], ()):
            node = self.nodes.get(nid)
            if node is not None and node["busy"] < node["capacity"]:
                out.append(node)
        return out

    def _select(self, candidates, strategy, task, now):
        if not candidates:
            return None
        if strategy == "custom":
            return min(candidates, key=lambda n: (n["cost"] / max(1, n["capacity"]),
                                                  n["busy"] / max(1, n["capacity"]),
                                                  n["delay"], n["id"]))
        return choose(candidates, strategy, self.cursor, self.rng)

    def _dispatch(self, strategy, now):
        actions = []
        for tid in list(self.waiting):
            task = self.tasks[tid]
            node = self._select(self._candidates(task), strategy, task, now)
            if node is None:
                continue
            self.waiting.remove(tid)
            node["busy"] += 1
            self.active[tid] = node["id"]
            actions.append(["start", tid, node["id"]])
        return actions

    def step(self, event):
        kind = event.get("type")
        now = event.get("time", 0)
        mode = event.get("mode", "static")
        if kind == "register":
            agent = event["agent"]
            nid = agent["id"]
            old = self.nodes.get(nid)
            busy = old["busy"] if old is not None else 0
            if old is not None:
                self._unindex_skills(nid, old["skills"])
            node = {"id": nid, "skills": list(agent.get("skills", [])),
                    "capacity": agent.get("capacity", 1), "delay": agent.get("delay", 0),
                    "cost": agent.get("cost", 0), "busy": busy}
            self.nodes[nid] = node
            self._index_skills(nid, node["skills"])
            return self._dispatch(mode, now)
        if kind == "offline":
            nid = event.get("id")
            node = self.nodes.pop(nid, None)
            if node is None:
                return []
            self._unindex_skills(nid, node["skills"])
            node["busy"] = 0
            return []
        if kind == "discover":
            skill, target = event.get("skill"), event.get("target")
            if target is not None:
                node = self.nodes.get(target)
                ids = [target] if node is not None and skill in node["skills"] else []
            else:
                ids = sorted(nid for nid in self.skill_index.get(skill, ()) if nid in self.nodes)
            return [["found", ids]]
        if kind == "request":
            t = event["task"]
            tid = t["id"]
            if tid in self.seen:
                return []
            self.seen.add(tid)
            task = {"id": tid, "skill": t["skill"], "deadline": t["deadline"],
                    "deps": list(t.get("deps") or []), "target": t.get("target")}
            target = task["target"]
            if target is not None:
                node = self.nodes.get(target)
                matched = node is not None and task["skill"] in node["skills"]
            else:
                matched = bool(self.skill_index.get(task["skill"]))
            if not matched or now >= task["deadline"]:
                return [["reject", tid]]
            self.tasks[tid] = task
            self.waiting.append(tid)
            return self._dispatch(mode, now)
        if kind == "done":
            tid, agent = event.get("id"), event.get("agent")
            if self.active.get(tid) != agent or tid not in self.tasks:
                return []
            del self.active[tid]
            node = self.nodes.get(agent)
            if node is not None and node["busy"] > 0:
                node["busy"] -= 1
            return [["result", tid]]
        if kind == "cancel":
            tid = event.get("id")
            if tid in self.active or tid in self.waiting:
                self.active.pop(tid, None)
                if tid in self.waiting:
                    self.waiting.remove(tid)
                return [["cancelled", tid]]
            return []
        if kind == "tick":
            actions = []
            live = list(self.active) + list(self.waiting)
            for tid in live:
                if self.tasks.get(tid, {}).get("deadline", 10**9) <= now:
                    holder = self.active.pop(tid, None)
                    if holder is not None:
                        self.nodes[holder]["busy"] -= 1
                    if tid in self.waiting:
                        self.waiting.remove(tid)
                    actions.append(["expire", tid])
            return actions
        return []

    def snapshot(self):
        return {"online": sorted(self.nodes),
                "waiting": list(self.waiting),
                "active": {tid: self.active[tid] for tid in sorted(self.active)}}
