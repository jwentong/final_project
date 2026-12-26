# -*- coding: utf-8 -*-
"""custom 策略权重调参（第二轮）：加大 W_UTIL 公平性权重。

用法（final_project 目录）：python results/tune_round2.py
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

from tune_round1 import eval_combo

if __name__ == "__main__":
    grid = list(itertools.product((1.0, 2.0), (0.35, 0.6), (0.3, 0.6), (0.5, 1.0, 2.0, 4.0)))
    results = []
    for i, combo in enumerate(grid):
        tot, ps = eval_combo(*combo)
        results.append({"w": combo, "sumP": tot, "ps": ps})
        print(i + 1, "/", len(grid), combo, "sumP=%.4f" % tot, flush=True)
    results.sort(key=lambda r: -r["sumP"])
    print("TOP:", results[:5])
    json.dump(results, open(os.path.join(HERE, "tuning_round2.json"), "w", encoding="utf-8"), indent=1)
