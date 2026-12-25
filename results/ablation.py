"""分别去掉 custom 的时延、费用、公平三项，看 P 降多少。

用法：python results/ablation.py。使用没有参与调参的种子 5000–5019。
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import student  # noqa: E402
from results.score_custom import SEEDS, direct, points  # noqa: E402
from simulator import scenario, simulate  # noqa: E402

CASES = {"完整策略": None, "去掉时延项": "LATENCY_WEIGHT", "去掉费用项": "COST_WEIGHT", "去掉公平项": "FAIR_WEIGHT"}


def run(job):
    name, group, seed = job
    weights = {key: getattr(student, key) for key in CASES.values() if key}
    if CASES[name]:
        setattr(student, CASES[name], 0.0)
    try:
        m = simulate(direct(), scenario(group, seed), "custom")
    finally:
        for key, value in weights.items():
            setattr(student, key, value)
    return points(m)[0], m["rate"], m["latency"], m["cost"], m["fairness"]


if __name__ == "__main__":
    seeds = list(SEEDS["check"])
    with ProcessPoolExecutor() as pool:
        for name in CASES:
            rows = list(pool.map(run, [(name, g, s) for g in range(1, 9) for s in seeds], chunksize=4))
            p, rate, latency, cost, fairness = (sum(r[i] for r in rows) / len(rows) for i in range(5))
            print(f"{name}  P {p:.4f}  按时完成率 {rate:.3f}  归一化时延 {latency:.3f}  单位成本 {cost:.2f}  公平 {fairness:.3f}")
