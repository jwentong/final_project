#!/usr/bin/env python3
"""Estimate the hidden-evaluation score on the eight public scenario families.

Runs the real student.Switch through simulator.simulate for seeds 42..51 and
prints R, L, C, J, P and the estimated 30-point hidden score:
    8 * (1.5 + 2.25 * mean(P))
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402


def p_score(metrics):
    rate, latency, cost, fairness = metrics["rate"], metrics["latency"], metrics["cost"], metrics["fairness"]
    if not rate or cost is None:
        return 0.0
    return 0.40 * rate + 0.25 * (1.0 - latency) + rate * (0.20 * min(1.0, 4.0 / cost) + 0.15 * fairness)


def job(args):
    group, seed = args
    events = scenario(group, seed)
    holder = {}

    def send(event):
        if event["type"] == "reset":
            holder["switch"] = Switch()
            return []
        if event["type"] == "snapshot":
            return holder["switch"].snapshot()
        return holder["switch"].step(event)

    metrics = simulate(send, events, "custom")
    return group, seed, metrics, p_score(metrics)


def main():
    seeds = list(range(42, 52))
    groups = list(range(1, 9))
    jobs = [(group, seed) for group in groups for seed in seeds]
    with ProcessPoolExecutor(max_workers=min(16, os.cpu_count() or 4)) as pool:
        rows = list(pool.map(job, jobs))
    print("AgentSwitch custom 策略：8 类场景 × 10 种子（42–51）")
    print("group    R        L        C       J        P      est/3.75")
    total = 0.0
    for group in groups:
        items = [row for row in rows if row[0] == group]
        avg = lambda key: sum(item[2][key] for item in items) / len(items)
        mean_p = sum(item[3] for item in items) / len(items)
        total += mean_p
        print(f"H{group}    {avg('rate'):.4f}   {avg('latency'):.4f}   {avg('cost'):.3f}   "
              f"{avg('fairness'):.4f}   {mean_p:.4f}   {1.5 + 2.25 * mean_p:.3f}")
    mean_p = total / len(groups)
    print(f"mean P = {mean_p:.4f}")
    print(f"estimated hidden score = 8 * (1.5 + 2.25 * P) = {8 * (1.5 + 2.25 * mean_p):.2f} / 30")


if __name__ == "__main__":
    main()
