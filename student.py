"""AgentSwitch 应用层交换机核心实现。

只依赖 Python 3.12 标准库与教师提供的 baselines.py。
每个仿真场景由 worker.py 新建一个独立的 Switch 实例。
"""
import random

import baselines


# custom 策略打分权重：延迟紧迫度、瞬时负载、累计利用率、成本
CUSTOM_WEIGHTS = {
    "latency": 1.00,
    "load": 0.20,
    "util": 18.00,
    "cost": 0.50,
}

# custom 等待队列调度优先度：beta * deadline + (1 - beta) * arrival
# beta=0 等价于先到先服务，beta=1 等价于最早截止优先；取 0.2 做温和的截止倾斜
CUSTOM_QUEUE_BETA = 0.20


class Switch:
    def __init__(self):
        self.nodes = {}          # id -> 节点记录（含在线标记与累计占用统计）
        self.tasks = {}          # id -> 任务记录
        self.waiting = []        # 等待队列，按入队序号排列
        self.active = {}         # 运行中任务 -> 当前执行节点 id
        self.seen = set()        # 已受理过的任务编号（重复请求忽略）
        self.completed = set()   # 已成功交付的任务编号（前驱约束）
        self.cursor = 0          # round_robin 游标
        self.rng = random.Random(42)
        self.mode = "static"
        self.now = 0
        self._seq = 0

    # ------------------------------------------------------------------ 公共接口
    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        kind = event.get("type")
        if kind == "snapshot":
            return self.snapshot()

        now = int(event.get("time", self.now))
        if event.get("mode") is not None:
            self.mode = event["mode"]
        self._advance(now)
        self.now = now

        handler = getattr(self, "_on_" + str(kind), None)
        if handler is None:
            return []
        return handler(event, now)

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        online = sorted(nid for nid, rec in self.nodes.items() if rec["online"])
        return {
            "online": online,
            "waiting": list(self.waiting),
            "active": dict(self.active),
        }

    # ------------------------------------------------------------------ 内部工具
    def _advance(self, now):
        """累计各在线节点从上一事件到当前时刻的容量时间与占用时间。"""
        dt = now - self.now
        if dt <= 0:
            return
        for rec in self.nodes.values():
            if rec["online"]:
                rec["cum_cap"] += dt * rec["capacity"]
                rec["cum_use"] += dt * rec["busy"]

    def _free_candidates(self, task):
        """在线、能力匹配、目标匹配且有空闲并发位的节点。"""
        target = task["target"]
        skill = task["skill"]
        result = []
        for nid, rec in self.nodes.items():
            if not rec["online"]:
                continue
            if target is not None and nid != target:
                continue
            if skill not in rec["skills"]:
                continue
            if rec["busy"] >= rec["capacity"]:
                continue
            result.append(rec)
        result.sort(key=lambda r: r["id"])
        return result

    def _custom_choose(self, task, candidates, now):
        """自研策略：在可按时完成的候选中平衡紧迫度、负载、公平性与成本。"""
        deadline = task["deadline"]
        remain = deadline - now
        if remain <= 0:
            return None
        w = CUSTOM_WEIGHTS
        best = None
        best_key = None
        for rec in candidates:
            delay = rec["delay"]
            if now + delay >= deadline:
                continue
            cum_cap = rec["cum_cap"]
            util = rec["cum_use"] / cum_cap if cum_cap > 0 else 0.0
            inst = (rec["busy"] + 1) / max(1, rec["capacity"])
            score = (w["latency"] * (delay / remain)
                     + w["load"] * inst
                     + w["util"] * util
                     + w["cost"] * (rec["cost"] / 10.0))
            key = (score, delay, rec["id"])
            if best_key is None or key < best_key:
                best_key = key
                best = rec
        return best

    def _select(self, task, candidates, now, fresh):
        """按当前模式从空闲候选中选出一个节点；无合适节点返回 None。"""
        if not candidates:
            return None
        if self.mode == "custom":
            return self._custom_choose(task, candidates, now)
        deadline = task["deadline"]
        if fresh:
            # 到达即派发：与新请求同义，公开协议要求有可用节点即占用
            pool = candidates
        else:
            # 等待后重新调度：只选择能在截止时刻前完成执行的节点
            pool = [r for r in candidates if now + r["delay"] < deadline]
        if not pool:
            return None
        return baselines.choose(pool, self.mode, self.cursor, self.rng)

    def _start(self, task, node, now):
        tid = task["id"]
        nid = node["id"]
        node["busy"] += 1
        task["status"] = "running"
        task["agent"] = nid
        task["start_time"] = now
        self.active[tid] = nid
        if self.mode == "round_robin":
            self.cursor += 1
        return ["start", tid, nid]

    def _custom_priority(self, task, now):
        """custom 模式下等待任务的调度次序（仅影响派发顺序，不改变快照队列）。"""
        b = CUSTOM_QUEUE_BETA
        return (b * task["deadline"] + (1.0 - b) * task["arrival"], task["seq"])

    def _dispatch_waiting(self, now, fresh_id=None):
        """按入队顺序扫描等待队列，跳过前驱未完成的任务，返回调度动作。

        custom 模式下按“到达时间为主、截止时间为辅”的优先度选择可派发任务，
        快照中的 waiting 仍保持原始入队顺序；其余策略严格按先到先服务扫描。
        """
        actions = []
        remaining = []
        if self.mode == "custom":
            order = sorted(self.waiting, key=lambda tid: self._custom_priority(self.tasks[tid], now))
        else:
            order = list(self.waiting)
        for tid in order:
            task = self.tasks.get(tid)
            if task is None or task["status"] != "waiting":
                continue
            # 前驱必须全部成功；否则跳过并保留在队列中
            if any(dep not in self.completed for dep in task["deps"]):
                remaining.append(tid)
                continue
            if now >= task["deadline"]:
                remaining.append(tid)
                continue
            candidates = self._free_candidates(task)
            node = self._select(task, candidates, now, fresh=(tid == fresh_id))
            if node is None:
                remaining.append(tid)
                continue
            actions.append(self._start(task, node, now))
        if self.mode == "custom":
            self.waiting = [tid for tid in self.waiting
                            if self.tasks[tid]["status"] == "waiting"]
        else:
            self.waiting = remaining
        return actions

    # ------------------------------------------------------------------ 事件处理
    def _on_register(self, event, now):
        agent = event["agent"]
        aid = agent["id"]
        old = self.nodes.get(aid)
        if old is None:
            rec = {"id": aid, "cum_cap": 0, "cum_use": 0, "busy": 0}
        else:
            rec = old
        preserve_busy = rec.get("busy", 0) if (old is not None and old.get("online")) else 0
        rec.update({
            "id": aid,
            "skills": list(agent.get("skills") or []),
            "capacity": int(agent["capacity"]),
            "delay": int(agent["delay"]),
            "cost": int(agent["cost"]),
            "busy": preserve_busy,
            "online": True,
        })
        self.nodes[aid] = rec
        return self._dispatch_waiting(now)

    def _on_offline(self, event, now):
        aid = event.get("id")
        rec = self.nodes.get(aid)
        if rec is None or not rec["online"]:
            return []
        rec["online"] = False
        rec["busy"] = 0
        requeued = []
        for tid, agent_id in list(self.active.items()):
            if agent_id == aid:
                del self.active[tid]
                task = self.tasks[tid]
                task["status"] = "waiting"
                task["agent"] = None
                requeued.append(tid)
        if requeued:
            merged = set(tid for tid in self.waiting if self.tasks[tid]["status"] == "waiting")
            merged.update(requeued)
            self.waiting = sorted(merged, key=lambda t: self.tasks[t]["seq"])
        # 节点下线后原任务回到等待队列，可立即改派到其它空闲节点
        return self._dispatch_waiting(now)

    def _on_discover(self, event, now):
        skill = event.get("skill")
        target = event.get("target")
        found = []
        for nid, rec in self.nodes.items():
            if not rec["online"]:
                continue
            if target is not None and nid != target:
                continue
            if skill in rec["skills"]:
                found.append(nid)
        found.sort()
        return [["found", found]]

    def _on_request(self, event, now):
        spec = event["task"]
        tid = spec["id"]
        if tid in self.seen:
            return []
        self.seen.add(tid)
        task = {
            "id": tid,
            "skill": spec["skill"],
            "deadline": int(spec["deadline"]),
            "deps": list(spec.get("deps") or []),
            "target": spec.get("target"),
            "arrival": now,
            "seq": self._seq,
            "status": "waiting",
            "agent": None,
        }
        self._seq += 1
        self.tasks[tid] = task
        self.waiting.append(tid)

        target = task["target"]
        if target is not None:
            rec = self.nodes.get(target)
            exists = (rec is not None and rec["online"]
                      and task["skill"] in rec["skills"])
        else:
            exists = any(rec["online"] and task["skill"] in rec["skills"]
                         for rec in self.nodes.values())
        if not exists or now >= task["deadline"]:
            # 无匹配（或到达时已过截止时刻）立即拒绝
            self.waiting.remove(tid)
            task["status"] = "rejected"
            return [["reject", tid]]
        return self._dispatch_waiting(now, fresh_id=tid)

    def _on_done(self, event, now):
        tid = event.get("id")
        agent_id = event.get("agent")
        task = self.tasks.get(tid)
        if task is None or task["status"] != "running":
            return []
        if self.active.get(tid) != agent_id:
            return []                     # 改派后的旧回执：忽略
        rec = self.nodes.get(agent_id)
        if rec is not None and rec["busy"] > 0:
            rec["busy"] -= 1
        del self.active[tid]
        if now >= task["deadline"]:
            task["status"] = "expired"
            return [["expire", tid]] + self._dispatch_waiting(now)
        task["status"] = "done"
        task["finish_time"] = now
        self.completed.add(tid)
        return [["result", tid]] + self._dispatch_waiting(now)

    def _on_cancel(self, event, now):
        tid = event.get("id")
        task = self.tasks.get(tid)
        if task is None or task["status"] not in ("waiting", "running"):
            return []
        freed = False
        if task["status"] == "running":
            agent_id = self.active.pop(tid)
            rec = self.nodes.get(agent_id)
            if rec is not None and rec["busy"] > 0:
                rec["busy"] -= 1
            freed = True
        else:
            self.waiting.remove(tid)
        task["status"] = "cancelled"
        task["agent"] = None
        actions = [["cancelled", tid]]
        if freed:
            actions += self._dispatch_waiting(now)
        return actions

    def _on_tick(self, event, now):
        live = [t for t in self.tasks.values()
                if t["status"] in ("waiting", "running") and t["deadline"] <= now]
        if not live:
            return []
        live.sort(key=lambda t: (t["deadline"], t["seq"]))
        actions = []
        expired_ids = set()
        for task in live:
            tid = task["id"]
            if task["status"] == "running":
                agent_id = self.active.pop(tid)
                rec = self.nodes.get(agent_id)
                if rec is not None and rec["busy"] > 0:
                    rec["busy"] -= 1
            else:
                if tid in self.waiting:
                    self.waiting.remove(tid)
            task["status"] = "expired"
            task["agent"] = None
            expired_ids.add(tid)
            actions.append(["expire", tid])
        actions += self._dispatch_waiting(now)
        return actions
