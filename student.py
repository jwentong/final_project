"""Online event-driven switch. Only the driver advances simulated time."""
import random
from baselines import choose


class Switch:
    def __init__(self):
        self.nodes = {}
        self.live = {}
        self.waiting = {}  # insertion order, including retries
        self.active = {}
        self.seen = set()
        self.success = set()
        self.cursor = 0
        self.rng = random.Random(42)

    def snapshot(self):
        return dict(online=sorted(self.nodes), waiting=list(self.waiting),
                    active=self.active.copy())

    def matches(self, spec):
        target = spec.get("target")
        return [a for i, a in self.nodes.items()
                if target in (None, i) and spec["skill"] in a["skills"]]

    def release(self, key):
        node = self.active.pop(key, None)
        if node in self.nodes:
            self.nodes[node]["busy"] -= 1

    def finish(self, key, op, out):
        self.release(key)
        self.waiting.pop(key, None)
        del self.live[key]
        if op == "result":
            self.success.add(key)
        out.append([op, key])

    @staticmethod
    def custom(pool, remaining):
        # A late assignment would incur cost and occupy capacity for no gain.
        def rank(a):
            delay = a["delay"]
            load = a["busy"] / a["capacity"]
            score = delay / remaining + .045 * a["cost"] + .24 * load
            return score, delay, a["id"]
        return min((a for a in pool if a["delay"] < remaining),
                   key=rank, default=None)

    def schedule(self, now, mode, out):
        starts = []
        # Cache matching nodes per event. Busy counts are live references.
        pools = {}
        for key in list(self.waiting):
            t = self.live[key]
            group = t["skill"], t.get("target")
            if group not in pools:
                pools[group] = self.matches(t)
            pool = pools[group]
            if not pool:
                self.finish(key, "reject", out)
                continue
            if not self.success.issuperset(t.get("deps", ())):
                continue
            free = [a for a in pool if a["busy"] < a["capacity"]]
            if mode == "custom":
                node = self.custom(free, t["deadline"] - now)
            else:
                node = choose(free, mode, self.cursor, self.rng)
            if node is not None:
                node["busy"] += 1
                self.cursor += 1
                del self.waiting[key]
                self.active[key] = node["id"]
                starts.append(["start", key, node["id"]])
        out.extend(starts)

    def step(self, event):
        now, kind = event["time"], event["type"]
        key = event.get("id")
        out = []
        for k, task in list(self.live.items()):
            if task["deadline"] <= now:
                self.finish(k, "expire", out)
        if kind == "register":
            a = event["agent"]
            old = self.nodes.get(a["id"], {})
            self.nodes[a["id"]] = dict(a, busy=old.get("busy", 0))
        elif kind == "offline":
            self.nodes.pop(key, None)
            for k, owner in list(self.active.items()):
                if owner == key:
                    del self.active[k]
                    self.waiting[k] = None
        elif kind == "discover":
            out.append(["found", sorted(a["id"] for a in self.matches(event))])
        elif kind == "request":
            t = event["task"]
            k = t["id"]
            if k not in self.seen:
                self.seen.add(k)
                self.live[k] = t
                self.waiting[k] = None
                if t["deadline"] <= now:
                    self.finish(k, "expire", out)
        elif kind == "cancel" and key in self.live:
            self.finish(key, "cancelled", out)
        elif kind == "done" and key in self.active and self.active[key] == event["agent"]:
            self.finish(key, "result", out)
        self.schedule(now, event.get("mode", "static"), out)
        return out
