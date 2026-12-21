"""Online task switch. Only incoming protocol events are visible here."""
from collections import Counter, defaultdict
import heapq
import math
import random

from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.skills = defaultdict(set)
        self.live = {}             # unfinished task descriptions
        self.waiting = {}          # insertion order, including re-enqueues
        self.active = {}           # task -> agent, in dispatch order
        self.due = {}              # expected finish of current attempt
        self.interrupted = defaultdict(set)
        self.seen = set()
        self.success = set()
        self.timers = []           # deadline, arrival serial, task
        self.cursor = 0
        self.rng = random.Random(42)
        self.recent = {}           # node -> (time, decayed service per slot)

    def snapshot(self):
        return {"online": sorted(self.nodes), "waiting": list(self.waiting),
                "active": self.active.copy()}

    def _matches(self, item):
        group = self.skills.get(item["skill"], ())
        target = item.get("target")
        if target is None:
            return group
        return (target,) if target in group else ()

    def _remove(self, name):
        old = self.nodes.pop(name, None)
        if old is not None:
            for skill in old["skills"]:
                self.skills[skill].discard(name)
        return old

    def _finish(self, key, action, out):
        node = self.active.pop(key, None)
        if node is not None:
            self.nodes[node]["busy"] -= 1
            del self.due[key]
        self.waiting.pop(key, None)
        self.interrupted.pop(key, None)
        del self.live[key]
        if action == "result":
            self.success.add(key)
        out.append([action, key])

    def _work(self, name, now):
        last, amount = self.recent.get(name, (now, 0))
        return amount * math.exp(-(now - last) / 30)

    def _custom(self, free, budget, pressure, now):
        # Equality is too late. Keep waiting if a future release could help.
        feasible = (a for a in free if a["delay"] < budget)

        def rank(a):
            name = a["id"]
            delay = a["delay"]
            score = (0.25 * delay / budget + 0.18 * a["cost"] / 4
                     + 0.10 * a["busy"] / a["capacity"]
                     + 0.12 * self._work(name, now) / 30
                     + 0.50 * pressure * delay / 12)
            return score, name

        return min(feasible, key=rank, default=None)

    def _schedule(self, now, mode, out):
        if not self.waiting:
            return
        ready = [self.live[k] for k in self.waiting
                 if self.success.issuperset(self.live[k].get("deps", ()))]
        # Same skill pressure for the whole pass. A dispatch trades one
        # waiting request for one occupied slot, leaving their sum unchanged.
        pressure = {}
        if mode == "custom":
            for skill, count in Counter(t["skill"] for t in ready).items():
                pool = self.skills.get(skill, ())
                slots = sum(self.nodes[i]["capacity"] for i in pool)
                busy = sum(self.nodes[i]["busy"] for i in pool)
                pressure[skill] = min(1, (busy + count) / max(slots, 1))

        for task in ready:
            free = [self.nodes[i] for i in self._matches(task)
                    if self.nodes[i]["busy"] < self.nodes[i]["capacity"]]
            if not free:
                continue
            if mode == "custom":
                node = self._custom(free, task["deadline"] - now,
                                    pressure[task["skill"]], now)
            else:
                node = choose(free, mode, self.cursor, self.rng)
            if node is None:
                continue
            key, name = task["id"], node["id"]
            del self.waiting[key]
            self.active[key] = name
            self.due[key] = now + node["delay"]
            node["busy"] += 1
            self.cursor += 1
            amount = self._work(name, now) + node["delay"] / node["capacity"]
            self.recent[name] = now, amount
            out.append(["start", key, name])

    def step(self, event):
        kind, now = event["type"], event["time"]
        key = event.get("id")
        out = []
        while self.timers and self.timers[0][0] <= now:
            _, _, expired = heapq.heappop(self.timers)
            if expired in self.live:
                self._finish(expired, "expire", out)

        changed = bool(out)
        if kind == "register":
            node = event["agent"]
            name = node["id"]
            old = self._remove(name)
            self.nodes[name] = dict(node, busy=old["busy"] if old else 0)
            for skill in node["skills"]:
                self.skills[skill].add(name)
            changed = True
        elif kind == "offline":
            self._remove(key)
            lost = [k for k, name in self.active.items() if name == key]
            for k in lost:
                self.interrupted[k].add(key)
                del self.active[k], self.due[k]
                self.waiting[k] = None
            changed = True
        elif kind == "discover":
            out.append(["found", sorted(self._matches(event))])
        elif kind == "request":
            task = event["task"]
            key = task["id"]
            if key not in self.seen:
                self.seen.add(key)
                if task["deadline"] <= now:
                    out.append(["expire", key])
                elif not self._matches(task):
                    out.append(["reject", key])
                else:
                    self.live[key] = task
                    self.waiting[key] = None
                    heapq.heappush(self.timers, (task["deadline"], len(self.seen), key))
                    changed = True
        elif kind == "done":
            # A reconnected agent may reuse its ID. Its old receipt must
            # not complete a new attempt before that attempt can finish.
            name = event["agent"]
            if (key in self.active and self.active[key] == name and
                    (name not in self.interrupted.get(key, ()) or now >= self.due[key])):
                self._finish(key, "result", out)
                changed = True
        elif kind == "cancel" and key in self.live:
            self._finish(key, "cancelled", out)
            changed = True

        if changed:
            self._schedule(now, event.get("mode", "static"), out)
        return out
