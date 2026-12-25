"""在线任务交换机。每个场景独立，时间由输入事件推进。"""
from collections import defaultdict
import heapq
import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.skills = defaultdict(set)
        self.tasks = {}          # 仅保留未决任务
        self.seen = set()
        self.completed = set()
        self.waiting = {}        # 有序集合，重入排在队尾
        self.active = {}
        self.finish = {}
        self.deadlines = []
        self.cursor = 0
        self.rng = random.Random(42)
        self.work = defaultdict(float)

    def snapshot(self):
        return {"online": sorted(self.nodes), "waiting": list(self.waiting),
                "active": self.active.copy()}

    def _remove_node(self, name):
        old = self.nodes.pop(name, None)
        if old:
            for skill in old["skills"]:
                self.skills[skill].discard(name)
        return old

    def _matches(self, query):
        ids = self.skills.get(query["skill"], ())
        target = query.get("target")
        if target is None:
            return ids
        return (target,) if target in ids else ()

    def _end(self, key, op, actions):
        self.tasks.pop(key)
        self.waiting.pop(key, None)
        if key in self.active:
            node = self.active.pop(key)
            self.nodes[node]["busy"] -= 1
            self.finish.pop(key)
        if op == "result":
            self.completed.add(key)
        actions.append([op, key])

    def _choose(self, pool, mode, budget):
        if mode != "custom":
            return choose(pool, mode, self.cursor, self.rng)
        # 等于截止时刻也算超时。暂不可行时留给后续释放或恢复的节点。
        feasible = [a for a in pool if a["delay"] < budget]
        if not feasible:
            return None
        mean = sum(self.work[a["id"]] for a in feasible) / len(feasible)

        def rank(a):
            speed = a["delay"] / budget
            price = a["cost"] / 10
            load = a["busy"] / a["capacity"]
            history = self.work[a["id"]] / (1 + mean)
            return (speed + 0.30 * price + 0.10 * load + 0.08 * history, a["id"])

        return min(feasible, key=rank)

    def _dispatch(self, keys, now, mode, actions):
        for key in keys:
            t = self.tasks[key]
            if not self.completed.issuperset(t["deps"]):
                continue
            pool = []
            for name in self._matches(t):
                node = self.nodes[name]
                if node["busy"] < node["capacity"]:
                    pool.append(node)
            if not pool:
                continue
            node = self._choose(pool, mode, t["deadline"] - now)
            if node is None:
                continue
            name = node["id"]
            self.waiting.pop(key)
            self.active[key] = name
            self.finish[key] = now + node["delay"]
            node["busy"] += 1
            self.work[name] += node["delay"] / node["capacity"]
            self.cursor += 1
            actions.append(["start", key, name])

    def step(self, event):
        kind, now = event["type"], event["time"]
        mode = event.get("mode", "static")
        key = event.get("id")
        actions = []
        rescan = False
        new = ()
        # 以接收次序打破并列。已结束任务的堆项惰性删除。
        while self.deadlines and self.deadlines[0][0] <= now:
            _, _, expired = heapq.heappop(self.deadlines)
            if expired in self.tasks:
                rescan |= expired in self.active
                self._end(expired, "expire", actions)

        if kind == "register":
            a = event["agent"]
            name = a["id"]
            old = self._remove_node(name)
            self.nodes[name] = dict(a, busy=old["busy"] if old else 0)
            for skill in a["skills"]:
                self.skills[skill].add(name)
            rescan = True
        elif kind == "offline":
            self._remove_node(key)
            for job, name in list(self.active.items()):
                if name == key:
                    del self.active[job], self.finish[job]
                    self.waiting[job] = None
            rescan = True
        elif kind == "discover":
            actions.append(["found", sorted(self._matches(event))])
        elif kind == "request":
            t = event["task"]
            job = t["id"]
            if job not in self.seen:
                self.seen.add(job)
                if t["deadline"] <= now:
                    actions.append(["expire", job])
                elif not self._matches(t):
                    actions.append(["reject", job])
                else:
                    self.tasks[job] = t
                    self.waiting[job] = None
                    heapq.heappush(self.deadlines, (t["deadline"], len(self.seen), job))
                    new = (job,)
        elif kind == "cancel" and key in self.tasks:
            rescan |= key in self.active
            self._end(key, "cancelled", actions)
        elif kind == "done":
            # 节点离线后可能以同一 ID 重新接手。旧执行提前返回时不能释放新会话。
            if self.active.get(key) == event["agent"] and now >= self.finish[key]:
                self._end(key, "result", actions)
                rescan = True

        # 单纯到达不会使旧任务获得资源或满足依赖。
        self._dispatch(list(self.waiting) if rescan else new, now, mode, actions)
        return actions
