"""同一工作负载下比较四策略，仅用标准库及原版 simulator。"""
import csv
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from simulator import simulate
from student import Switch

SEED = 42
MODES = ["random", "round_robin", "least_load", "custom"]
N = 600


def workload(rate, count, failed):
    # 隔离节点、请求与故障抽样的随机流，保证改变节点数不影响请求。
    rng = random.Random(SEED)
    nodes = [dict(id=f"A{i:02}", skills=[f"s{i % 4}"], capacity=rng.randint(1, 3),
                  delay=rng.randint(2, 10), cost=rng.randint(1, 9)) for i in range(count)]
    events = [dict(type="register", time=0, agent=a) for a in nodes]
    rng = random.Random(SEED + 1)
    raw = [0.]
    for _ in range(N - 1):
        raw.append(raw[-1] + rng.expovariate(1))
    for i, stamp in enumerate(raw):
        time = round(stamp / raw[-1] * N / rate, 6)
        t = dict(id=f"T{i}", skill=f"s{rng.randrange(4)}", deadline=time + rng.randint(12, 40),
                 target=None, deps=[])
        events.append(dict(type="request", time=time, task=t))
    for a in random.Random(SEED + 2).sample(nodes, failed):
        events.append(dict(type="offline", time=30, id=a["id"]))
    return events


def trial(events, mode, point, writer):
    rows = {}
    prices = {}
    switch = Switch()
    peak = 0

    def send(e):
        nonlocal peak
        if e["type"] == "reset":
            return []
        if e["type"] == "register":
            a = e["agent"]
            prices[a["id"]] = a["cost"]
        if e["type"] == "request":
            t = e["task"]
            rows[t["id"]] = dict(arrival=e["time"], path=[], paid=0)
        actions = switch.step(e)
        peak = max(peak, len(switch.waiting))
        for op, k, *rest in actions:
            r = rows[k]
            if op == "start":
                r["paid"] += prices[rest[0]]
                r["path"].append(f'{rest[0]}@{e["time"]}')
            else:
                r.update(outcome=op, end=e["time"])
        return actions

    m = simulate(send, events, mode)
    assert not switch.live and len(rows) == N
    times = []
    for k, r in rows.items():
        if r["outcome"] == "result":
            times.append(r["end"] - r["arrival"])
        writer.writerow([point, mode, k, r["arrival"], r["end"], r["outcome"],
                         "|".join(r["path"]), r["paid"]])
    paid = sum(r["paid"] for r in rows.values())
    n = len(times)
    assert math.isclose(m["rate"], n / N)
    assert (math.isclose(m["cost"], paid / n) if n else m["cost"] is None)
    retries = [r for r in rows.values() if len(r["path"]) > 1]
    rescued = sum(r["outcome"] == "result" for r in retries)
    # 从总派发费减去每个成功任务最后一次执行的费用，剩余为中断、失败的费用。
    useful = sum(prices[r["path"][-1].split("@")[0]] for r in rows.values()
                 if r["outcome"] == "result")
    return dict(success=n, paid=paid, mean_seconds=sum(times)/n if n else None,
                peak_queue=peak, retried=len(retries), rescued=rescued,
                useful_paid=useful, lost_paid=paid-useful, **m)


def main():
    points = [("rate", rate, rate, 20, 0) for rate in (2, 4, 6, 8, 10, 12)]
    points += [("nodes", count, 6, count, 0) for count in (8, 12, 16, 20, 24, 28)]
    points += [("failure", 5*k, 6, 20, k) for k in range(0, 13, 2)]
    summary = []
    with (HERE / "tasks.csv").open("w", newline="", encoding="utf8") as f, \
            (HERE / "inputs.jsonl").open("w", encoding="utf8") as raw:
        writer = csv.writer(f)
        writer.writerow(["point","mode","task","arrival","end","outcome","starts","paid"])
        for axis, x, rate, count, failed in points:
            name = f"{axis}-{x}"
            events = workload(rate, count, failed)
            print(json.dumps(dict(point=name, events=events), separators=(",", ":")), file=raw)
            for mode in MODES:
                metrics = trial(events, mode, name, writer)
                summary.append(dict(point=name, axis=axis, x=x, mode=mode, seed=SEED,
                                    offered=rate, nodes=count, offline=failed, **metrics))
    with (HERE / "summary.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=summary[0])
        writer.writeheader()
        writer.writerows(summary)
    print(f"{len(points)} points, {len(summary)} runs, {N * len(summary)} task records")


if __name__ == "__main__":
    main()
