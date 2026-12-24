"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。

交换机需要与评测端仿真器严格保持状态一致：
注册表 nodes、每节点已占并发 load、运行中任务 running、
按到达序维护的等待队列 waiting、已完成任务 completed。
任何一处不一致都会触发协议错误（非法调度 / 未处理回执等），使该场景得 0 分。
"""

import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}        # id -> {id, skills, capacity, delay, cost}
        self.load = {}         # id -> 当前已占并发位
        self.running = {}      # task_id -> node_id
        self.waiting = []      # 等待任务编号，按到达（入队）顺序
        self.task_info = {}    # task_id -> {skill, deadline, deps, target}
        self.completed = set() # 已成功交付的任务编号
        self.submitted = set() # 出现过的任务编号（用于重复请求忽略）
        self.skill_nodes = {}  # skill -> set(node_id)，用于快速定位
        self.time = 0
        self.cursor = 0        # round_robin 轮询游标
        self.rng = random.Random(42)
        self.usage_time = {}    # node -> 累计占用并发位时间（与仿真器同口径）
        self.capacity_time = {} # node -> 累计在线容量时间
        self.last_time = 0

    # ------------------------------------------------------------------ #
    # 对外接口
    # ------------------------------------------------------------------ #
    def step(self, event):
        self.time = event.get("time", self.time)
        # 与仿真器同步累积容量时间与占用时间，用于公平性（Jain）口径一致的调度。
        dt = self.time - self.last_time
        if dt > 0:
            for nid in self.nodes:
                capacity = self.nodes[nid]["capacity"]
                self.capacity_time[nid] = self.capacity_time.get(nid, 0) + dt * capacity
                self.usage_time[nid] = self.usage_time.get(nid, 0) + dt * self.load.get(nid, 0)
        self.last_time = self.time

        kind = event["type"]
        mode = event.get("mode", "custom")

        if kind == "register":
            self._register(event["agent"])
        elif kind == "offline":
            self._offline(event["id"])
        elif kind == "discover":
            return self._discover(event)
        elif kind == "request":
            actions = self._request(event["task"], mode)
            actions += self._dispatch(mode)
            return actions
        elif kind == "done":
            actions = self._done(event["id"], event["agent"])
            actions += self._dispatch(mode)
            return actions
        elif kind == "cancel":
            actions = self._cancel(event["id"])
            actions += self._dispatch(mode)
            return actions
        elif kind == "tick":
            actions = self._tick()
            actions += self._dispatch(mode)
            return actions

        # register / offline 不产生终态动作，只触发排队任务调度。
        return self._dispatch(mode)

    def snapshot(self):
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": {tid: self.running[tid] for tid in sorted(self.running)},
        }

    # ------------------------------------------------------------------ #
    # 事件处理
    # ------------------------------------------------------------------ #
    def _register(self, agent):
        aid = agent["id"]
        if aid in self.nodes:
            for skill in self.nodes[aid]["skills"]:
                bucket = self.skill_nodes.get(skill)
                if bucket:
                    bucket.discard(aid)
            self.nodes[aid].update(agent)
        else:
            self.nodes[aid] = dict(agent)
            self.load[aid] = 0
        for skill in agent["skills"]:
            self.skill_nodes.setdefault(skill, set()).add(aid)

    def _offline(self, aid):
        if aid in self.nodes:
            for skill in self.nodes[aid]["skills"]:
                bucket = self.skill_nodes.get(skill)
                if bucket:
                    bucket.discard(aid)
            del self.nodes[aid]
            self.load.pop(aid, None)
        interrupted = []
        for tid, node in list(self.running.items()):
            if node == aid:
                interrupted.append(tid)
                del self.running[tid]
        # 原执行中任务回到等待队列，并允许立即改路。
        if interrupted:
            self.waiting = interrupted + self.waiting

    def _discover(self, event):
        skill = event["skill"]
        target = event.get("target")
        bucket = self.skill_nodes.get(skill, ())
        if target is None:
            matches = sorted(bucket)
        else:
            matches = [target] if target in bucket else []
        return [["found", matches]]

    def _request(self, task, mode):
        tid = task["id"]
        if tid in self.submitted:
            return []
        self.submitted.add(tid)

        info = {
            "skill": task["skill"],
            "deadline": task["deadline"],
            "deps": list(task["deps"]),
            "target": task["target"],
        }
        # 防御：已过截止时间则无法启动，立即拒绝。
        if self.time >= task["deadline"]:
            return [["reject", tid]]
        self.task_info[tid] = info

        bucket = self.skill_nodes.get(task["skill"], ())
        has_match = any(
            (task["target"] is None or nid == task["target"]) for nid in bucket
        )
        if not has_match:
            self.task_info.pop(tid, None)
            return [["reject", tid]]

        if self.completed.issuperset(info["deps"]):
            free = self._free_nodes(info)
            if free:
                node = self._choose_node(free, mode, info)
                if node is not None:
                    self._start(tid, node)
                    return [["start", tid, node]]

        self.waiting.append(tid)
        return []

    def _done(self, tid, agent):
        if self.running.get(tid) == agent:
            node = self.running.pop(tid)
            self.load[node] -= 1
            self.completed.add(tid)
            self.task_info.pop(tid, None)
            return [["result", tid]]
        return []

    def _cancel(self, tid):
        if tid in self.running:
            node = self.running.pop(tid)
            self.load[node] -= 1
            self.task_info.pop(tid, None)
            return [["cancelled", tid]]
        if tid in self.waiting:
            self.waiting.remove(tid)
            self.task_info.pop(tid, None)
            return [["cancelled", tid]]
        return []

    def _tick(self):
        actions = []
        due = [tid for tid in self.task_info if self.task_info[tid]["deadline"] <= self.time]
        for tid in due:
            if tid in self.running:
                node = self.running.pop(tid)
                self.load[node] -= 1
            elif tid in self.waiting:
                self.waiting.remove(tid)
            self.task_info.pop(tid, None)
            actions.append(["expire", tid])
        return actions

    # ------------------------------------------------------------------ #
    # 调度
    # ------------------------------------------------------------------ #
    def _dispatch(self, mode):
        if not self.waiting:
            return []
        if mode == "custom":
            order = sorted(self.waiting, key=lambda tid: (self.task_info[tid]["deadline"], tid))
        else:
            order = list(self.waiting)

        started = set()
        actions = []
        for tid in order:
            info = self.task_info.get(tid)
            if info is None:
                continue
            if not self.completed.issuperset(info["deps"]):
                continue
            if self.time >= info["deadline"]:
                continue
            free = self._free_nodes(info)
            if not free:
                continue
            node = self._choose_node(free, mode, info)
            if node is None:
                continue
            self._start(tid, node)
            started.add(tid)
            actions.append(["start", tid, node])

        if started:
            self.waiting = [tid for tid in self.waiting if tid not in started]
        return actions

    def _free_nodes(self, info):
        bucket = self.skill_nodes.get(info["skill"], ())
        if info["target"] is None:
            return [nid for nid in bucket if self.load[nid] < self.nodes[nid]["capacity"]]
        nid = info["target"]
        return [nid] if nid in bucket and self.load[nid] < self.nodes[nid]["capacity"] else []

    def _choose_node(self, candidates, mode, info):
        if mode == "custom":
            return self._choose_custom(candidates, info)
        pool = [
            {"id": nid, "busy": self.load[nid], "capacity": self.nodes[nid]["capacity"]}
            for nid in candidates
        ]
        chosen = choose(pool, mode, self.cursor, self.rng)
        if chosen is None:
            return None
        if mode == "round_robin":
            self.cursor += 1
        return chosen["id"]

    def _choose_custom(self, candidates, info):
        feasible = [
            nid for nid in candidates
            if self.time + self.nodes[nid]["delay"] < info["deadline"]
        ]
        if not feasible:
            return None
        # 优先按“占用时间 / 容量时间”均衡（与 Jain 指数同口径），
        # 再按成本、时延、ID 逐级打破平局。已在时间 0 无历史时退化为最小负载。
        return min(feasible, key=lambda nid: (
            self._future_util(nid),
            self.nodes[nid]["cost"],
            self.nodes[nid]["delay"],
            nid,
        ))

    def _future_util(self, nid):
        """该节点再加一个任务后的近似利用率（占用时间 / 容量时间）。"""
        capacity_time = self.capacity_time.get(nid, 0)
        if capacity_time <= 0:
            return self.load[nid] / self.nodes[nid]["capacity"]
        usage_time = self.usage_time.get(nid, 0)
        return (usage_time + self.nodes[nid]["delay"]) / capacity_time

    def _start(self, tid, node):
        self.running[tid] = node
        self.load[node] += 1
