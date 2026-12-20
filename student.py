"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。"""
import random

from baselines import choose

# custom 策略的权重：归一化时延、成本、负载均衡三项加权。
W_LAT = 1.0
W_COST = 1.0
W_LOAD = 1.0
COST_REF = 4.0


class Switch:
    def __init__(self):
        self.nodes = {}        # id -> {id, skills, capacity, delay, cost, busy}
        self.skill_index = {}  # skill -> set(node id)，仅在线节点
        self.tasks = {}        # id -> {id, skill, deadline, deps, target, seq, submitted}
        self.seen = set()      # 出现过的任务 id，重复请求直接忽略
        self.waiting = []      # 等待队列，按到达次序排列
        self.active = {}       # task id -> node id
        self.completed = set() # 已成功交付的任务 id
        self.cursor = 0        # round_robin 游标
        self.rng = random.Random(42)
        self.seq = 0

    # ---------- 索引维护 ----------
    def _index_skills(self, nid, skills):
        for skill in skills:
            self.skill_index.setdefault(skill, set()).add(nid)

    def _unindex_skills(self, nid, skills):
        for skill in skills:
            ids = self.skill_index.get(skill)
            if ids is not None:
                ids.discard(nid)

    def _insert_waiting(self, tid):
        seq = self.tasks[tid]["seq"]
        i = len(self.waiting)
        while i > 0 and self.tasks[self.waiting[i - 1]]["seq"] > seq:
            i -= 1
        self.waiting.insert(i, tid)

    def _live(self):
        return [tid for tid in self.active] + list(self.waiting)

    # ---------- 选路 ----------
    def _candidates(self, task):
        target = task["target"]
        if target is not None:
            node = self.nodes.get(target)
            if (node is None or task["skill"] not in node["skills"]
                    or node["busy"] >= node["capacity"]):
                return []
            return [node]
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
            return self._custom(candidates, task, now)
        return choose(candidates, strategy, self.cursor, self.rng)

    def _custom(self, candidates, task, now):
        deadline = task["deadline"]
        span = max(1, deadline - task["submitted"])
        best, best_key = None, None
        for node in candidates:
            finish = now + node["delay"]
            if finish >= deadline:
                continue
            lat = (finish - task["submitted"]) / span
            cost = node["cost"] / COST_REF
            load = (node["busy"] + 1) / max(1, node["capacity"])
            key = (W_LAT * lat + W_COST * cost + W_LOAD * load, node["id"])
            if best_key is None or key < best_key:
                best, best_key = node, key
        return best

    # ---------- 调度 ----------
    def _finish(self, tid):
        holder = self.active.pop(tid, None)
        if holder is not None:
            node = self.nodes.get(holder)
            if node is not None and node["busy"] > 0:
                node["busy"] -= 1
        elif tid in self.waiting:
            self.waiting.remove(tid)

    def _expire_due(self, now):
        actions = []
        live = sorted(self._live(), key=lambda t: self.tasks[t]["seq"])
        for tid in live:
            if self.tasks[tid]["deadline"] <= now:
                self._finish(tid)
                actions.append(["expire", tid])
        return actions

    def _dispatch(self, strategy, now):
        actions = []
        progress = True
        while progress:
            progress = False
            for tid in list(self.waiting):
                task = self.tasks[tid]
                if task["deadline"] <= now:
                    continue
                deps = task["deps"]
                if deps and not all(d in self.completed for d in deps):
                    continue
                node = self._select(self._candidates(task), strategy, task, now)
                if node is None:
                    continue
                self.waiting.remove(tid)
                node["busy"] += 1
                self.active[tid] = node["id"]
                self.cursor += 1
                actions.append(["start", tid, node["id"]])
                progress = True
        return actions

    # ---------- 事件入口 ----------
    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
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
            node = {
                "id": nid,
                "skills": list(agent.get("skills", [])),
                "capacity": agent.get("capacity", 1),
                "delay": agent.get("delay", 0),
                "cost": agent.get("cost", 0),
                "busy": busy,
            }
            self.nodes[nid] = node
            self._index_skills(nid, node["skills"])
            return self._dispatch(mode, now)

        if kind == "offline":
            nid = event.get("id")
            node = self.nodes.pop(nid, None)
            if node is None:
                return []
            self._unindex_skills(nid, node["skills"])
            displaced = [tid for tid, holder in self.active.items() if holder == nid]
            for tid in displaced:
                self.active.pop(tid)
                self._insert_waiting(tid)
            node["busy"] = 0
            return self._dispatch(mode, now)

        if kind == "discover":
            skill = event.get("skill")
            target = event.get("target")
            if target is not None:
                node = self.nodes.get(target)
                ids = [target] if node is not None and skill in node["skills"] else []
            else:
                ids = sorted(nid for nid in self.skill_index.get(skill, ())
                             if nid in self.nodes)
            return [["found", ids]]

        if kind == "request":
            t = event["task"]
            tid = t["id"]
            if tid in self.seen:
                return []
            self.seen.add(tid)
            task = {
                "id": tid,
                "skill": t["skill"],
                "deadline": t["deadline"],
                "deps": list(t.get("deps") or []),
                "target": t.get("target"),
                "seq": self.seq,
                "submitted": now,
            }
            self.seq += 1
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
            tid = event.get("id")
            agent = event.get("agent")
            if self.active.get(tid) != agent or tid not in self.tasks:
                return []
            task = self.tasks[tid]
            del self.active[tid]
            node = self.nodes.get(agent)
            if node is not None and node["busy"] > 0:
                node["busy"] -= 1
            if now < task["deadline"]:
                self.completed.add(tid)
                actions = [["result", tid]]
            else:
                actions = [["expire", tid]]
            actions.extend(self._dispatch(mode, now))
            return actions

        if kind == "cancel":
            tid = event.get("id")
            if tid in self.active or tid in self.waiting:
                self._finish(tid)
                actions = [["cancelled", tid]]
                actions.extend(self._dispatch(mode, now))
                return actions
            return []

        if kind == "tick":
            actions = self._expire_due(now)
            actions.extend(self._dispatch(mode, now))
            return actions

        return []

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": {tid: self.active[tid] for tid in sorted(self.active)},
        }
