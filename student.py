"""AgentSwitch 交换机核心实现。只依赖 Python 3.12 标准库和 baselines.py。"""
import random
import baselines


class Switch:
    def __init__(self):
        self.nodes = {}          # 节点 id -> 节点信息
        self.tasks = {}          # 任务 id -> 任务信息
        self.waiting = []        # 等待任务 id，按入队顺序
        self.active = {}         # 任务 id -> 执行节点 id
        self.completed = set()   # 已成功交付的任务 id
        self.seq = 0             # 任务入队序号
        self.cursor = 0          # round_robin 游标
        self.rng = random.Random(42)

    def snapshot(self):
        online = sorted(
            nid for nid, node in self.nodes.items()
            if node.get("online", True)
        )
        return {
            "online": online,
            "waiting": list(self.waiting),
            "active": dict(self.active),
        }

    def _matching_nodes(self, skill, target=None):
        result = []
        for node in self.nodes.values():
            if not node.get("online", True):
                continue
            if skill not in node["skills"]:
                continue
            if target is not None and node["id"] != target:
                continue
            result.append(node)
        return result

    def _available(self, skill, target=None):
        return [
            node for node in self._matching_nodes(skill, target)
            if node["busy"] < node["capacity"]
        ]

    def _deps_ready(self, task):
        return all(dep in self.completed for dep in task.get("deps", []))

    def _filter_for_custom(self, candidates, task, time):
        deadline = task.get("deadline")
        if deadline is None:
            return candidates
        return [
            node for node in candidates
            if time + node["delay"] < deadline
        ]

    def _choose(self, candidates, mode, task=None, time=None):
        if mode == "custom":
            if task is not None and time is not None:
                candidates = self._filter_for_custom(candidates, task, time)
            if not candidates:
                return None
            return min(
                candidates,
                key=lambda node: (
                    node["busy"] / node["capacity"] if node["capacity"] else 0,
                    node["delay"],
                    node["cost"],
                    node["id"],
                ),
            )
        return baselines.choose(candidates, mode, self.cursor, self.rng)

    def _start_task(self, task, node, time, actions, mode):
        tid = task["id"]
        node["busy"] += 1
        self.active[tid] = node["id"]

        task["status"] = "running"
        task["agent"] = node["id"]
        task["start_time"] = time
        task["expected_finish"] = time + node["delay"]

        actions.append(["start", tid, node["id"]])

        if mode == "round_robin":
            self.cursor += 1

    def _schedule_waiting(self, time, mode):
        actions = []
        i = 0

        while i < len(self.waiting):
            tid = self.waiting[i]
            task = self.tasks.get(tid)

            if task is None or task.get("status") not in ("waiting", "pending"):
                self.waiting.pop(i)
                continue

            if not self._deps_ready(task):
                i += 1
                continue

            candidates = self._available(task["skill"], task.get("target"))
            if not candidates:
                i += 1
                continue

            node = self._choose(candidates, mode, task, time)
            if node is None:
                i += 1
                continue
            self.waiting.pop(i)
            self._start_task(task, node, time, actions, mode)

        return actions

    def _on_register(self, event):
        data = event["agent"]
        nid = data["id"]
        skills = list(data.get("skills", []))

        if nid in self.nodes:
            node = self.nodes[nid]
            node["skills"] = skills
            node["capacity"] = int(data.get("capacity", 1))
            node["delay"] = data.get("delay", 2)
            node["cost"] = data.get("cost", 2)
            node["online"] = True
        else:
            self.nodes[nid] = {
                "id": nid,
                "skills": skills,
                "capacity": int(data.get("capacity", 1)),
                "delay": data.get("delay", 2),
                "cost": data.get("cost", 2),
                "busy": 0,
                "online": True,
            }

        return []

    def _on_discover(self, event):
        skill = event["skill"]
        target = event.get("target")
        ids = sorted(node["id"] for node in self._matching_nodes(skill, target))
        return [["found", ids]]

    def _on_request(self, event):
        time = event.get("time", 0)
        mode = event.get("mode", "static")
        data = event["task"]
        tid = data["id"]

        if tid in self.tasks:
            return []

        self.seq += 1
        task = {
            "id": tid,
            "skill": data["skill"],
            "deadline": data["deadline"],
            "deps": list(data.get("deps", [])),
            "target": data.get("target"),
            "status": "pending",
            "seq": self.seq,
        }
        self.tasks[tid] = task

        matching = self._matching_nodes(task["skill"], task.get("target"))
        if not matching:
            task["status"] = "rejected"
            return [["reject", tid]]

        if not self._deps_ready(task):
            task["status"] = "waiting"
            self.waiting.append(tid)
            return []

        candidates = [
            node for node in matching
            if node["busy"] < node["capacity"]
        ]
        if not candidates:
            task["status"] = "waiting"
            self.waiting.append(tid)
            return []

        node = self._choose(candidates, mode, task, time)
        if node is None:
            task["status"] = "waiting"
            self.waiting.append(tid)
            return []
        actions = []
        self._start_task(task, node, time, actions, mode)
        return actions

    def _on_done(self, event):
        tid = event["id"]
        agent = event["agent"]
        time = event.get("time", 0)
        mode = event.get("mode", "static")

        if self.active.get(tid) != agent:
            return []

        task = self.tasks.get(tid)
        if task is None or task.get("status") != "running":
            return []

        if time < task.get("expected_finish", 0):
            return []

        # 同一时刻先到期，再完成；到达截止时刻不再交付。
        if time >= task.get("deadline", float("inf")):
            del self.active[tid]
            node = self.nodes.get(agent)
            if node is not None:
                node["busy"] = max(0, node["busy"] - 1)
            task["status"] = "expired"
            actions = [["expire", tid]]
            actions.extend(self._schedule_waiting(time, mode))
            return actions

        del self.active[tid]
        node = self.nodes.get(agent)
        if node is not None:
            node["busy"] = max(0, node["busy"] - 1)

        task["status"] = "done"
        self.completed.add(tid)

        actions = [["result", tid]]
        actions.extend(self._schedule_waiting(time, mode))
        return actions

    def _on_cancel(self, event):
        tid = event["id"]
        time = event.get("time", 0)
        mode = event.get("mode", "static")

        task = self.tasks.get(tid)
        if task is None or task.get("status") in (
            "done", "rejected", "expired", "cancelled"
        ):
            return []

        if task.get("status") not in ("running", "waiting", "pending"):
            return []

        if tid in self.active:
            agent = self.active.pop(tid)
            node = self.nodes.get(agent)
            if node is not None:
                node["busy"] = max(0, node["busy"] - 1)
        elif tid in self.waiting:
            self.waiting.remove(tid)

        task["status"] = "cancelled"
        actions = [["cancelled", tid]]
        actions.extend(self._schedule_waiting(time, mode))
        return actions

    def _on_offline(self, event):
        nid = event["id"]
        time = event.get("time", 0)
        mode = event.get("mode", "static")

        node = self.nodes.get(nid)
        if node is None or not node.get("online", True):
            return []

        affected = [
            tid for tid, agent in list(self.active.items())
            if agent == nid
        ]
        affected.sort(
            key=lambda tid: self.tasks.get(tid, {}).get("seq", 0)
        )

        node["online"] = False
        node["busy"] = 0

        for tid in affected:
            del self.active[tid]
            task = self.tasks.get(tid)
            if task is not None:
                task["status"] = "waiting"
                if tid in self.waiting:
                    self.waiting.remove(tid)
                self.waiting.append(tid)

        return self._schedule_waiting(time, mode)

    def _on_tick(self, event):
        time = event.get("time", 0)
        mode = event.get("mode", "static")

        due = []
        for task in self.tasks.values():
            if (
                task.get("status") in ("waiting", "running", "pending")
                and task["deadline"] <= time
            ):
                due.append(task)

        due.sort(key=lambda task: task.get("seq", 0))

        actions = []
        for task in due:
            tid = task["id"]

            if tid in self.active:
                agent = self.active.pop(tid)
                node = self.nodes.get(agent)
                if node is not None:
                    node["busy"] = max(0, node["busy"] - 1)
            elif tid in self.waiting:
                self.waiting.remove(tid)

            task["status"] = "expired"
            actions.append(["expire", tid])

        actions.extend(self._schedule_waiting(time, mode))
        return actions

    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        typ = event.get("type")

        if typ == "register":
            return self._on_register(event)
        if typ == "discover":
            return self._on_discover(event)
        if typ == "request":
            return self._on_request(event)
        if typ == "done":
            return self._on_done(event)
        if typ == "cancel":
            return self._on_cancel(event)
        if typ == "offline":
            return self._on_offline(event)
        if typ == "tick":
            return self._on_tick(event)
        if typ == "snapshot":
            return self.snapshot()

        return []