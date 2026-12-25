"""AgentSwitch：基于当前事件在线交换任务，仅使用标准库及 baselines。"""

import random

from baselines import choose


class Switch:
    # Custom 专用权重：时限归一化时延、成本、当前占用、历史分配公平代理。
    # 仅依据开发集（101、202、303）综合模拟评分选择 fair_a；
    # 独立验证阶段冻结权重，不再根据验证种子修改。
    CUSTOM_WEIGHTS = (1.5, 0.14, 0.10, 0.45)

    def __init__(self):
        # 每组场景独立，节点与任务的状态不能跨场景泄漏。
        self.nodes = {}      # 在线节点 ID -> 能力、容量、时延、费用和占用
        self.tasks = {}      # 未结束任务 ID -> 请求字段
        self.waiting = {}    # 有序等待队列（字典保留插入顺序）
        self.active = {}     # 正在执行的任务 ID -> 执行节点 ID
        self.finish_at = {}  # 按本次派发时的 delay 固定回执时刻
        self.interrupted = {}  # 任务 -> 已中断的执行节点集合
        self.seen = set()    # 全部已收到的任务 ID，保证唯一请求
        self.completed = set()  # 成功完成的前驱
        self.cursor = 0
        self.rng = random.Random(42)
        self.routed_work = {}  # 节点历史已派发的预计执行秒数（含重派）

    def _matching_nodes(self, skill, target):
        """服务发现包含忙节点，只判断在线、能力和指定目标。"""
        return [n for n in self.nodes.values()
                if skill in n["skills"] and target in (None, n["id"])]

    def _register(self, agent):
        node_id = agent["id"]
        busy = self.nodes[node_id]["busy"] if node_id in self.nodes else 0
        # 保存副本，施加新属性时不丢失旧会话的占用。
        self.nodes[node_id] = dict(agent, skills=list(agent["skills"]), busy=busy)

    def _can_start(self, task):
        return self.completed.issuperset(task["deps"])

    def _select(self, candidates, mode, task, now):
        if mode != "custom":
            return choose(candidates, mode, self.cursor, self.rng)

        # 严格截止时间：立即运行也不能按时完成的节点不应浪费并发位和费用。
        # 若当前可用节点均不可行，保留任务等待其他节点释放，由时钟负责到期。
        slack = task["deadline"] - now
        feasible = [n for n in candidates if n["delay"] < slack]
        if not feasible:
            return None
        return self._custom_rank(feasible, slack)

    def _custom_rank(self, feasible, slack):
        """综合代价最小优先；使用历史预计工作量作为公平性的在线代理。"""
        w_delay, w_cost, w_load, w_fair = self.CUSTOM_WEIGHTS
        projected = {
            n["id"]: (self.routed_work.get(n["id"], 0) + n["delay"]) / n["capacity"]
            for n in feasible
        }
        scale = max(1.0, max(projected.values()))

        def key(n):
            score = (w_delay * n["delay"] / slack
                     + w_cost * n["cost"] / 4.0
                     + w_load * n["busy"] / n["capacity"]
                     + w_fair * projected[n["id"]] / scale)
            return score, n["id"]

        return min(feasible, key=key)

    def _try_start(self, task_id, now, mode):
        """尝试接续：检查依赖、时限、能力、目标和可用容量。"""
        task = self.tasks[task_id]
        if now >= task["deadline"] or not self._can_start(task):
            return None
        candidates = [n for n in self._matching_nodes(task["skill"], task["target"])
                      if n["busy"] < n["capacity"]]
        if not candidates:
            return None
        node = self._select(candidates, mode, task, now)
        if node is None:
            return None
        self.waiting.pop(task_id, None)
        self.active[task_id] = node["id"]
        self.finish_at[task_id] = now + node["delay"]
        node["busy"] += 1
        self.cursor += 1
        self.routed_work[node["id"]] = self.routed_work.get(node["id"], 0) + node["delay"]
        return ["start", task_id, node["id"]]

    def _release(self, task_id):
        """解除当前任务的会话；只释放实际属于它的并发位。"""
        self.finish_at.pop(task_id, None)
        node_id = self.active.pop(task_id, None)
        if node_id in self.nodes:
            self.nodes[node_id]["busy"] -= 1

    def _finish(self, task_id, action):
        self._release(task_id)
        self.waiting.pop(task_id, None)
        self.tasks.pop(task_id)
        self.interrupted.pop(task_id, None)
        if action == "result":
            self.completed.add(task_id)
        return [action, task_id]

    def _expire_due(self, now):
        """所有已到期任务先进入终态，包括尚在排队的任务。"""
        overdue = [task_id for task_id, task in self.tasks.items()
                   if now >= task["deadline"]]
        return [self._finish(task_id, "expire") for task_id in overdue]

    def _schedule_waiting(self, now, mode):
        """按入队顺序扫描，跳过未就绪或无容量的任务，不造成队首阻塞。"""
        actions = []
        for task_id in list(self.waiting):
            action = self._try_start(task_id, now, mode)
            if action is not None:
                actions.append(action)
        return actions

    def step(self, event):
        """处理一个信令事件，返回本次产生的全部动作。"""
        kind = event["type"]
        now = event["time"]
        mode = event["mode"]
        # 在处理同一时刻的外部输入之前，统一处理到期任务。
        # 调度放在事件与全部终态之后，确保释放资源后才能开始新会话。
        actions = self._expire_due(now)
        reschedule = bool(actions)
        if kind == "register":
            self._register(event["agent"])
            reschedule = True
        elif kind == "offline":
            node_id = event["id"]
            self.nodes.pop(node_id, None)
            for task_id, owner in list(self.active.items()):
                if owner == node_id:
                    self.interrupted.setdefault(task_id, set()).add(node_id)
                    self._release(task_id)
                    self.waiting[task_id] = None
            reschedule = True
        elif kind == "discover":
            matches = self._matching_nodes(event["skill"], event.get("target"))
            actions.append(["found", sorted(n["id"] for n in matches)])
        elif kind == "request":
            task = event["task"]
            task_id = task["id"]
            if task_id not in self.seen:
                self.seen.add(task_id)
                self.tasks[task_id] = dict(task, deps=list(task["deps"]))
                if now >= task["deadline"]:
                    actions.append(self._finish(task_id, "expire"))
                elif not self._matching_nodes(task["skill"], task["target"]):
                    actions.append(self._finish(task_id, "reject"))
                else:
                    self.waiting[task_id] = None
                    reschedule = True
        elif kind == "done":
            task_id = event["id"]
            # 同一节点恢复后可能再次执行同一任务。协议没有代次字段，
            # 此时用当前派发的完成时刻区分旧回执，与教师仿真器一致。
            owner = event["agent"]
            if (task_id in self.active and self.active[task_id] == owner
                    and (owner not in self.interrupted.get(task_id, ())
                         or now == self.finish_at[task_id])):
                actions.append(self._finish(task_id, "result"))
                reschedule = True
        elif kind == "cancel":
            task_id = event["id"]
            if task_id in self.tasks:
                actions.append(self._finish(task_id, "cancelled"))
                reschedule = True
        # tick 已在进入 step 时统一处理；失效回执不会触发释放或重复交付。
        if reschedule:
            actions.extend(self._schedule_waiting(now, mode))
        return actions

    def snapshot(self):
        """只读快照：按协议顺序返回副本，避免外部改写内部状态。"""
        return {"online": sorted(self.nodes),
                "waiting": list(self.waiting),
                "active": dict(self.active)}
