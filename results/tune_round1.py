# -*- coding: utf-8 -*-
"""custom 策略权重调参（第一轮）：8 类场景 seed=42，目标最大化 sum(P)。

用法（final_project 目录）：python results/tune_round1.py
权重通过环境变量 AS_W_DELAY / AS_W_COST / AS_W_LOAD / AS_W_UTIL 传给 student.py。
"""
import os
import sys
import json
import itertools

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from simulator import scenario, simulate
from channel import Channel

EV = {g: scenario(g, 42) for g in range(1, 9)}


def P(m):
    R = m["rate"]; L = m["latency"]; C = m["cost"]; J = m["fairness"]
    if C is None:
        return 0.0
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)


def eval_combo(wd, wc, wl, wu):
    os.environ["AS_W_DELAY"] = str(wd)
    os.environ["AS_W_COST"] = str(wc)
    os.environ["AS_W_LOAD"] = str(wl)
    os.environ["AS_W_UTIL"] = str(wu)
    ps = []
    for g in range(1, 9):
        ch = Channel()
        try:
            m = simulate(ch, EV[g], "custom")
        finally:
            ch.close()
        ps.append(P(m))
    return sum(ps), ps


if __name__ == "__main__":
    grid = list(itertools.product((0.5, 1.0, 2.0), (0.15, 0.35, 0.6),
                                  (0.3, 0.6, 1.0), (0.0, 0.3)))
    results = []
    for i, combo in enumerate(grid):
        tot, ps = eval_combo(*combo)
        results.append({"w": combo, "sumP": tot, "ps": ps})
        print(i + 1, "/", len(grid), combo, "sumP=%.4f" % tot, flush=True)
    results.sort(key=lambda r: -r["sumP"])
    print("TOP:", results[:5])
    json.dump(results, open(os.path.join(HERE, "tuning_round1.json"), "w", encoding="utf-8"), indent=1)
