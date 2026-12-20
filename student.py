"""AgentSwitch 应用层交换机。只依赖 Python 3.12 标准库与教师提供的 baselines.py。"""

import random

from baselines import choose

WAITING = "waiting"
ACTIVE = "active"
DONE = "done"
EXPIRED = "expired"
REJECTED = "rejected"
CANCELLED = "cancelled"

# custom 策略评分权重 (W1 时延, W2 成本, W3 瞬时负载, W4 累计利用率)，由实验调优
CUSTOM_WEIGHTS = (1.0, 0.25, 0.25, 0.25)


class Switch:
    def __init__(self):
        self.nodes = {}
        self.tasks = {}
        self.seen = set()
        self.waiting = []
        self.active = {}
        self.completed = set()
        self.cursor = 0
        self.rng = random.Random(42)
        self.mode = "static"
        self.seq = 0

    # ---------- 对外接口 ----------

    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        mode = event.get("mode")
        if mode:
            self.mode = mode
        handler = getattr(self, "_on_" + str(event.get("type")), None)
        if handler is None:
            return []
        return handler(event, event.get("time", 0))

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        return {
            "online": sorted(nid for nid, node in self.nodes.items() if node["online"]),
            "waiting": list(self.waiting),
            "active": dict(self.active),
        }

    # ---------- 事件处理 ----------

    def _on_register(self, event, now):
        a = event["agent"]
        nid = a["id"]
        node = self.nodes.get(nid)
        if node is None:
            self.nodes[nid] = {
                "id": nid,
                "skills": set(a.get("skills") or ()),
                "capacity": int(a.get("capacity", 1)),
                "delay": a.get("delay", 0),
                "cost": a.get("cost", 0),
                "busy": 0,
                "online": True,
                "last_t": now,
                "online_time": 0,
                "busy_time": 0,
            }
        else:
            if node["online"]:
                self._touch(node, now)
            node["skills"] = set(a.get("skills") or ())
            node["capacity"] = int(a.get("capacity", 1))
            node["delay"] = a.get("delay", 0)
            node["cost"] = a.get("cost", 0)
            node["online"] = True
            node["last_t"] = now
            # 重复注册只更新能力与参数，已占用的并发位保持不变
        return self._schedule(now)

    def _on_offline(self, event, now):
        nid = event.get("id")
        node = self.nodes.get(nid)
        if node is None or not node["online"]:
            return []
        self._touch(node, now)
        node["online"] = False
        node["busy"] = 0
        rerouted = [tid for tid, agent in self.active.items() if agent == nid]
        for tid in rerouted:
            del self.active[tid]
            self.tasks[tid]["state"] = WAITING
            self.waiting.append(tid)
        if rerouted:
            self.waiting.sort(key=lambda tid: self.tasks[tid]["seq"])
        return self._schedule(now)

    def _on_discover(self, event, now):
        skill = event.get("skill")
        target = event.get("target")
        found = []
        for nid in sorted(self.nodes):
            node = self.nodes[nid]
            if not node["online"] or skill not in node["skills"]:
                continue
            if target is not None and nid != target:
                continue
            found.append(nid)
        return [["found", found]]

    def _on_request(self, event, now):
        spec = event["task"]
        tid = spec["id"]
        if tid in self.seen:
            return []
        self.seen.add(tid)
        self.seq += 1
        task = {
            "id": tid,
            "skill": spec.get("skill"),
            "deadline": spec.get("deadline"),
            "deps": list(spec.get("deps") or ()),
            "target": spec.get("target"),
            "submitted": now,
            "seq": self.seq,
            "state": WAITING,
        }
        self.tasks[tid] = task
        if task["deadline"] <= now or not self._has_match(task):
            task["state"] = REJECTED
            return [["reject", tid]]
        self.waiting.append(tid)
        return self._schedule(now)

    def _on_done(self, event, now):
        tid = event.get("id")
        agent = event.get("agent")
        if self.active.get(tid) != agent:
            return []  # 旧回执或重复回执：任务已不在该节点上执行
        node = self.nodes[agent]
        self._touch(node, now)
        node["busy"] = max(0, node["busy"] - 1)
        del self.active[tid]
        self.tasks[tid]["state"] = DONE
        self.completed.add(tid)
        actions = [["result", tid]]
        actions.extend(self._schedule(now))
        return actions

    def _on_cancel(self, event, now):
        tid = event.get("id")
        task = self.tasks.get(tid)
        if task is None or task["state"] not in (WAITING, ACTIVE):
            return []
        if task["state"] == ACTIVE:
            self._release(tid, now)
        else:
            self.waiting.remove(tid)
        task["state"] = CANCELLED
        actions = [["cancelled", tid]]
        actions.extend(self._schedule(now))
        return actions

    def _on_tick(self, event, now):
        due = [t for t in self.tasks.values()
               if t["state"] in (WAITING, ACTIVE) and t["deadline"] <= now]
        due.sort(key=lambda t: t["seq"])
        actions = []
        for task in due:
            tid = task["id"]
            if task["state"] == ACTIVE:
                self._release(tid, now)
            else:
                self.waiting.remove(tid)
            task["state"] = EXPIRED
            actions.append(["expire", tid])
        actions.extend(self._schedule(now))
        return actions

    # ---------- 内部工具 ----------

    @staticmethod
    def _touch(node, now):
        """把 now 之前的一段在线时间按当时的 busy 结算进累计利用率统计。"""
        dt = now - node["last_t"]
        if dt > 0:
            node["online_time"] += dt
            node["busy_time"] += dt * node["busy"]
            node["last_t"] = now

    def _release(self, tid, now):
        agent = self.active.pop(tid)
        node = self.nodes[agent]
        self._touch(node, now)
        node["busy"] = max(0, node["busy"] - 1)

    def _has_match(self, task):
        target = task["target"]
        if target is not None:
            node = self.nodes.get(target)
            return bool(node and node["online"] and task["skill"] in node["skills"])
        return any(n["online"] and task["skill"] in n["skills"] for n in self.nodes.values())

    def _schedule(self, now):
        """按先到先服务扫描等待队列：跳过前驱未完成或暂时无可用节点的任务。"""
        actions = []
        i = 0
        while i < len(self.waiting):
            tid = self.waiting[i]
            task = self.tasks[tid]
            if task["state"] != WAITING:
                self.waiting.pop(i)
                continue
            if now >= task["deadline"] or not all(d in self.completed for d in task["deps"]):
                i += 1
                continue
            node = self._select(task, now)
            if node is None:
                i += 1
                continue
            self.waiting.pop(i)
            self._touch(node, now)
            node["busy"] += 1
            self.active[tid] = node["id"]
            task["state"] = ACTIVE
            if self.mode == "round_robin":
                self.cursor += 1
            actions.append(["start", tid, node["id"]])
        return actions

    def _select(self, task, now):
        target = task["target"]
        candidates = []
        for nid in sorted(self.nodes):
            node = self.nodes[nid]
            if not node["online"]:
                continue
            if task["skill"] not in node["skills"]:
                continue
            if target is not None and nid != target:
                continue
            if node["busy"] >= node["capacity"]:
                continue
            candidates.append(node)
        if not candidates:
            return None
        if self.mode == "custom":
            feasible = [n for n in candidates if now + n["delay"] < task["deadline"]]
            if not feasible:
                return None
            return min(feasible, key=lambda n: (self._score(n, task, now), n["id"]))
        return choose(candidates, self.mode, self.cursor, self.rng)

    @staticmethod
    def _score(node, task, now):
        w1, w2, w3, w4 = CUSTOM_WEIGHTS
        slack = task["deadline"] - now
        d = node["delay"]
        elapsed = now - node["last_t"]
        online_time = node["online_time"] + elapsed
        busy_time = node["busy_time"] + elapsed * node["busy"]
        load = (node["busy"] + 1) / max(1, node["capacity"])
        span = online_time + d
        util = (busy_time + d) / span if span > 0 else 0.0
        return (w1 * (d / slack if slack > 0 else 1.0)
                + w2 * (node["cost"] / 4.0)
                + w3 * load
                + w4 * util)
