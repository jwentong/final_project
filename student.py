"""AgentSwitch：面向 AI Agents 的应用层交换机。

只依赖 Python 3.12 标准库与教师提供的 baselines.py。
标准输出留给协议，调试信息请写 sys.stderr。
"""

import random

from baselines import choose


class TaskRecord:
    """一个任务请求的会话记录。"""

    __slots__ = ("id", "skill", "deadline", "deps", "target",
                 "arrival", "state", "node", "attempts", "finish")

    def __init__(self, raw, now):
        self.id = raw["id"]
        self.skill = raw["skill"]
        self.deadline = raw["deadline"]
        self.deps = list(raw.get("deps") or [])
        self.target = raw.get("target")
        self.arrival = now
        self.state = "new"        # new / waiting / running / done / expired / cancelled / rejected
        self.node = None
        self.attempts = 0
        self.finish = None        # 本次派发的预计完成时刻，用于识别旧回执


class Switch:
    def __init__(self):
        self.nodes = {}           # id -> dict(id, skills, capacity, delay, cost, busy)
        self.tasks = {}           # id -> TaskRecord
        self.queue = []           # 等待队列，元素为任务编号，按入队顺序
        self.delivered = set()    # 已成功交付的任务编号，用于前驱判定
        self.cursor = 0           # 轮询游标
        self.rng = random.Random(42)
        self.now = 0
        self.dispatches = 0
        self.cost = 0

    # ------------------------------------------------------------------ 对外接口

    def step(self, event):
        kind = event.get("type")
        now = event.get("time")
        if now is not None:
            self.now = now
        mode = event.get("mode") or "static"

        actions = []
        if kind == "reset":
            return actions

        # 同一时刻先处理到期，再处理本事件
        self._sweep(actions)

        if kind == "register":
            self._on_register(event["agent"], mode, actions)
        elif kind == "offline":
            self._on_offline(event["id"], mode, actions)
        elif kind == "discover":
            self._on_discover(event.get("skill"), event.get("target"), actions)
        elif kind == "request":
            self._on_request(event["task"], mode, actions)
        elif kind == "done":
            self._on_done(event["id"], event.get("agent"), mode, actions)
        elif kind == "cancel":
            self._on_cancel(event["id"], mode, actions)
        elif kind == "tick":
            self._dispatch(mode, actions)
        return actions

    def snapshot(self):
        return {"online": sorted(self.nodes),
                "waiting": list(self.queue),
                "active": {tid: rec.node
                           for tid, rec in sorted(self.tasks.items())
                           if rec.state == "running"}}

    # ------------------------------------------------------------------ 事件处理

    def _on_register(self, agent, mode, actions):
        node = dict(agent)
        old = self.nodes.get(node["id"])
        node["busy"] = old["busy"] if old else 0      # 重复注册保留占用
        self.nodes[node["id"]] = node
        self._dispatch(mode, actions)

    def _on_offline(self, node_id, mode, actions):
        self.nodes.pop(node_id, None)
        # 执行中的任务回到等待队列，按到达顺序排在原有等待任务之前
        back = [rec for rec in self.tasks.values()
                if rec.state == "running" and rec.node == node_id]
        back.sort(key=lambda rec: (rec.arrival, rec.id))
        for rec in back:
            rec.state = "waiting"
            rec.node = None
        if back:
            self.queue = [rec.id for rec in back] + self.queue
            # 等待队列始终按到达时刻排序，改路任务不得插到更早到达的任务之前
            self.queue.sort(key=lambda tid: self.tasks[tid].arrival)
        self._dispatch(mode, actions)

    def _on_discover(self, skill, target, actions):
        found = sorted(a["id"] for a in self.nodes.values()
                       if (skill is None or skill in a["skills"])
                       and (target is None or a["id"] == target))
        actions.append(["found", found])

    def _on_request(self, raw, mode, actions):
        tid = raw["id"]
        if tid in self.tasks:                      # 重复编号忽略
            return
        rec = TaskRecord(raw, self.now)
        self.tasks[tid] = rec

        if self.now >= rec.deadline:               # 到达即过期
            rec.state = "expired"
            actions.append(["expire", tid])
            return

        pool = self._candidates(rec, free_only=False)
        if not pool:                               # 无匹配立即拒绝
            rec.state = "rejected"
            actions.append(["reject", tid])
            return

        if not self._deps_ready(rec):              # 前驱未完成先排队
            rec.state = "waiting"
            self.queue.append(tid)
            return

        free = [a for a in pool if a["busy"] < a["capacity"]]
        if not free:                               # 匹配节点全忙则排队
            rec.state = "waiting"
            self.queue.append(tid)
            return

        self._start(rec, self._pick(rec, free, mode), actions)
        self._dispatch(mode, actions)

    def _on_done(self, tid, agent, mode, actions):
        rec = self.tasks.get(tid)
        if rec is None or rec.state != "running" or rec.node != agent:
            return                                  # 错配回执，忽略
        if self.now < rec.finish:
            return                                  # 早于本次派发的预计完成时刻，是中断前旧回执，作废
        rec.state = "done"
        rec.node = None
        self._release(agent)
        self.delivered.add(tid)
        actions.append(["result", tid])
        self._dispatch(mode, actions)

    def _on_cancel(self, tid, mode, actions):
        rec = self.tasks.get(tid)
        if rec is None or rec.state not in ("running", "waiting"):
            return
        if rec.state == "running":
            self._release(rec.node)
        else:
            try:
                self.queue.remove(tid)
            except ValueError:
                pass
        rec.state = "cancelled"
        rec.node = None
        actions.append(["cancelled", tid])
        self._dispatch(mode, actions)               # 释放后立即补位

    # ------------------------------------------------------------------ 内部工具

    def _release(self, node_id):
        node = self.nodes.get(node_id)
        if node and node["busy"] > 0:
            node["busy"] -= 1

    def _deps_ready(self, rec):
        return all(dep in self.delivered for dep in rec.deps)

    def _candidates(self, rec, free_only=True):
        """在线、能力匹配、目标匹配的节点，按 ID 升序。"""
        out = []
        for node in self.nodes.values():
            if rec.skill not in node["skills"]:
                continue
            if rec.target is not None and rec.target != node["id"]:
                continue
            if free_only and node["busy"] >= node["capacity"]:
                continue
            out.append(node)
        out.sort(key=lambda node: node["id"])
        return out

    def _pick(self, rec, candidates, mode):
        if mode == "custom":
            return self._custom(rec, candidates)
        return choose(candidates, mode, self.cursor, self.rng)

    def _custom(self, rec, candidates):
        """自定义：先保证来得及，再在负载、费用与时延之间折中。"""
        now = self.now
        span = max(1.0, rec.deadline - now)
        best, best_key = None, None
        for node in candidates:
            load = node["busy"] / max(1, node["capacity"])
            finish = now + node["delay"]
            late = finish >= rec.deadline
            risk = 1.0 + (finish - rec.deadline) / span if late else 0.0
            slack = max(0.0, (rec.deadline - finish) / span)
            key = (risk,
                   0.50 * load + 0.30 * (node["cost"] / 10.0) + 0.20 * (1.0 - slack),
                   node["delay"], node["id"])
            if best_key is None or key < best_key:
                best, best_key = node, key
        return best

    def _start(self, rec, node, actions):
        node["busy"] += 1
        rec.state = "running"
        rec.node = node["id"]
        rec.attempts += 1
        rec.finish = self.now + node["delay"]       # 记录本次派发的预计完成时刻
        self.cursor += 1
        self.dispatches += 1
        self.cost += node["cost"]                   # 派发即计费，改路重新计费
        actions.append(["start", rec.id, node["id"]])

    def _dispatch(self, mode, actions):
        """按入队顺序派发已就绪任务，跳过前驱未完成的任务。"""
        while self.queue:
            progressed = False
            for tid in list(self.queue):
                rec = self.tasks.get(tid)
                if rec is None or rec.state != "waiting":
                    self.queue.remove(tid)
                    continue
                if not self._deps_ready(rec):
                    continue
                free = self._candidates(rec, free_only=True)
                if not free:
                    continue
                self.queue.remove(tid)
                self._start(rec, self._pick(rec, free, mode), actions)
                progressed = True
                break
            if not progressed:
                return

    def _sweep(self, actions):
        """清理所有到期任务：先超时，再处理本事件。"""
        now = self.now
        due = [rec for rec in self.tasks.values()
               if rec.state in ("running", "waiting") and now >= rec.deadline]
        if not due:
            return
        due.sort(key=lambda rec: (rec.deadline, rec.arrival, rec.id))
        for rec in due:
            if rec.state == "running":
                self._release(rec.node)
            else:
                try:
                    self.queue.remove(rec.id)
                except ValueError:
                    pass
            rec.state = "expired"
            rec.node = None
            actions.append(["expire", rec.id])
