"""复现实验，Python 3.12。仿真和独立核算只依赖标准库。"""
from pathlib import Path
import csv
import gzip
import json
import math
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from simulator import simulate
from public_cases import register, request, task, agent, event
from student import Switch

SEED = 42
N = 480
SKILLS = ("math", "code", "search", "text")
MODES = ("random", "round_robin", "least_load", "custom")
RATES = (1, 2, 4, 6, 8, 10, 12, 14)
SIZES = (8, 12, 16, 20, 24, 28, 32)
FAULTS = (0, 10, 20, 30, 40, 50, 60)
FAULT_TIME = 24


def workload(rate=6, count=20, failure=0):
    rng = random.Random(SEED)
    # 每四个节点一层。改变规模时只增减尾部节点，业务随机流与节点数无关。
    pairs = [(3, 8), (8, 2), (5, 4), (10, 1), (2, 9), (6, 3), (4, 5), (7, 2)]
    nodes = []
    for i in range(count):
        delay, cost = pairs[i // 4]
        nodes.append(agent(f"N{i:02}", [SKILLS[i % 4]], 2, delay, cost))
    events = [register(a) for a in nodes]
    for i in range(N):
        skill, ttl = rng.choice(SKILLS), rng.randint(8, 35)
        at = i / rate
        events.append(request(task(f"Q{i}", skill, at + ttl), at))
    order = list(range(count))
    random.Random(SEED).shuffle(order)
    for i in order[:count * failure // 100]:
        events.append(event("offline", FAULT_TIME, id=nodes[i]["id"]))
    return events


def run(events, mode):
    trace = []
    switch = None
    def send(e):
        nonlocal switch
        if e["type"] == "reset":
            switch = Switch()
            return []
        acts = switch.step(e)
        trace.append([e, acts])
        return acts
    metrics = simulate(send, events, mode)
    assert not switch.snapshot()["active"] and not switch.snapshot()["waiting"]
    # 不依赖 Switch 内部状态。逐动作重算成功数、实际秒数和费用。
    arrivals, prices, elapsed, ends = {}, {}, {}, set()
    starts = bill = 0
    for e, actions in trace:
        if e["type"] == "register":
            a = e["agent"]
            prices[a["id"]] = a["cost"]
        if e["type"] == "request":
            arrivals[e["task"]["id"]] = e["time"]
        for op, key, *args in actions:
            assert key not in ends
            if op == "start":
                starts += 1
                bill += prices[args[0]]
            else:
                ends.add(key)
                if op == "result":
                    elapsed[key] = e["time"] - arrivals[key]
    n = len(elapsed)
    assert ends == set(arrivals)
    assert math.isclose(n / len(arrivals), metrics["rate"])
    assert (math.isclose(bill / n, metrics["cost"]) if n else metrics["cost"] is None)
    return dict(mode=mode, seed=SEED, requests=len(arrivals), starts=starts, success=n,
                bill=bill, mean_s=sum(elapsed.values()) / n if n else None, **metrics), trace


def points():
    for rate in RATES:
        yield "rate", rate, rate, 20, 0
    for size in SIZES:
        yield "nodes", size, 6, size, 0
    for frac in FAULTS:
        yield "offline", frac, 6, 20, frac
    yield "cost", 6, 6, 20, 0


def main():
    rows = []
    with (HERE / "raw.jsonl.gz").open("wb") as stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as raw:
            for axis, x, rate, count, pct in points():
                events = workload(rate, count, pct)
                for mode in MODES:
                    stats, trace = run(events, mode)
                    row = dict(axis=axis, x=x, arrival_per_s=rate, nodes=count, offline_pct=pct,
                               fault_s=FAULT_TIME if pct else None, **stats)
                    rows.append(row)
                    raw.write((json.dumps(dict(summary=row, trace=trace), separators=(",", ":"))
                               + "\n").encode())
    with (HERE / "summary.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "runs, all costs and completion counts agree")
    for r in rows:
        if r["axis"] == "cost":
            print(r["mode"], r["success"], r["starts"], r["bill"], r["mean_s"], r["cost"])


if __name__ == "__main__":
    main()
