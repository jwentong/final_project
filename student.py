"""面向能力的在线任务交换。每个 Switch 实例有独立的时钟状态和随机源。"""
from collections import defaultdict
from heapq import heappop, heappush
import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.index = defaultdict(set)
        self.live = {}
        self.seen = set()
        self.success = set()
        self.waiting = {}             # 有序集合，故障重入队追加到末尾
        self.active = {}              # 任务 -> 当前节点
        self.earliest = {}            # 新一轮最早可返回的时刻
        self.deadlines = []           # (截止时刻, 进入次序, 任务 ID)
        self.cursor = 0
        self.rng = random.Random(42)
        self.history = defaultdict(lambda: [0, 0])  # 已用位秒、在线容量秒

    def snapshot(self):
        return {"online": sorted(self.nodes), "waiting": list(self.waiting),
                "active": self.active.copy()}

    def _account(self, node, now):
        # 只在容量、占用变化或比较候选时积分，离线时段不计入分母。
        dt = now - node["since"]
        totals = self.history[node["id"]]
        totals[0] += dt * node["busy"]
        totals[1] += dt * node["capacity"]
        node["since"] = now
        return totals[0] / max(1, totals[1])

    def _detach(self, key, now):
        old = self.nodes.pop(key, None)
        if old:
            self._account(old, now)
            for skill in old["skills"]:
                self.index[skill].discard(key)
            return old["busy"]
        return 0

    def _matches(self, obj):
        pool = self.index.get(obj["skill"], ())
        target = obj.get("target")
        if target is None:
            return pool
        return (target,) if target in pool else ()

    def _finish(self, key, now, op, actions):
        self.live.pop(key)
        self.waiting.pop(key, None)
        if key in self.active:
            node = self.nodes[self.active.pop(key)]
            self._account(node, now)
            node["busy"] -= 1
            del self.earliest[key]
        if op == "result":
            self.success.add(key)
        actions.append([op, key])

    def _pick(self, task, now, mode):
        pool = [self.nodes[i] for i in self._matches(task)
                if self.nodes[i]["busy"] < self.nodes[i]["capacity"]]
        if mode != "custom":
            return choose(pool, mode, self.cursor, self.rng)
        slack = task["deadline"] - now

        def priority(node):
            # 以秒为比较尺度。紧迫时缩小费用和均衡项的影响。
            ratio = self._account(node, now)
            load = node["busy"] / node["capacity"]
            tradeoff = 0.55 * node["cost"] + 8 * ratio + 2 * load
            return (node["delay"] + min(1, slack / 20) * tradeoff, node["id"])

        # 与执行器使用相同的加法，避免分数秒相减时把同刻到期误判为可行。
        feasible = (n for n in pool if now + n["delay"] < task["deadline"])
        return min(feasible, key=priority, default=None)

    def _schedule(self, now, mode, actions):
        for key in list(self.waiting):
            task = self.live[key]
            if not self.success.issuperset(task["deps"]):
                continue
            node = self._pick(task, now, mode)
            if node is None:
                continue
            del self.waiting[key]
            self._account(node, now)
            node["busy"] += 1
            self.active[key] = node["id"]
            self.earliest[key] = now + node["delay"]
            self.cursor += 1
            actions.append(["start", key, node["id"]])

    def step(self, event):
        now, kind = event["time"], event["type"]
        key = event.get("id")
        actions = []
        while self.deadlines and self.deadlines[0][0] <= now:
            _, _, expired = heappop(self.deadlines)
            if expired in self.live:
                self._finish(expired, now, "expire", actions)

        if kind == "register":
            agent = event["agent"]
            name = agent["id"]
            busy = self._detach(name, now)
            self.nodes[name] = dict(agent, skills=tuple(agent["skills"]), busy=busy, since=now)
            for skill in agent["skills"]:
                self.index[skill].add(name)
        elif kind == "offline":
            self._detach(key, now)
            for task_id, owner in list(self.active.items()):
                if owner == key:
                    del self.active[task_id], self.earliest[task_id]
                    self.waiting[task_id] = None
        elif kind == "discover":
            actions.append(["found", sorted(self._matches(event))])
        elif kind == "request":
            task = event["task"]
            key = task["id"]
            if key not in self.seen:
                self.seen.add(key)
                if task["deadline"] <= now:
                    actions.append(["expire", key])
                elif not self._matches(task):
                    actions.append(["reject", key])
                else:
                    self.live[key] = dict(task, deps=tuple(task["deps"]))
                    self.waiting[key] = None
                    heappush(self.deadlines, (task["deadline"], len(self.seen), key))
        elif kind == "done":
            if self.active.get(key) == event["agent"] and now >= self.earliest[key]:
                self._finish(key, now, "result", actions)
        elif kind == "cancel" and key in self.live:
            self._finish(key, now, "cancelled", actions)

        self._schedule(now, event["mode"], actions)
        return actions
