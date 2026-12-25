"""AgentSwitch：任务交换与五种选路策略。"""

import heapq
import random
from collections import Counter

from baselines import choose


class Switch:
    def __init__(self):
        self.agents = {}
        self.tasks = {}
        self.waiting = {}
        self.active = {}
        self.completed = set()
        self.deadlines = []
        self.cursor = 0
        self.rng = random.Random(42)

    def _match(self, skill, target):
        # 服务发现也要返回满载节点
        matches = []
        for aid, agent in self.agents.items():
            if target is not None and aid != target:
                continue
            if skill is not None and skill not in agent["skills"]:
                continue
            matches.append(aid)
        return sorted(matches)

    def _remove(self, tid):
        if tid in self.active:
            del self.active[tid]
        elif tid in self.waiting:
            del self.waiting[tid]
        else:
            return False
        return True

    def _expire(self, now):
        actions = []
        while self.deadlines and self.deadlines[0][0] <= now:
            _, _, tid = heapq.heappop(self.deadlines)
            if self._remove(tid):
                actions.append(["expire", tid])
        return actions

    def _custom(self, candidates, task, now):
        remaining = task["deadline"] - now

        def rank(a):
            delay = a["delay"]
            cost = a["cost"]
            load = a["busy"] / a["capacity"]

            # 能严格按时完成的节点优先。都来不及时，优先选最快的
            if delay >= remaining:
                return (1, delay, cost, a["id"])

            score = (0.50 * delay / remaining
                     + 0.30 * cost / (cost + 4)
                     + 0.20 * load)
            return (0, score, cost, a["id"])

        return min(candidates, key=rank)

    def _dispatch(self, mode, now):
        if not self.waiting:
            return []

        used = Counter(self.active.values())
        actions = []

        for tid in list(self.waiting):
            task = self.waiting[tid]
            if not self.completed.issuperset(task.get("deps", [])):
                continue

            candidates = []
            for aid in self._match(task["skill"], task.get("target")):
                agent = self.agents[aid]
                if used[aid] < agent["capacity"]:
                    candidates.append({**agent, "busy": used[aid]})

            if not candidates:
                continue

            if mode == "custom":
                node = self._custom(candidates, task, now)
            else:
                node = choose(candidates, mode, self.cursor, self.rng)

            aid = node["id"]
            del self.waiting[tid]
            self.active[tid] = aid
            used[aid] += 1
            actions.append(["start", tid, aid])

            if mode == "round_robin":
                self.cursor += 1

        return actions

    def step(self, event):
        kind = event["type"]
        now = event["time"]
        mode = event.get("mode", "static")
        actions = self._expire(now)

        if kind == "register":
            agent = event["agent"]
            self.agents[agent["id"]] = agent.copy()

        elif kind == "discover":
            matches = self._match(event.get("skill"), event.get("target"))
            actions.append(["found", matches])

        elif kind == "request":
            task = event["task"]
            tid = task["id"]
            if tid not in self.tasks:
                self.tasks[tid] = task.copy()
                deadline = task["deadline"]

                if deadline <= now:
                    actions.append(["expire", tid])
                elif not self._match(task["skill"], task.get("target")):
                    actions.append(["reject", tid])
                else:
                    self.waiting[tid] = self.tasks[tid]
                    order = len(self.tasks)
                    heapq.heappush(self.deadlines, (deadline, order, tid))

        elif kind == "done":
            tid = event["id"]
            if tid in self.active and self.active[tid] == event["agent"]:
                del self.active[tid]
                self.completed.add(tid)
                actions.append(["result", tid])

        elif kind == "cancel":
            tid = event["id"]
            if self._remove(tid):
                actions.append(["cancelled", tid])

        elif kind == "offline":
            aid = event["id"]
            self.agents.pop(aid, None)
            for tid, node in list(self.active.items()):
                if node == aid:
                    del self.active[tid]
                    self.waiting[tid] = self.tasks[tid]

        # 先返回终态动作，再派发就绪任务
        actions.extend(self._dispatch(mode, now))
        return actions

    def snapshot(self):
        return {
            "online": sorted(self.agents),
            "waiting": list(self.waiting),
            "active": self.active.copy()
        }
