"""AgentSwitch: an application-layer task switch for AI agents.

The module only uses the Python standard library and the course-provided
``baselines`` module.  Every scenario creates a fresh :class:`Switch`.

State kept by the switch
------------------------
nodes      online agents: id -> {skills, capacity, delay, cost, active}
tasks      every task ever seen: id -> task record
waiting    waiting task ids ordered by arrival sequence
completed  ids of tasks whose result has been delivered
stats      per-agent cumulative [busy slot-time, capacity-time] for custom
           utilisation balancing; it survives an offline/re-register cycle.

Custom routing strategy ("balanced earliest-deadline"):
  1. Only dispatch a task to a node that can finish before its deadline.
  2. Among ready tasks, pick the smallest ``deadline + 3 * arrival`` (this is
     EDF for tasks arriving together and drifts towards FIFO for widely
     separated arrivals).
  3. For that task, pick the feasible node with the smallest predicted
     utilisation ``(committed busy time + delay) / (capacity time + 0.1*capacity)``,
     with small tie-break terms for delay (normalised by remaining/allowed
     time) and cost.
"""
import random

from baselines import choose


EPS_CAPACITY = 0.1       # smoothing seconds for capacity-time
WEIGHT_COST = 0.05       # tie-break weight on cost / 10
WEIGHT_REMAIN = 0.02     # tie-break weight on delay / remaining time
WEIGHT_ALLOWED = 0.02    # tie-break weight on delay / allowed duration
ARRIVAL_WEIGHT = 3.0     # lambda in deadline + lambda * arrival


class Switch:
    def __init__(self):
        self.nodes = {}
        self.tasks = {}
        self.waiting = []
        self.completed = set()
        self.stats = {}          # agent id -> [busy_time, capacity_time]
        self.rng = random.Random(42)
        self.cursor = 0
        self.seq = 0
        self.now = 0
        self.last_time = 0

    # ------------------------------------------------------------------ API
    def snapshot(self):
        active = {
            task_id: task["node"]
            for task_id, task in sorted(self.tasks.items())
            if task["state"] == "running"
        }
        return {
            "online": sorted(self.nodes),
            "waiting": list(self.waiting),
            "active": active,
        }

    def step(self, event):
        kind = event.get("type")
        now = event.get("time", self.now)
        self._advance(now)
        self.now = now
        mode = event.get("mode", "static")
        if kind == "register":
            return self._register(event, mode)
        if kind == "offline":
            return self._offline(event, mode)
        if kind == "discover":
            return self._discover(event)
        if kind == "request":
            return self._request(event, mode)
        if kind == "done":
            return self._done(event, mode)
        if kind == "cancel":
            return self._cancel(event, mode)
        if kind == "tick":
            return self._tick(event, mode)
        return []

    # ------------------------------------------------------- time accounting
    def _advance(self, now):
        delta = now - self.last_time
        if delta > 0:
            for agent_id, node in self.nodes.items():
                stat = self.stats.setdefault(agent_id, [0.0, 0.0])
                stat[0] += delta * len(node["active"])
                stat[1] += delta * node["capacity"]
            self.last_time = now

    # ------------------------------------------------------------- handlers
    def _register(self, event, mode):
        info = event["agent"]
        agent_id = info["id"]
        self.stats.setdefault(agent_id, [0.0, 0.0])
        node = self.nodes.get(agent_id)
        if node is None:
            node = {"id": agent_id, "active": set()}
            self.nodes[agent_id] = node
        node["skills"] = set(info["skills"])
        node["capacity"] = info["capacity"]
        node["delay"] = info["delay"]
        node["cost"] = info["cost"]
        actions = []
        self._dispatch(mode, actions)
        return actions

    def _offline(self, event, mode):
        agent_id = event["id"]
        node = self.nodes.pop(agent_id, None)
        if node is None:
            return []
        actions = []
        if node["active"]:
            requeued = sorted(node["active"], key=lambda tid: self.tasks[tid]["seq"])
            for task_id in requeued:
                task = self.tasks[task_id]
                task["state"] = "waiting"
                task["node"] = None
            node["active"].clear()
            self.waiting.extend(requeued)
            self.waiting.sort(key=lambda tid: self.tasks[tid]["seq"])
        self._dispatch(mode, actions)
        return actions

    def _discover(self, event):
        skill = event.get("skill")
        target = event.get("target")
        if target is not None:
            node = self.nodes.get(target)
            ids = [target] if node is not None and skill in node["skills"] else []
        else:
            ids = sorted(
                agent_id
                for agent_id, node in self.nodes.items()
                if skill in node["skills"]
            )
        return [["found", ids]]

    def _request(self, event, mode):
        info = event["task"]
        task_id = info["id"]
        if task_id in self.tasks:
            return []
        self.seq += 1
        task = {
            "id": task_id,
            "skill": info["skill"],
            "deadline": info["deadline"],
            "deps": list(info.get("deps") or []),
            "target": info.get("target"),
            "arrival": self.now,
            "seq": self.seq,
            "state": "waiting",
            "node": None,
            "start": None,
            "delay_at_start": None,
        }
        self.tasks[task_id] = task
        if self.now >= task["deadline"]:
            task["state"] = "expired"
            return [["expire", task_id]]
        if not self._has_match(task):
            task["state"] = "rejected"
            return [["reject", task_id]]
        self.waiting.append(task_id)
        actions = []
        self._dispatch(mode, actions)
        return actions

    def _done(self, event, mode):
        task_id = event["id"]
        agent_id = event.get("agent")
        task = self.tasks.get(task_id)
        if task is None or task["state"] != "running" or task["node"] != agent_id:
            return []
        node = self.nodes.get(agent_id)
        if node is None:
            return []
        node["active"].discard(task_id)
        task["node"] = None
        if self.now >= task["deadline"]:
            task["state"] = "expired"
            actions = [["expire", task_id]]
        else:
            task["state"] = "done"
            self.completed.add(task_id)
            actions = [["result", task_id]]
        self._dispatch(mode, actions)
        return actions

    def _tick(self, event, mode):
        # A tick may carry one task id, but the contract is to check every due task.
        due = [
            task
            for task in self.tasks.values()
            if task["state"] in ("waiting", "running") and task["deadline"] <= self.now
        ]
        if not due:
            return []
        due.sort(key=lambda task: task["seq"])
        actions = []
        for task in due:
            task_id = task["id"]
            if task["state"] == "running":
                node = self.nodes.get(task["node"])
                if node is not None:
                    node["active"].discard(task_id)
            else:
                self.waiting.remove(task_id)
            task["state"] = "expired"
            task["node"] = None
            actions.append(["expire", task_id])
        self._dispatch(mode, actions)
        return actions

    def _cancel(self, event, mode):
        task_id = event["id"]
        task = self.tasks.get(task_id)
        if task is None or task["state"] not in ("waiting", "running"):
            return []
        if task["state"] == "running":
            node = self.nodes.get(task["node"])
            if node is not None:
                node["active"].discard(task_id)
        else:
            self.waiting.remove(task_id)
        task["state"] = "cancelled"
        task["node"] = None
        actions = [["cancelled", task_id]]
        self._dispatch(mode, actions)
        return actions

    # ------------------------------------------------------------- dispatch
    def _has_match(self, task):
        target = task["target"]
        if target is not None:
            node = self.nodes.get(target)
            return node is not None and task["skill"] in node["skills"]
        return any(task["skill"] in node["skills"] for node in self.nodes.values())

    def _pool(self, task):
        target = task["target"]
        if target is not None:
            node = self.nodes.get(target)
            if node is None or task["skill"] not in node["skills"]:
                return []
            candidates = [node]
        else:
            candidates = [
                node for node in self.nodes.values() if task["skill"] in node["skills"]
            ]
        return [node for node in candidates if len(node["active"]) < node["capacity"]]

    def _dispatch(self, mode, actions):
        if mode == "custom":
            self._dispatch_custom(actions)
            return
        # Baseline strategies keep the public FIFO queue discipline.
        while True:
            picked = None
            for task_id in self.waiting:
                task = self.tasks[task_id]
                if not all(dep in self.completed for dep in task["deps"]):
                    continue
                if self.now >= task["deadline"]:
                    continue
                pool = self._pool(task)
                if not pool:
                    continue
                view = [
                    {"id": node["id"], "busy": len(node["active"]), "capacity": node["capacity"]}
                    for node in pool
                ]
                picked_view = choose(view, mode, self.cursor, self.rng)
                if picked_view is None:
                    continue
                picked = (task, self.nodes[picked_view["id"]])
                break
            if picked is None:
                return
            task, node = picked
            self.waiting.remove(task["id"])
            self._start(task, node)
            if mode == "round_robin":
                self.cursor += 1
            actions.append(["start", task["id"], node["id"]])

    def _dispatch_custom(self, actions):
        while True:
            best = None
            for task_id in self.waiting:
                task = self.tasks[task_id]
                if not all(dep in self.completed for dep in task["deps"]):
                    continue
                if self.now >= task["deadline"]:
                    continue
                pool = self._pool(task)
                if not pool:
                    continue
                feasible = [
                    node for node in pool if self.now + node["delay"] < task["deadline"]
                ]
                if not feasible:
                    continue
                node = min(feasible, key=lambda n: (self._node_score(task, n), n["id"]))
                key = (task["deadline"] + ARRIVAL_WEIGHT * task["arrival"], task["seq"])
                if best is None or key < best[0]:
                    best = (key, task, node)
            if best is None:
                return
            _, task, node = best
            self.waiting.remove(task["id"])
            self._start(task, node)
            actions.append(["start", task["id"], node["id"]])

    def _start(self, task, node):
        task["state"] = "running"
        task["node"] = node["id"]
        task["start"] = self.now
        task["delay_at_start"] = node["delay"]
        node["active"].add(task["id"])

    def _node_score(self, task, node):
        stat = self.stats.get(node["id"], [0.0, 0.0])
        delay = node["delay"]
        remaining_active = 0.0
        for task_id in node["active"]:
            other = self.tasks[task_id]
            elapsed = self.now - (other["start"] if other["start"] is not None else self.now)
            remaining_active += max(0.0, other["delay_at_start"] - elapsed)
        committed = stat[0] + remaining_active + delay
        capacity_time = stat[1] + node["capacity"] * EPS_CAPACITY
        utilisation = committed / capacity_time
        remaining = max(1, task["deadline"] - self.now)
        allowed = max(1, task["deadline"] - task["arrival"])
        return (
            utilisation
            + WEIGHT_COST * node["cost"] / 10.0
            + WEIGHT_REMAIN * delay / remaining
            + WEIGHT_ALLOWED * delay / allowed
        )
