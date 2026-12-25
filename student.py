"""只依赖 Python 3.12 标准库。每个场景创建一个独立的 Switch。"""

import random
from baselines import choose


class Switch:
    def __init__(self):
        self.mode = "static"
        self.now = 0
        self.rng = random.Random(42)
        self.cursor = 0
        self.seq_counter = 0
        self.nodes = {}
        self.tasks = {}
        self.waiting = []
        self.active = {}

    # ---------- 对外接口 ----------

    def step(self, event):
        """处理当前事件，返回动作列表；snapshot 事件返回快照字典。"""
        kind = event.get("type")
        now = event.get("time", self.now)
        self.now = now

        mode = event.get("mode")
        if mode in {"static", "random", "round_robin", "least_load", "custom"}:
            self.mode = mode

        if kind == "snapshot":
            return self.snapshot()
        if kind == "reset":
            return self._reset()
        if kind == "register":
            return self._handle_register(event, now)
        if kind == "offline":
            return self._handle_offline(event, now)
        if kind == "discover":
            return self._handle_discover(event)
        if kind == "request":
            return self._handle_request(event, now)
        if kind == "done":
            return self._handle_done(event, now)
        if kind == "cancel":
            return self._handle_cancel(event, now)
        if kind == "tick":
            return self._handle_tick(event, now)
        return []

    def snapshot(self):
        online = sorted(
            nid for nid, n in self.nodes.items() if n.get("online", False)
        )
        waiting = [tid for tid in self.waiting
                   if tid in self.tasks and self.tasks[tid]["state"] == "waiting"]
        active = {tid: self.active[tid] for tid in sorted(self.active)}
        return {
            "online": online,
            "waiting": waiting,
            "active": active,
        }

    # ---------- 事件处理 ----------

    def _reset(self):
        self.__init__()
        return []

    def _handle_register(self, event, now):
        agent = event.get("agent") or {}
        nid = agent.get("id")
        if nid is None:
            return []

        old = self.nodes.get(nid)
        busy = 0
        if old is not None and old.get("online", False):
            # 重复注册更新能力并保留占用
            busy = old.get("busy", 0)

        self.nodes[nid] = {
            "id": nid,
            "skills": list(agent.get("skills") or []),
            "capacity": max(0, int(agent.get("capacity", 1))),
            "delay": agent.get("delay", 0),
            "cost": agent.get("cost", 0),
            "busy": busy,
            "online": True,
        }
        return self._dispatch(now)

    def _handle_offline(self, event, now):
        nid = event.get("id")
        node = self.nodes.get(nid)
        if node is None or not node.get("online", False):
            return []

        # 先收集该节点上的活动任务，按请求顺序回等待队列
        affected = []
        for tid, owner in list(self.active.items()):
            if owner == nid:
                affected.append(self.tasks[tid])
        affected.sort(key=lambda t: t["seq"])

        node["online"] = False
        node["busy"] = 0

        for task in affected:
            tid = task["id"]
            self.active.pop(tid, None)
            task["state"] = "waiting"
            task["agent"] = None
            task["start_time"] = None
            task["expected_finish"] = None
            self.waiting.append(tid)

        return self._dispatch(now)

    def _handle_discover(self, event):
        skill = event.get("skill")
        target = event.get("target")
        ids = []
        for nid, node in self.nodes.items():
            if not node.get("online", False):
                continue
            if skill is not None and skill not in node.get("skills", []):
                continue
            if target is not None and nid != target:
                continue
            ids.append(nid)
        ids.sort()
        return [["found", ids]]

    def _handle_request(self, event, now):
        task_in = event.get("task") or {}
        tid = task_in.get("id")
        if tid is None:
            return []

        # 重复编号忽略
        if tid in self.tasks:
            return []

        task = {
            "id": tid,
            "skill": task_in.get("skill"),
            "deadline": task_in.get("deadline"),
            "deps": list(task_in.get("deps") or []),
            "target": task_in.get("target"),
            "arrival": now,
            "seq": self.seq_counter,
            "state": "waiting",
            "agent": None,
            "start_time": None,
            "expected_finish": None,
            "attempts": 0,
            "cost_paid": 0,
        }
        self.seq_counter += 1
        self.tasks[tid] = task

        # 到达时已过截止时间，或完全无匹配节点，立即拒绝
        if task["deadline"] <= now:
            task["state"] = "rejected"
            return [["reject", tid]]

        if not self._matching_nodes(task):
            task["state"] = "rejected"
            return [["reject", tid]]

        # 先入等待队列，再统一调度，保证等待队列顺序
        self.waiting.append(tid)
        return self._dispatch(now)

    def _handle_done(self, event, now):
        tid = event.get("id")
        agent = event.get("agent")
        task = self.tasks.get(tid)
        if task is None or task["state"] != "active":
            return []

        # 只接受当前匹配执行节点的回执
        if task.get("agent") != agent:
            return []

        # 同刻先处理超时；必须在 deadline 之前交付
        if now >= task["deadline"]:
            self._release_task(task)
            task["state"] = "expired"
            actions = [["expire", tid]]
            actions.extend(self._dispatch(now))
            return actions

        # 忽略早到/旧尝试回执；完成时刻允许晚于理论完成时刻
        expected = task.get("expected_finish")
        if expected is not None and now < expected:
            return []

        # 成功交付并释放资源
        self._release_task(task)
        task["state"] = "completed"
        actions = [["result", tid]]
        actions.extend(self._dispatch(now))
        return actions

    def _handle_cancel(self, event, now):
        tid = event.get("id")
        task = self.tasks.get(tid)
        if task is None or task["state"] not in {"waiting", "active"}:
            return []

        if task["state"] == "active":
            self._release_task(task)
        else:
            if tid in self.waiting:
                self.waiting.remove(tid)

        task["state"] = "cancelled"
        task["agent"] = None
        actions = [["cancelled", tid]]
        actions.extend(self._dispatch(now))
        return actions

    def _handle_tick(self, event, now):
        due = []
        for task in self.tasks.values():
            if task["state"] in {"waiting", "active"} and task["deadline"] <= now:
                due.append(task)
        due.sort(key=lambda t: t["seq"])

        actions = []
        for task in due:
            tid = task["id"]
            if task["state"] == "waiting":
                if tid in self.waiting:
                    self.waiting.remove(tid)
            elif task["state"] == "active":
                self._release_task(task)
            task["state"] = "expired"
            task["agent"] = None
            actions.append(["expire", tid])

        actions.extend(self._dispatch(now))
        return actions

    # ---------- 调度与节点选择 ----------

    def _matching_nodes(self, task):
        skill = task.get("skill")
        target = task.get("target")
        result = []
        for nid, node in self.nodes.items():
            if not node.get("online", False):
                continue
            if skill is not None and skill not in node.get("skills", []):
                continue
            if target is not None and nid != target:
                continue
            result.append(node)
        result.sort(key=lambda n: n["id"])
        return result

    def _deps_done(self, task):
        for dep in task.get("deps", []):
            parent = self.tasks.get(dep)
            if parent is None or parent["state"] != "completed":
                return False
        return True

    def _dispatch(self, now):
        actions = []
        i = 0
        while i < len(self.waiting):
            tid = self.waiting[i]
            task = self.tasks.get(tid)

            if task is None or task["state"] != "waiting":
                self.waiting.pop(i)
                continue

            # 跳过前驱未完成的任务，不阻塞后面的可执行任务
            if not self._deps_done(task):
                i += 1
                continue

            candidates = self._matching_nodes(task)
            if not candidates:
                # 等待中的任务若暂时无匹配，继续等待（可能节点恢复）
                i += 1
                continue

            available = [n for n in candidates if n["busy"] < n["capacity"]]
            if not available:
                i += 1
                continue

            node = self._choose_node(available, task, now)
            if node is None:
                i += 1
                continue

            self.waiting.pop(i)
            self._start_task(task, node, now)
            actions.append(["start", tid, node["id"]])
            # pop 后当前位置是下一个任务，不递增 i

        return actions

    def _choose_node(self, available, task, now):
        pool = sorted(available, key=lambda n: n["id"])
        strategy = self.mode

        if strategy == "custom":
            return self._choose_custom(pool, task, now)

        chosen = choose(pool, strategy, self.cursor, self.rng)
        if chosen is not None and strategy == "round_robin":
            self.cursor += 1
        return chosen

    def _choose_custom(self, pool, task, now):
        deadline = task.get("deadline")

        def key(node):
            finish = now + node["delay"]
            can_finish = deadline is None or finish < deadline
            cap = node["capacity"]
            load = (node["busy"] / cap) if cap > 0 else 1.0
            # 按时优先，其次预计完成早、负载低、成本低、ID 升序
            return (
                0 if can_finish else 1,
                finish,
                load,
                node["cost"],
                node["id"],
            )

        return min(pool, key=key)

    def _start_task(self, task, node, now):
        tid = task["id"]
        task["state"] = "active"
        task["agent"] = node["id"]
        task["start_time"] = now
        task["expected_finish"] = now + node["delay"]
        task["attempts"] += 1
        task["cost_paid"] += node["cost"]

        node["busy"] += 1
        self.active[tid] = node["id"]

    def _release_task(self, task):
        tid = task["id"]
        owner = self.active.pop(tid, None)
        if owner is not None:
            node = self.nodes.get(owner)
            if node is not None and node.get("busy", 0) > 0:
                node["busy"] -= 1