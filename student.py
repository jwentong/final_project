"""AgentSwitch 应用层任务交换机。只依赖 Python 3.12 标准库与教师提供的 baselines.py。"""

import random
from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}          # 节点 ID -> agent 属性
        self.tasks = {}          # 已提交任务 ID -> 任务属性（用于重复请求判定）
        self.waiting = []        # 等待队列，按入队顺序
        self.running = {}        # 任务 ID -> 当前执行节点
        self.completed = set()   # 已成功交付的任务
        self.terminal = set()    # 已进入终态的任务
        self.cursor = 0          # 轮询游标
        self.rng = random.Random(42)
        self.now = 0

    def snapshot(self):
        """只读快照：在线节点升序、等待队列按入队顺序、活动任务映射到执行节点。"""
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": dict(self.running),
        }

    def step(self, event):
        """处理当前事件，返回动作列表；没有动作时返回 []。"""
        self.now = event["time"]
        kind = event["type"]
        mode = event.get("mode", "static")
        if kind == "register":
            agent = event["agent"]
            self.nodes[agent["id"]] = dict(agent)
            return []
        if kind == "offline":
            return self._offline(event["id"], mode)
        if kind == "discover":
            return [["found", self._discover(event["skill"], event.get("target"))]]
        if kind == "request":
            return self._request(event["task"], mode)
        if kind == "done":
            return self._done(event, mode)
        if kind == "cancel":
            return self._cancel(event, mode)
        if kind == "tick":
            return self._tick(mode)
        return []

    def _busy(self, node_id):
        return sum(1 for current in self.running.values() if current == node_id)

    def _discover(self, skill, target):
        return sorted(
            aid for aid, agent in self.nodes.items()
            if skill in agent["skills"] and (target is None or aid == target)
        )

    def _offline(self, node_id, mode):
        """移除节点，原执行中的任务回到等待队首并允许立即改路。"""
        self.nodes.pop(node_id, None)
        affected = [tid for tid, aid in self.running.items() if aid == node_id]
        for tid in affected:
            del self.running[tid]
        if affected:
            self.waiting = affected + self.waiting
        return self._schedule(mode)

    def _request(self, task, mode):
        tid = task["id"]
        if tid in self.tasks:
            return []
        self.tasks[tid] = dict(task)
        if not self._discover(task["skill"], task["target"]):
            self.terminal.add(tid)
            return [["reject", tid]]
        self.waiting.append(tid)
        return self._schedule(mode)

    def _done(self, event, mode):
        tid = event["id"]
        if self.running.get(tid) != event["agent"]:
            return []
        del self.running[tid]
        self.terminal.add(tid)
        self.completed.add(tid)
        return [["result", tid]] + self._schedule(mode)

    def _cancel(self, event, mode):
        tid = event["id"]
        if tid not in self.tasks or tid in self.terminal:
            return []
        if tid in self.running:
            del self.running[tid]
        elif tid in self.waiting:
            self.waiting.remove(tid)
        else:
            return []
        self.terminal.add(tid)
        return [["cancelled", tid]] + self._schedule(mode)

    def _tick(self, mode):
        actions = []
        for tid in list(self.waiting) + list(self.running):
            if tid in self.terminal or self.tasks[tid]["deadline"] > self.now:
                continue
            if tid in self.running:
                del self.running[tid]
            elif tid in self.waiting:
                self.waiting.remove(tid)
            self.terminal.add(tid)
            actions.append(["expire", tid])
        return actions + self._schedule(mode)

    def _choose(self, candidates, task, mode):
        """custom 策略：先排除必超时节点，再按时延裕度与容量利用率加权评分。

        评分 = 0.8 * delay / slack + 1.5 * busy / capacity，平手时优先单位容量成本低、
        ID 小的节点。成本不进入主评分，因为仿真成本在 C<=4 时收益封顶，过度压低费用
        会把任务集中到慢节点并降低公平性指数；减少超时重试本身已降低单位成功成本。
        """
        if mode != "custom":
            return choose(candidates, mode, self.cursor, self.rng)
        feasible = [a for a in candidates if self.now + a["delay"] < task["deadline"]]
        pool = feasible or candidates
        slack = max(1, task["deadline"] - self.now)
        return min(pool, key=lambda a: (
            0.8 * a["delay"] / slack + 1.5 * a["busy"] / a["capacity"],
            a["cost"] / a["capacity"],
            a["id"],
        ))

    def _schedule(self, mode):
        """先到先服务，跳过前驱未完成的任务，一次事件内可连续调度多个就绪任务。"""
        actions = []
        changed = True
        while changed:
            changed = False
            for tid in list(self.waiting):
                if tid in self.terminal or tid in self.running:
                    continue
                task = self.tasks[tid]
                if not all(dep in self.completed for dep in task["deps"]):
                    continue
                candidates = []
                for aid, agent in self.nodes.items():
                    busy = self._busy(aid)
                    if (task["skill"] in agent["skills"]
                            and task["target"] in (None, aid)
                            and busy < agent["capacity"]):
                        candidates.append(dict(agent, busy=busy))
                if not candidates:
                    continue
                pick = self._choose(candidates, task, mode)
                if pick is None:
                    continue
                self.running[tid] = pick["id"]
                self.waiting.remove(tid)
                actions.append(["start", tid, pick["id"]])
                if mode == "round_robin":
                    self.cursor += 1
                changed = True
        return actions
