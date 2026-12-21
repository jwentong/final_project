"""Trace and verify protocol outcomes using a second observer and course simulator."""
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simulator import simulate, scenario
from public_cases import agent, task, request, register, event
from student import Switch


def scenarios():
    n = [register(agent("A", delay=4, cost=2)), register(agent("B", delay=4, cost=5))]
    start = [event("discover", 0, skill="math", target=None)]
    first = [request(task("T1", deadline=10, target="A"), 1)]
    auto = [request(task("T1", deadline=10), 1)]
    old = event("done", 5, id="T1", agent="A")
    return {
        "direct": n + start + first + [old, dict(old)],
        "normal": n + start + auto + [old],
        "reroute": n + start + auto + [event("offline", 3, id="A"), old,
                                      event("done", 7, id="T1", agent="B")],
    }


def trace():
    traces = {}
    for label, events in scenarios().items():
        switch = Switch()
        steps = []
        for e in events:
            actions = switch.step(dict(e, mode="static"))
            steps.append(dict(event=e, actions=actions, snapshot=switch.snapshot()))
        assert steps[2]["actions"] == [["found", ["A", "B"]]]
        assert steps[2]["snapshot"] == dict(online=["A", "B"], waiting=[], active={})
        assert steps[3]["snapshot"]["active"] == {"T1": "A"}
        assert sum(a[0]=="result" for s in steps for a in s["actions"]) == 1
        assert not switch.snapshot()["active"] and not switch.snapshot()["waiting"]
        if label == "reroute":
            assert steps[4]["actions"] == [["start", "T1", "B"]]
            assert not steps[5]["actions"] and steps[5]["snapshot"]["active"] == {"T1": "B"}
        traces[label] = steps
    return traces


class Observer:
    def __init__(self):
        self.switch = Switch()
        self.actions = []
        self.finished = set()
        self.live = {}
        self.max_bytes = 0

    def __call__(self, e):
        if e["type"] == "reset":
            return []
        if e["type"] == "request":
            t = e["task"]
            self.live[t["id"]] = t
        actions = self.switch.step(e)
        self.max_bytes = max(self.max_bytes, len(json.dumps(actions).encode()) + 1)
        assert self.max_bytes <= 65536
        for op, key, *args in actions:
            t = self.live[key]
            if op == "start":
                assert self.finished.issuperset(t["deps"])
            else:
                del self.live[key]
                if op == "result":
                    assert e["type"] == "done" and e["id"] == key
                    assert e["time"] < t["deadline"] and key not in self.finished
                    self.finished.add(key)
                if op == "expire":
                    assert e["time"] == t["deadline"]
            self.actions.append([e["time"],op,key,*args])
        return actions

    def check(self):
        snapshot = self.switch.snapshot()
        assert not self.live and not snapshot["waiting"] and not snapshot["active"]


def counterexample():
    events = [register(agent("A", delay=2, cost=9)), register(agent("B", delay=8, cost=1)),
              request(task("P", deadline=20), 0),
              request(task("Q", deadline=10, target="B"), 1)]
    records = {}
    for mode in ("static", "custom"):
        observer = Observer()
        metrics = simulate(observer, events, mode)
        observer.check()
        records[mode] = dict(actions=observer.actions, metrics=metrics)
        assert metrics["rate"] == (1.0 if mode == "static" else 0.5)
    return records


def sweep():
    for group in range(1, 9):
        for seed in range(42, 52):
            observer = Observer()
            events = scenario(group, seed)
            n = sum(e["type"]=="request" for e in events)
            metrics = simulate(observer, events, "custom")
            observer.check()
            assert len(observer.finished) == round(n*metrics["rate"]) > 0
            yield dict(group=group, seed=seed, requests=n, success=len(observer.finished),
                       max_bytes=observer.max_bytes, **metrics)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    evidence = ROOT / "student_tests" / "evidence"
    for name, report in [("trace", trace()), ("counterexample", counterexample())]:
        print(name, list(report))
        (evidence / (name+".json")).write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    rows = list(sweep())
    with (evidence/"sweep.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for group in range(1,9):
        pool = [r for r in rows if r["group"] == group]
        print(group, pool[0]["requests"], sum(r["success"] for r in pool),
              *(round(statistics.mean(r[k] for r in pool), 5)
                for k in ("rate", "latency", "cost", "fairness")))
    print("PASS", len(rows), "max bytes", max(r["max_bytes"] for r in rows))
