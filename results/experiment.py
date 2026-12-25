"""四策略对照。只通过当前事件调用 Switch，保留每步输入与实际动作。"""
import csv
import gzip
import json
from math import isclose
from pathlib import Path
import random
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from simulator import scenario, simulate
from student import Switch

MODES = ("random", "round_robin", "least_load", "custom")
SEEDS = (42, 73, 101)
RATES = (3, 4, 6, 8, 12, 16, 24)
COUNTS = (12, 24, 36, 48, 60)
FAILURES = (0, 3, 6, 9, 12, 15, 18)
SIZE = 480


def workload(seed, rate=12, count=24, failures=0):
    rng = random.Random(seed)
    events = []
    # 每 12 台包含 4 个能力组，每组各有 3 档节点。
    for i in range(count):
        delay, cost = ((2, 8), (5, 4), (8, 2))[i // 4 % 3]
        a = dict(id=f"N{i:02}", skills=[f"s{i % 4}"], capacity=2, delay=delay, cost=cost)
        events.append(dict(type="register", time=0, agent=a))
    for i in range(SIZE):
        base = i // 12
        time = base * 12 / rate
        ttl = rng.randint(10, 26)
        t = dict(id=f"T{i}", skill=f"s{rng.randrange(4)}", target=None,
                 deps=[], deadline=time + ttl)
        events.append(dict(type="request", time=time, task=t))
    order = list(range(count))
    rng.shuffle(order)
    for i in order[:failures]:
        events.append(dict(type="offline", time=13, id=f"N{i:02}"))
    return events


def run(events, mode, trace=None):
    switch = Switch()
    arrivals, prices, durations = {}, {}, []
    starts = bill = 0
    started = set()

    def send(e):
        nonlocal bill, starts
        if e["type"] == "reset":
            return []
        if e["type"] == "register":
            a = e["agent"]
            prices[a["id"]] = a["cost"]
        if e["type"] == "request":
            arrivals.setdefault(e["task"]["id"], e["time"])
        actions = switch.step(e)
        if trace is not None:
            trace.append([e, actions])
        for op, key, *args in actions:
            if op == "result":
                durations.append(e["time"] - arrivals[key])
            elif op == "start":
                starts += 1
                started.add(key)
                bill += prices[args[0]]
        return actions

    metrics = simulate(send, events, mode)
    success = len(durations)
    assert isclose(metrics["rate"], success / len(arrivals))
    if success:
        assert isclose(metrics["cost"], bill / success)
    else:
        assert metrics["cost"] is None
    assert not switch.snapshot()["active"] and not switch.snapshot()["waiting"]
    return dict(requests=len(arrivals), success=success, starts=starts, retries=starts-len(started),
                bill=bill, seconds=sum(durations), mean_s=fmean(durations) if success else None,
                **metrics)


def write(name, rows):
    with (ROOT / name).open("w", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def points():
    for rate in RATES:
        yield "arrival", rate, rate, 24, 0
    for n in COUNTS:
        yield "nodes", n, 12, n, 0
    for k in FAILURES:
        yield "failure", 100*k/24, 12, 24, k


def experiment():
    runs, summary = [], []
    with gzip.GzipFile(ROOT / "events.jsonl.gz", "wb", mtime=0) as out:
        for axis, x, rate, n, k in points():
            for seed in SEEDS:
                events = workload(seed, rate, n, k)
                for mode in MODES:
                    trace = []
                    key = dict(axis=axis, x=x, seed=seed, mode=mode)
                    values = run(events, mode, trace)
                    runs.append(dict(**key, arrival_rps=rate, nodes=n, offline=k,
                                     offline_s=13 if k else None, **values))
                    out.write((json.dumps(dict(**key, trace=trace), separators=(",", ":"))+"\n").encode())
            for mode in MODES:
                group = [r for r in runs if r["axis"] == axis and r["x"] == x and r["mode"] == mode]
                assert len(group) == len(SEEDS)
                totals = {f: sum(r[f] for r in group) for f in
                          ("requests", "success", "starts", "retries", "bill", "seconds")}
                s = totals["success"]
                summary.append(dict(axis=axis, x=x, mode=mode, **totals,
                                    rate_pct=100*s/totals["requests"],
                                    mean_s=totals["seconds"]/s if s else None,
                                    unit_cost=totals["bill"]/s if s else None))
    write("runs.csv", runs)
    write("summary.csv", summary)
    print(len(runs), "runs,", len(summary), "aggregates")


def benchmark():
    rows = []
    for group in range(1, 9):
        events = scenario(group, 42)
        for mode in MODES:
            rows.append(dict(group=group, seed=42, mode=mode, **run(events, mode)))
    write("groups.csv", rows)
    print(len(rows), "local simulator runs")


if __name__ == "__main__":
    experiment()
    benchmark()
