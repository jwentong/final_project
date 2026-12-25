"""Online AgentSwitch. Python 3.12 standard library; no external state or I/O.

Baselines retain FCFS and the teacher's tie-breaking. Custom uses EDF,
strict deadline feasibility and a congestion-aware delay/cost/load score.
"""
from collections import OrderedDict, defaultdict
import heapq
import random
from baselines import choose


class Switch:
    # Dimensionless online trade-offs; no scenario/seed/task-name special cases.
    COST_WEIGHT = 0.20
    FAIR_WEIGHT = 6.4
    PRESSURE_WEIGHT = 0.08

    def __init__(self):
        self.nodes = {}
        self.tasks = {}
        self.waiting = OrderedDict()
        self.active = {}
        self.completed = set()
        self.by_skill = defaultdict(set)
        self.children = defaultdict(set)
        self.stats = {}
        self.deadlines = []
        self.now = 0
        self.serial = 0
        self.cursor = 0
        self.rng = random.Random(42)

    def snapshot(self):
        """Return detached protocol data, in stable observable order."""
        return {"online": sorted(self.nodes), "waiting": list(self.waiting),
                "active": {key: value["agent"] for key, value in self.active.items()}}

    def _advance(self, now):
        elapsed = now - self.now
        if elapsed > 0:
            for key, node in self.nodes.items():
                stat = self.stats[key]
                stat["used"] += elapsed * node["busy"]
                stat["capacity_time"] += elapsed * node["capacity"]
                stat["reserved"] = max(0, stat["reserved"] - elapsed * node["busy"])
        self.now = now

    def _release(self, key):
        running = self.active.pop(key, None)
        if running is not None:
            owner = running["agent"]
            if owner in self.nodes:
                self.nodes[owner]["busy"] -= 1
            self.stats[owner]["reserved"] = max(
                0, self.stats[owner]["reserved"] - max(0, running["finish"] - self.now))
        self.waiting.pop(key, None)

    def _finish(self, key, status, actions):
        self._release(key)
        self.tasks[key]["status"] = status
        if status == "result":
            self.completed.add(key)
        actions.append([status, key])

    def _expire(self, actions):
        while self.deadlines and self.deadlines[0][0] <= self.now:
            _, _, key = heapq.heappop(self.deadlines)
            if self.tasks[key]["status"] in ("waiting", "active"):
                self._finish(key, "expire", actions)

    def _matching(self, task):
        target = task["target"]
        if target is not None:
            return [target] if target in self.by_skill.get(task["skill"], ()) else []
        return self.by_skill.get(task["skill"], ())

    def _custom_choose(self, task, pool, demand):
        feasible = [node for node in pool if self.now + node["delay"] < task["deadline"]]
        if not feasible:
            # A busy fast node or a later registration can still make it possible.
            return None
        minimum_delay = max(0.000001, min(node["delay"] for node in feasible))
        window = max(0.000001, task["deadline"] - task["arrival"])
        total_capacity = sum(self.nodes[key]["capacity"] for key in self._matching(task))
        pressure = min(4, demand / max(1, total_capacity))

        def score(node):
            stat = self.stats[node["id"]]
            utilization = (stat["used"] + stat["reserved"]) / max(
                1, stat["capacity_time"] + node["capacity"] * minimum_delay)
            return (0.25 * node["delay"] / window
                    + self.COST_WEIGHT * max(0, 1 - 4 / max(4, node["cost"]))
                    + self.FAIR_WEIGHT * utilization
                    + self.PRESSURE_WEIGHT * pressure * node["delay"] / minimum_delay,
                    node["delay"], node["cost"], node["id"])
        return min(feasible, key=score)

    def _schedule(self, mode, actions):
        if not self.waiting or not self.nodes:
            return
        ready = [key for key in self.waiting
                 if self.completed.issuperset(self.tasks[key]["deps"])]
        if not ready:
            return
        demand = defaultdict(int)
        if mode == "custom":
            for key in ready:
                demand[self.tasks[key]["skill"]] += 1
            # EDF; known downstream work breaks equal-deadline ties only.
            ready.sort(key=lambda key: (self.tasks[key]["deadline"],
                                       -len(self.children.get(key, ())),
                                       self.tasks[key]["order"]))
        for key in ready:
            task = self.tasks[key]
            pool = [self.nodes[name] for name in self._matching(task)
                    if self.nodes[name]["busy"] < self.nodes[name]["capacity"]]
            if not pool:
                continue
            if mode == "custom":
                node = self._custom_choose(task, pool, demand[task["skill"]])
            else:
                node = choose(pool, mode, self.cursor, self.rng)
            if node is None:
                continue
            self.waiting.pop(key)
            task["status"] = "active"
            self.active[key] = {"agent": node["id"], "finish": self.now + node["delay"]}
            node["busy"] += 1
            self.stats[node["id"]]["reserved"] += node["delay"]
            self.cursor += 1
            demand[task["skill"]] -= 1
            actions.append(["start", key, node["id"]])

    def step(self, event):
        """Consume the current event and return terminal actions before starts."""
        self._advance(event["time"])
        actions = []
        self._expire(actions)
        kind = event["type"]
        mode = event.get("mode", "static")
        if kind == "register":
            incoming = event["agent"]
            key = incoming["id"]
            previous = self.nodes.get(key)
            busy = previous["busy"] if previous else 0
            if previous:
                for skill in previous["skills"]:
                    self.by_skill[skill].discard(key)
            self.nodes[key] = dict(incoming, skills=tuple(incoming["skills"]), busy=busy)
            self.stats.setdefault(key, dict(used=0, capacity_time=0, reserved=0))
            for skill in incoming["skills"]:
                self.by_skill[skill].add(key)
        elif kind == "offline":
            key = event["id"]
            previous = self.nodes.get(key)
            if previous:
                # Release before removing the node to keep counts nonnegative.
                for task_id, running in list(self.active.items()):
                    if running["agent"] == key:
                        self._release(task_id)
                        self.tasks[task_id]["status"] = "waiting"
                        self.waiting[task_id] = None
                for skill in previous["skills"]:
                    self.by_skill[skill].discard(key)
                del self.nodes[key]
        elif kind == "request":
            incoming = event["task"]
            key = incoming["id"]
            if key not in self.tasks:
                self.serial += 1
                task = dict(incoming, deps=tuple(incoming.get("deps", ())),
                            target=incoming.get("target"), arrival=self.now,
                            order=self.serial, status="waiting")
                self.tasks[key] = task
                for parent in task["deps"]:
                    self.children[parent].add(key)
                if task["deadline"] <= self.now:
                    self._finish(key, "expire", actions)
                elif not self._matching(task):
                    self._finish(key, "reject", actions)
                else:
                    self.waiting[key] = None
                    heapq.heappush(self.deadlines, (task["deadline"], self.serial, key))
        elif kind == "done":
            key = event["id"]
            running = self.active.get(key)
            if (running and running["agent"] == event["agent"]
                    and self.now >= running["finish"]):
                self._finish(key, "result", actions)
        elif kind == "cancel":
            key = event["id"]
            if key in self.tasks and self.tasks[key]["status"] in ("waiting", "active"):
                self._finish(key, "cancelled", actions)
        elif kind == "discover":
            query = dict(skill=event["skill"], target=event.get("target"))
            actions.append(["found", sorted(self._matching(query))])
        self._schedule(mode, actions)
        return actions
