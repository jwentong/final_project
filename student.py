"""AgentSwitch: 应用层任务交换机（纯标准库实现）。"""

import heapq
import random

from baselines import choose

# custom 策略的权重：延迟占比、成本、负载、执行速度、公平性偏离
W_DELAY = 2.0
W_COST = 0.6
W_LOAD = 0.5
W_FAST = 0.5
W_FAIR = 16.0
CUSTOM_ORDER = "edf"


class Switch:
    def __init__(self):
        self.nodes = {}          # id -> {id, skills, capacity, delay, cost, busy}
        self.tasks = {}          # id -> {task fields..., state, seq, arrival}
        self.waiting = []        # 等待队列（按到达顺序）
        self.active = {}         # task id -> node id
        self.completed = set()
        self.cursor = 0          # round_robin 游标
        self.rng = random.Random(42)
        self.mode = "static"
        self.seq = 0
        self.deadlines = []      # (deadline, seq, task id) 最小堆
        self.last_t = 0
        self.usage = {}          # 节点累计占用时间
        self.cap_time = {}       # 节点累计容量时间

    # ---------------- 公共接口 ----------------
    def snapshot(self):
        return {
            "online": sorted(self.nodes),
            "waiting": [tid for tid in self.waiting if self.tasks[tid]["state"] == "waiting"],
            "active": dict(self.active),
        }

    def step(self, event):
        kind = event.get("type")
        now = event.get("time", 0)
        if event.get("mode"):
            self.mode = event["mode"]
        if now > self.last_t:
            dt = now - self.last_t
            for nid, node in self.nodes.items():
                self.usage[nid] = self.usage.get(nid, 0) + dt * node["busy"]
                self.cap_time[nid] = self.cap_time.get(nid, 0) + dt * node["capacity"]
            self.last_t = now

        # 重复请求必须原样忽略，不能触发任何调度
        if kind == "request" and event["task"]["id"] in self.tasks:
            return []

        actions = self._expire(now)

        if kind == "register":
            agent = event["agent"]
            nid = agent["id"]
            busy = self.nodes.get(nid, {}).get("busy", 0)
            self.nodes[nid] = dict(agent, busy=busy)
        elif kind == "offline":
            nid = event["id"]
            self.nodes.pop(nid, None)
            moved = [tid for tid, node in self.active.items() if node == nid]
            for tid in moved:
                self.active.pop(tid, None)
                self.tasks[tid]["state"] = "waiting"
            if moved:
                self.waiting.extend(moved)
                self.waiting.sort(key=lambda tid: self.tasks[tid]["seq"])
        elif kind == "discover":
            skill = event.get("skill")
            target = event.get("target")
            found = sorted(nid for nid, node in self.nodes.items()
                           if skill in node["skills"] and (target is None or nid == target))
            return [["found", found]]
        elif kind == "request":
            task = event["task"]
            tid = task["id"]
            self.seq += 1
            rec = dict(task)
            rec["state"] = "waiting"
            rec["seq"] = self.seq
            rec["arrival"] = now
            self.tasks[tid] = rec
            heapq.heappush(self.deadlines, (rec["deadline"], rec["seq"], tid))
            if not self._has_match(rec):
                rec["state"] = "rejected"
                actions.append(["reject", tid])
            else:
                self.waiting.append(tid)
        elif kind == "done":
            tid = event.get("id")
            agent = event.get("agent")
            rec = self.tasks.get(tid)
            if rec is None or rec["state"] != "running" or self.active.get(tid) != agent:
                return actions
            self._release(tid)
            rec["state"] = "done"
            self.completed.add(tid)
            actions.append(["result", tid])
        elif kind == "cancel":
            tid = event.get("id")
            rec = self.tasks.get(tid)
            if rec is None or rec["state"] not in ("waiting", "running"):
                return actions
            if rec["state"] == "running":
                self._release(tid)
            self._drop_waiting(tid)
            rec["state"] = "cancelled"
            actions.append(["cancelled", tid])
        elif kind == "tick":
            pass
        else:
            return actions

        actions.extend(self._schedule(now))
        return actions

    # ---------------- 内部方法 ----------------
    def _has_match(self, rec):
        target = rec.get("target")
        for nid, node in self.nodes.items():
            if rec["skill"] in node["skills"] and (target is None or nid == target):
                return True
        return False

    def _release(self, tid):
        nid = self.active.pop(tid, None)
        if nid is not None and nid in self.nodes:
            self.nodes[nid]["busy"] -= 1

    def _drop_waiting(self, tid):
        if tid in self.waiting:
            self.waiting.remove(tid)

    def _expire(self, now):
        actions = []
        while self.deadlines and self.deadlines[0][0] <= now:
            _, _, tid = heapq.heappop(self.deadlines)
            rec = self.tasks[tid]
            if rec["state"] not in ("waiting", "running"):
                continue
            if rec["state"] == "running":
                self._release(tid)
            self._drop_waiting(tid)
            rec["state"] = "expired"
            actions.append(["expire", tid])
        return actions

    def _schedule(self, now):
        actions = []
        self.waiting = [t for t in self.waiting
                        if t in self.tasks and self.tasks[t]["state"] == "waiting"]
        if self.mode == "custom":
            ready = [t for t in self.waiting
                     if all(d in self.completed for d in self.tasks[t]["deps"])]
            if CUSTOM_ORDER == "edf":
                ready.sort(key=lambda t: (self.tasks[t]["deadline"], self.tasks[t]["seq"]))
            elif CUSTOM_ORDER == "fcfs":
                pass
            elif CUSTOM_ORDER == "spt":
                def min_delay(t):
                    rec = self.tasks[t]
                    ds = [n["delay"] for n in self.nodes.values()
                          if rec["skill"] in n["skills"]
                          and (rec.get("target") is None or n["id"] == rec["target"])]
                    return min(ds) if ds else 99
                ready.sort(key=lambda t: (min_delay(t), self.tasks[t]["deadline"], self.tasks[t]["seq"]))
            elif CUSTOM_ORDER == "slack":
                ready.sort(key=lambda t: (self.tasks[t]["deadline"] - self.tasks[t].get("arrival", 0),
                                          self.tasks[t]["deadline"], self.tasks[t]["seq"]))
            order = ready
        else:
            order = self.waiting
        for tid in order:
            rec = self.tasks.get(tid)
            if rec is None or rec["state"] != "waiting":
                continue
            if not all(dep in self.completed for dep in rec["deps"]):
                continue
            cands = [node for node in self.nodes.values()
                     if rec["skill"] in node["skills"]
                     and (rec.get("target") is None or node["id"] == rec["target"])
                     and node["busy"] < node["capacity"]]
            if self.mode == "custom":
                cands = [n for n in cands if now + n["delay"] < rec["deadline"]]
                node = self._pick_custom(cands, rec, now)
            else:
                node = choose(cands, self.mode, self.cursor, self.rng)
            if node is None:
                continue
            self.active[tid] = node["id"]
            node["busy"] += 1
            rec["state"] = "running"
            self.cursor += 1
            actions.append(["start", tid, node["id"]])
        self.waiting = [t for t in self.waiting if self.tasks[t]["state"] == "waiting"]
        return actions

    def _pick_custom(self, cands, rec, now):
        if not cands:
            return None
        window = max(1, rec["deadline"] - rec.get("arrival", now))
        skill = rec["skill"]
        same_skill = [n for n in self.nodes.values() if skill in n["skills"]]

        def util_of(node):
            ct = self.cap_time.get(node["id"], 0)
            return (self.usage.get(node["id"], 0) / ct) if ct > 0 else 0.0

        mean_u = sum(util_of(n) for n in same_skill) / max(1, len(same_skill))
        best = None
        best_score = None
        for node in cands:
            util = util_of(node)
            load = (node["busy"] + 1) / node["capacity"]
            score = (W_DELAY * node["delay"] / window
                     + W_COST * node["cost"] / 4.0
                     + W_LOAD * load
                     + W_FAST * node["delay"] / 10.0
                     + W_FAIR * (util - mean_u))
            if best_score is None or score < best_score or (score == best_score and node["id"] < best["id"]):
                best, best_score = node, score
        return best
