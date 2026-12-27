# -*- coding: utf-8 -*-
"""custom 策略的反例场景（报告“表现较差的场景”与算法分析用）。

20 个同技能节点、到达率 0.15 请求/秒、60 个请求、允许时长 20–80 秒。
在该低负载场景中 custom 的 P 低于 round_robin：省成本、低时延，但负载公平性差。
运行: python results/counterexample.py
"""
import csv
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from student import Switch  # noqa: E402
from simulator import simulate  # noqa: E402
from public_cases import agent, register, request, task  # noqa: E402

DATA = os.path.join(ROOT, "results", "data")


class Local:
    def __init__(self):
        self.sw = Switch()

    def __call__(self, ev):
        if ev["type"] == "reset":
            self.sw = Switch()
            return []
        return self.sw.step(ev)


def score(m):
    R, L, C, J = m["rate"], m["latency"], m["cost"], m["fairness"]
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)


def build():
    rng = random.Random(686)
    nodes = [agent("A%d" % i, ["math"], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
             for i in range(20)]
    events = [register(a) for a in nodes]
    t = 0.0
    for i in range(60):
        t += rng.expovariate(0.15)
        events.append(request(task("T%d" % i, "math", round(t + rng.randint(20, 80), 2)), round(t, 2)))
    return nodes, events


def main():
    nodes, events = build()
    rows = []
    for mode in ("random", "round_robin", "least_load", "custom"):
        m = simulate(Local(), events, mode)
        rows.append({"strategy": mode, "R": round(m["rate"], 4), "L": round(m["latency"], 4),
                     "C": round(m["cost"], 4), "J": round(m["fairness"], 4),
                     "P": round(score(m), 4)})
    path = os.path.join(DATA, "counterexample.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("nodes", len(nodes), "requests", 60, "arrival_rate", 0.15, "seed", 686)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
