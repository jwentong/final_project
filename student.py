"""AgentSwitch 学生实现。仅使用 Python 3.12 标准库与 baselines.py。"""
import random

try:
    from baselines import choose as baseline_choose
except Exception:
    baseline_choose = None


def _fallback_choose(candidates, strategy, cursor, rng):
    if not candidates:
        return None
    pool = sorted(candidates, key=lambda a: a["id"])
    if strategy == "random":
        return rng.choice(pool)
    if strategy == "round_robin":
        return pool[cursor % len(pool)]
    if strategy == "least_load":
        return min(pool, key=lambda a: (a["busy"] / a["capacity"], a["id"]))
    return pool[0]


class Switch:
    def __init__(self):
        self._reset()

    def _reset(self):
        self.now = 0
        self.mode = "static"
        self.nodes = {}          # id -> agent dict (含 busy)
        self.waiting = []        # 等待队列 (task id)
        self.active = {}         # task id -> node id
        self.completed = set()   # 成功完成的任务 id
        self.seen = set()        # 所有请求过的任务 id
        self.tasks = {}          # task id -> task dict
        self.state = {}          # task id -> waiting/active/completed/rejected/cancelled/expired
        self.cursor = 0
        self.rng = random.Random(42)

    def step(self, event):
        if not isinstance(event, dict):
            return []
        etype = event.get("type")
        if etype == "reset":
            self._reset()
            return []
        t = event.get("time")
        if isinstance(t, (int, float)):
            self.now = t
        if "mode" in event and event["mode"]:
            self.mode = event["mode"]

        if etype == "register":
            return self._handle_register(event)
        if etype == "offline":
            return self._handle_offline(event)
        if etype == "discover":
            return self._handle_discover(event)
        if etype == "request":
            return self._handle_request(event)
        if etype == "done":
            return self._handle_done(event)
        if etype == "cancel":
            return self._handle_cancel(event)
        if etype == "tick":
            return self._handle_tick(event)
        return []

    def snapshot(self):
        online = sorted(self.nodes.keys())
        waiting = [tid for tid in self.waiting if self.state.get(tid) == "waiting"]
        active = {tid: node for tid, node in self.active.items()}
        return {"online": online, "waiting": waiting, "active": active}

    # ---------------- 内部辅助 ----------------
    def _handle_register(self, event):
        a = event.get("agent") or {}
        aid = a.get("id")
        if aid is None:
            return []
        skills = list(a.get("skills") or [])
        capacity = int(a.get("capacity", 1))
        delay = int(a.get("delay", 0))
        cost = int(a.get("cost", 0))
        if aid in self.nodes:
            busy = self.nodes[aid].get("busy", 0)
            self.nodes[aid].update(
                id=aid, skills=skills, capacity=capacity,
                delay=delay, cost=cost, busy=busy
            )
        else:
            self.nodes[aid] = dict(
                id=aid, skills=skills, capacity=capacity,
                delay=delay, cost=cost, busy=0
            )
        # 节点上线或能力变化后，可能存在因无可用节点而在等待的任务，
        # 立即重新调度，避免一直等到下一次 done/tick 才被派发。
        return self._schedule(self.now)

    def _handle_discover(self, event):
        skill = event.get("skill")
        target = event.get("target")
        found = []
        for aid, a in self.nodes.items():
            if skill in a.get("skills", []) and (target is None or aid == target):
                found.append(aid)
        found.sort()
        return [["found", found]]

    def _matching_nodes(self, task):
        skill = task.get("skill")
        target = task.get("target")
        res = []
        for aid, a in self.nodes.items():
            if skill in a.get("skills", []) and (target is None or aid == target):
                res.append(a)
        return res

    def _available_candidates(self, task):
        return [a for a in self._matching_nodes(task)
                if a.get("busy", 0) < a.get("capacity", 1)]

    def _choose_node(self, candidates, task):
        if not candidates:
            return None
        if self.mode == "custom":
            deadline = task.get("deadline")
            now = self.now
            best = None
            best_key = None
            for a in candidates:
                finish = now + a.get("delay", 0)
                if deadline is not None and finish >= deadline:
                    continue
                cap = max(1, a.get("capacity", 1))
                load = a.get("busy", 0) / cap
                key = (a.get("delay", 0) + 2.0 * load + 0.2 * a.get("cost", 0),
                       a.get("id", ""))
                if best_key is None or key < best_key:
                    best_key = key
                    best = a
            return best
        choose = baseline_choose or _fallback_choose
        return choose(candidates, self.mode, self.cursor, self.rng)

    def _start(self, tid, node_id):
        a = self.nodes[node_id]
        a["busy"] = a.get("busy", 0) + 1
        self.active[tid] = node_id
        self.state[tid] = "active"
        if tid in self.waiting:
            self.waiting.remove(tid)
        if self.mode == "round_robin":
            self.cursor += 1

    def _finish(self, tid, new_state):
        if tid in self.active:
            node_id = self.active.pop(tid)
            if node_id in self.nodes:
                a = self.nodes[node_id]
                a["busy"] = max(0, a.get("busy", 0) - 1)
        if tid in self.waiting:
            self.waiting.remove(tid)
        self.state[tid] = new_state

    def _is_live(self, tid):
        return self.state.get(tid) in ("waiting", "active")

    def _schedule(self, now):
        actions = []
        i = 0
        while i < len(self.waiting):
            tid = self.waiting[i]
            if self.state.get(tid) != "waiting":
                self.waiting.pop(i)
                continue
            task = self.tasks.get(tid)
            if not task:
                self.waiting.pop(i)
                continue
            if not self.completed.issuperset(task.get("deps") or []):
                i += 1
                continue
            deadline = task.get("deadline")
            if deadline is not None and now >= deadline:
                i += 1
                continue
            candidates = self._available_candidates(task)
            if not candidates:
                i += 1
                continue
            node = self._choose_node(candidates, task)
            if node is None:
                i += 1
                continue
            self._start(tid, node["id"])
            actions.append(["start", tid, node["id"]])
        return actions

    def _handle_request(self, event):
        task = event.get("task") or {}
        tid = task.get("id")
        if tid is None or tid in self.seen:
            return []
        self.seen.add(tid)
        self.tasks[tid] = {
            "id": tid,
            "skill": task.get("skill"),
            "deadline": task.get("deadline"),
            "deps": list(task.get("deps") or []),
            "target": task.get("target"),
        }
        matching = self._matching_nodes(task)
        if not matching:
            self.state[tid] = "rejected"
            return [["reject", tid]]
        if not self.completed.issuperset(task.get("deps") or []):
            self.waiting.append(tid)
            self.state[tid] = "waiting"
            return []
        candidates = self._available_candidates(task)
        if candidates:
            node = self._choose_node(candidates, task)
            if node is not None:
                self._start(tid, node["id"])
                return [["start", tid, node["id"]]]
        self.waiting.append(tid)
        self.state[tid] = "waiting"
        return []

    def _handle_done(self, event):
        tid = event.get("id")
        agent = event.get("agent")
        if self.active.get(tid) != agent:
            return []
        task = self.tasks.get(tid, {})
        deadline = task.get("deadline")
        if deadline is not None and self.now >= deadline:
            self._finish(tid, "expired")
            actions = [["expire", tid]]
            actions.extend(self._schedule(self.now))
            return actions
        self._finish(tid, "completed")
        self.completed.add(tid)
        actions = [["result", tid]]
        actions.extend(self._schedule(self.now))
        return actions

    def _handle_cancel(self, event):
        tid = event.get("id")
        if not self._is_live(tid):
            return []
        self._finish(tid, "cancelled")
        actions = [["cancelled", tid]]
        actions.extend(self._schedule(self.now))
        return actions

    def _handle_tick(self, event):
        tid = event.get("id")
        actions = []
        if tid is not None:
            if self._is_live(tid):
                task = self.tasks.get(tid, {})
                deadline = task.get("deadline")
                if deadline is not None and self.now >= deadline:
                    self._finish(tid, "expired")
                    actions.append(["expire", tid])
        else:
            live_ids = [k for k, s in self.state.items() if s in ("waiting", "active")]
            live_ids.sort()
            for k in live_ids:
                task = self.tasks.get(k, {})
                deadline = task.get("deadline")
                if deadline is not None and self.now >= deadline:
                    self._finish(k, "expired")
                    actions.append(["expire", k])
        if actions:
            actions.extend(self._schedule(self.now))
        return actions

    def _handle_offline(self, event):
        node_id = event.get("id")
        if node_id not in self.nodes:
            return []
        affected = [tid for tid, n in self.active.items() if n == node_id]
        del self.nodes[node_id]
        for tid in affected:
            del self.active[tid]
            self.state[tid] = "waiting"
            if tid not in self.waiting:
                self.waiting.append(tid)
        return self._schedule(self.now)
