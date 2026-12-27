"""AgentSwitch 学生实现。

只依赖 Python 3.12 标准库和教师提供的 baselines.py。
每个仿真场景创建一个独立的 Switch；标准输出只用于协议动作。

核心状态：
- nodes：在线节点（包含 busy 并发位计数）
- tasks：尚未结束的任务（waiting / active）
- waiting：按首次入队序号排列的等待任务
- active：活动任务编号 -> 执行节点编号
- seen：所有出现过的请求编号（重复请求必须忽略）
- completed：已经成功交付的任务编号（用于前驱判断）
"""

import random

from baselines import choose as choose_baseline


class Switch:
    """应用层任务交换机。"""

    RANDOM_SEED = 42

    # custom 策略的评分常量。越小越优先：
    #   score = delay + COST_WEIGHT*cost + LOAD_WEIGHT*(busy/capacity)
    #           + COUNT_WEIGHT*(dispatches/capacity)
    # 这些常量来自 results/ 中的对照实验调参；默认值在提交时固定。
    CUSTOM_COST_WEIGHT = 1.0
    CUSTOM_LOAD_WEIGHT = 2.0
    CUSTOM_COUNT_WEIGHT = 0.5
    # 累计利用率（忙并发位秒 / 容量秒）的权重，用于改善 Jain 公平性。
    CUSTOM_UTIL_WEIGHT = 256.0

    def __init__(self):
        self._reset_state()

    def _reset_state(self):
        self.nodes = {}
        self.tasks = {}
        self.waiting = []
        self.active = {}
        self.seen = set()
        self.completed = set()
        self.rng = random.Random(self.RANDOM_SEED)
        self.round_robin_cursor = 0
        self._next_seq = 0
        self.now = 0
        # 节点历史累计量：节点编号 -> {"use": 忙并发位*秒, "cap_time": 容量*秒}
        self.history = {}

    # ------------------------------------------------------------------
    # 协议入口
    # ------------------------------------------------------------------
    def step(self, event):
        """处理一个事件，返回动作列表；无动作为 []。"""
        kind = event.get("type")
        if kind == "reset":
            self._reset_state()
            return []
        now = event.get("time", self.now)
        self.now = now
        self._advance_history(now)
        mode = event.get("mode", "static")

        if kind == "register":
            agent = event.get("agent")
            if not isinstance(agent, dict) or agent.get("id") is None:
                return []
            self._register(agent, now)
            return self._schedule(now, mode)

        if kind == "offline":
            node_id = event.get("id")
            node = self.nodes.pop(node_id, None)
            if node is not None:
                self._requeue_active_on(node_id)
            return self._schedule(now, mode)

        if kind == "discover":
            matched = self._matching_nodes(event.get("skill"), event.get("target"))
            return [["found", [node["id"] for node in matched]]]

        if kind == "request":
            task_data = event.get("task")
            if not isinstance(task_data, dict) or task_data.get("id") is None:
                return []
            return self._accept_request(task_data, now, mode)

        if kind == "done":
            return self._handle_done(event, now, mode)

        if kind == "cancel":
            return self._handle_cancel(event.get("id"), now, mode)

        if kind == "tick":
            return self._handle_tick(now, mode)

        return []

    def snapshot(self):
        """返回在线节点、等待队列和活动任务映射。"""
        online = sorted(self.nodes)
        waiting = [
            task["id"] for task in sorted(self.waiting, key=lambda item: item["seq"])
        ]
        active = {}
        for task_id in sorted(self.active, key=lambda item: self.tasks[item]["seq"]):
            active[task_id] = self.active[task_id]
        return {"online": online, "waiting": waiting, "active": active}

    # ------------------------------------------------------------------
    # 节点与任务状态
    # ------------------------------------------------------------------
    def _register(self, agent, now):
        node_id = agent["id"]
        old = self.nodes.get(node_id)
        busy = old["busy"] if old is not None else 0
        dispatches = old["dispatches"] if old is not None else 0
        self.history.setdefault(node_id, {"use": 0.0, "cap_time": 0.0})
        self.nodes[node_id] = {
            "id": node_id,
            "skills": list(agent.get("skills", [])),
            "capacity": agent.get("capacity", 1),
            "delay": agent.get("delay", 0),
            "cost": agent.get("cost", 0),
            "busy": busy,
            "dispatches": dispatches,
            "last": now,
        }

    def _advance_history(self, now):
        """在事件时刻累计每个在线节点的占用与容量时间（与仿真器口径一致）。"""
        for node in self.nodes.values():
            dt = now - node["last"]
            if dt > 0:
                history = self.history[node["id"]]
                history["use"] += dt * node["busy"]
                history["cap_time"] += dt * node["capacity"]
            node["last"] = now

    def _matching_nodes(self, skill, target):
        """在线、能力匹配且满足可选目标约束的节点，按 ID 升序。"""
        if target is not None:
            node = self.nodes.get(target)
            if node is None or skill not in node["skills"]:
                return []
            return [node]
        return [
            self.nodes[node_id]
            for node_id in sorted(self.nodes)
            if skill in self.nodes[node_id]["skills"]
        ]

    def _requeue_active_on(self, node_id):
        """节点下线时把其运行中任务放回等待队列，并保留首次入队序号。"""
        requeued = []
        for task_id, executing in list(self.active.items()):
            if executing != node_id:
                continue
            self.active.pop(task_id, None)
            task = self.tasks.get(task_id)
            if task is None:
                continue
            task["node"] = None
            task["state"] = "waiting"
            requeued.append(task)
        if requeued:
            self.waiting.extend(requeued)
            self.waiting.sort(key=lambda item: item["seq"])

    def _accept_request(self, task_data, now, mode):
        task_id = task_data["id"]
        if task_id in self.seen:
            # 重复请求必须完全静默，不能再次派发。
            return []
        self.seen.add(task_id)
        self._next_seq += 1

        skill = task_data.get("skill")
        target = task_data.get("target")
        matching = self._matching_nodes(skill, target)
        if not matching:
            return [["reject", task_id]]

        task = {
            "id": task_id,
            "skill": skill,
            "deadline": task_data.get("deadline"),
            "deps": list(task_data.get("deps") or []),
            "target": target,
            "seq": self._next_seq,
            "state": "waiting",
            "node": None,
        }
        self.tasks[task_id] = task
        self.waiting.append(task)
        return self._schedule(now, mode)

    # ------------------------------------------------------------------
    # 完成、取消与到期
    # ------------------------------------------------------------------
    def _handle_done(self, event, now, mode):
        task_id = event.get("id")
        agent_id = event.get("agent")
        task = self.tasks.get(task_id)
        if task is None or task["state"] != "active":
            return []
        if task["node"] != agent_id:
            # 旧执行者或错误执行者的回执无效。
            return []

        if now < task["deadline"]:
            actions = [["result", task_id]]
            self._remove_task(task)
            self.completed.add(task_id)
        else:
            # 约定在截止时刻之前交付；极端情况下回执晚于截止时刻时只做过期处理。
            actions = [["expire", task_id]]
            self._remove_task(task)
        actions.extend(self._schedule(now, mode))
        return actions

    def _handle_cancel(self, task_id, now, mode):
        task = self.tasks.get(task_id)
        if task is None:
            return []
        actions = [["cancelled", task_id]]
        self._remove_task(task)
        # 先返回取消动作，再派发已经就绪的等待任务。
        actions.extend(self._schedule(now, mode))
        return actions

    def _handle_tick(self, now, mode):
        due = [task for task in self.tasks.values() if task["deadline"] <= now]
        due.sort(key=lambda item: item["seq"])
        if not due:
            return []
        due_ids = {task["id"] for task in due}
        # 等待队列中到期的任务一次性移除，保留其余任务的原顺序。
        self.waiting = [task for task in self.waiting if task["id"] not in due_ids]
        actions = []
        for task in due:
            actions.append(["expire", task["id"]])
            self._remove_task(task)
        actions.extend(self._schedule(now, mode))
        return actions

    def _remove_task(self, task):
        """释放任务的并发位并删除活动状态；completed/seen 由调用者决定。"""
        if task["state"] == "active":
            executing = task["node"]
            node = self.nodes.get(executing)
            if node is not None and node["busy"] > 0:
                node["busy"] -= 1
            self.active.pop(task["id"], None)
        self.tasks.pop(task["id"], None)

    # ------------------------------------------------------------------
    # 调度
    # ------------------------------------------------------------------
    def _schedule(self, now, mode):
        """按等待队列顺序尽可能派发。返回新产生的 start 动作。"""
        if not self.waiting or not self.nodes:
            return []

        free_slots = sum(
            max(0, node["capacity"] - node["busy"]) for node in self.nodes.values()
        )
        if free_slots <= 0:
            return []

        actions = []
        remaining = []
        for index, task in enumerate(self.waiting):
            if free_slots <= 0:
                remaining.extend(self.waiting[index:])
                break
            # 任务可能已经因其他状态变化被移除；保持防御性检查。
            if self.tasks.get(task["id"]) is not task or task["state"] != "waiting":
                continue
            if now >= task["deadline"]:
                remaining.append(task)
                continue
            if not self.completed.issuperset(task["deps"]):
                remaining.append(task)
                continue

            pool = [
                node
                for node in self._matching_nodes(task["skill"], task["target"])
                if node["busy"] < node["capacity"]
            ]
            if not pool:
                remaining.append(task)
                continue

            if mode == "custom":
                # 不在截止时刻之前完成的节点不启动；任务继续等待可能出现的更快节点。
                pool = [
                    node
                    for node in pool
                    if now + node["delay"] < task["deadline"]
                ]
                if not pool:
                    remaining.append(task)
                    continue
                node = self._choose_custom(pool, now)
            else:
                node = choose_baseline(
                    pool, mode, self.round_robin_cursor, self.rng
                )

            if node is None:
                remaining.append(task)
                continue

            node["busy"] += 1
            node["dispatches"] += 1
            task["state"] = "active"
            task["node"] = node["id"]
            self.active[task["id"]] = node["id"]
            actions.append(["start", task["id"], node["id"]])
            self.round_robin_cursor += 1
            free_slots -= 1

        self.waiting = remaining
        return actions

    def _choose_custom(self, candidates, now):
        """自定义策略：在可行候选中按延迟、费用、瞬时负载与历史派发次数评分。"""
        cost_weight = self.CUSTOM_COST_WEIGHT
        load_weight = self.CUSTOM_LOAD_WEIGHT
        count_weight = self.CUSTOM_COUNT_WEIGHT
        util_weight = self.CUSTOM_UTIL_WEIGHT

        best = None
        best_key = None
        for node in candidates:
            capacity = node["capacity"]
            utilization = node["busy"] / capacity if capacity else 1.0
            history = self.history.get(node["id"], {"use": 0.0, "cap_time": 0.0})
            history_util = history["use"] / max(1.0, history["cap_time"])
            score = (
                node["delay"]
                + cost_weight * node["cost"]
                + load_weight * utilization
                + count_weight * (node["dispatches"] / capacity if capacity else 0.0)
                + util_weight * history_util
            )
            key = (
                score,
                node["delay"],
                node["cost"],
                utilization,
                history_util,
                node["dispatches"],
                node["id"],
            )
            if best_key is None or key < best_key:
                best = node
                best_key = key
        return best
