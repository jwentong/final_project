"""在线任务交换。只处理当前事件，时钟和计费由外部仿真器维护。"""
import heapq
import random
from collections import defaultdict

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.skills = defaultdict(set)
        self.seen = set()
        self.success = set()
        self.live = {}
        self.waiting = {}  # 有序集合，重入队移到末尾
        self.active = {}
        self.finish = {}
        self.invalid = set()
        self.deadlines = []
        self.work = defaultdict(float)  # 每个节点已承诺的服务秒数，按当时容量归一化
        self.has_dependencies = False
        self.cursor = 0
        self.rng = random.Random(42)

    def snapshot(self):
        return dict(online=sorted(self.nodes), waiting=list(self.waiting),
                    active=self.active.copy())

    def _detach(self, node):
        old = self.nodes.pop(node, None)
        if old:
            for skill in old["skills"]:
                self.skills[skill].discard(node)
        return old

    def _matches(self, item):
        pool = self.skills.get(item["skill"], ())
        target = item.get("target")
        if target is None:
            return pool
        return (target,) if target in pool else ()

    def _end(self, key, op, out):
        if key in self.active:
            node = self.active.pop(key)
            self.nodes[node]["busy"] -= 1
            del self.finish[key]
        self.waiting.pop(key, None)
        del self.live[key]
        if op == "result":
            self.success.add(key)
        out.append([op, key])

    def _custom(self, pool, remaining, task):
        # 已观察到协作时，尽快处理可能解锁多个后继的无前驱任务。
        root = self.has_dependencies and not task.get("deps")
        urgency = 1 + (24 / remaining) ** 3

        def rank(a):
            d, price, cap = a["delay"], a["cost"], a["capacity"]
            load = a["busy"] / cap
            if root:
                return d + 0.45 * price + 2 * load, a["id"]
            # 累计工作量中计入部分新任务，避免空闲但极慢的节点过早胜出。
            projected = self.work[a["id"]] + 0.45 * d / cap
            factor = 1 + 0.1 * max(0, price - 3) + 0.025 * d
            return projected * factor + urgency * d + 1.5 * price + 2 * load, a["id"]

        return min((a for a in pool if a["delay"] < remaining), key=rank, default=None)

    def _dispatch(self, now, mode, out):
        order = list(self.waiting)
        if mode == "custom":
            order.sort(key=lambda k: self.live[k]["deadline"])
        # 同一轮只会消耗空位，已无可用位的池无需重复遍历。
        full = set()
        for key in order:
            task = self.live[key]
            group = task["skill"], task.get("target")
            if group in full or not self.success.issuperset(task.get("deps", ())):
                continue
            free = [self.nodes[n] for n in self._matches(task)
                    if self.nodes[n]["busy"] < self.nodes[n]["capacity"]]
            if not free:
                full.add(group)
                continue
            if mode == "custom":
                node = self._custom(free, task["deadline"] - now, task)
                if node is None:
                    continue  # 仍有可能注册更快的节点
            else:
                node = choose(free, mode, self.cursor, self.rng)
            self.work[node["id"]] += node["delay"] / node["capacity"]
            self.cursor += 1
            node["busy"] += 1
            del self.waiting[key]
            self.active[key] = node["id"]
            self.finish[key] = now + node["delay"]
            out.append(["start", key, node["id"]])

    def step(self, event):
        kind, now = event["type"], event["time"]
        key = event.get("id")
        out = []
        while self.deadlines and self.deadlines[0][0] <= now:
            _, _, due = heapq.heappop(self.deadlines)
            if due in self.live:
                self._end(due, "expire", out)

        if kind == "register":
            a = event["agent"]
            node = a["id"]
            old = self._detach(node)
            self.nodes[node] = dict(a, busy=old["busy"] if old else 0)
            for skill in a["skills"]:
                self.skills[skill].add(node)
        elif kind == "offline":
            self._detach(key)
            for k, node in list(self.active.items()):
                if node == key:
                    self.invalid.add((k, node, self.finish.pop(k)))
                    del self.active[k]
                    self.waiting[k] = None
        elif kind == "discover":
            out.append(["found", sorted(self._matches(event))])
        elif kind == "request":
            t = event["task"]
            k = t["id"]
            if k not in self.seen:
                self.seen.add(k)
                if t["deadline"] <= now:
                    out.append(["expire", k])
                elif not self._matches(t):
                    out.append(["reject", k])
                else:
                    if t.get("deps"):
                        self.has_dependencies = True
                    self.live[k] = t
                    self.waiting[k] = None
                    heapq.heappush(self.deadlines, (t["deadline"], len(self.seen), k))
        elif kind == "done":
            node = event["agent"]
            # 同名节点恢复后，旧执行的预计时刻可能早于新执行的回执。
            stale = (key, node, now) in self.invalid and self.finish.get(key) != now
            if self.active.get(key) == node and not stale:
                self._end(key, "result", out)
        elif kind == "cancel" and key in self.live:
            self._end(key, "cancelled", out)

        if self.waiting:
            self._dispatch(now, event.get("mode", "static"), out)
        return out
