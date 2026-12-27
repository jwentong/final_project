"""消融实验：去掉 custom 的历史利用率公平项，说明其收益与代价。

结果用于报告第 4 节的“反例/边界”讨论；不改变提交的 student.py 常量。
在仓库根目录运行：
    python results/ablate_custom.py
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent
DATA_DIR = RESULTS_DIR / "data"
SEEDS = list(range(1, 11))
GROUPS = list(range(1, 9))


class Sender:
    def __init__(self):
        self.switch = None

    def __call__(self, event):
        kind = event.get("type")
        if kind == "reset":
            self.switch = Switch()
            return []
        if kind == "snapshot":
            return self.switch.snapshot()
        return self.switch.step(event)


def p_score(metrics):
    if metrics["cost"] is None:
        return 0.0
    r = metrics["rate"]
    l = metrics["latency"]
    c = metrics["cost"]
    j = metrics["fairness"]
    return 0.4 * r + 0.25 * (1 - l) + r * (0.2 * min(1, 4 / c) + 0.15 * j)


def main():
    original = Switch.CUSTOM_UTIL_WEIGHT
    rows = []
    try:
        for label, util_weight in (("custom_fair", original), ("custom_no_fair", 0.0)):
            Switch.CUSTOM_UTIL_WEIGHT = util_weight
            for group in GROUPS:
                for seed in SEEDS:
                    metrics = simulate(Sender(), scenario(group, seed), "custom")
                    rows.append({
                        "variant": label,
                        "util_weight": util_weight,
                        "group": group,
                        "seed": seed,
                        "success_rate_pct": round(metrics["rate"] * 100, 6),
                        "normalized_latency": round(metrics["latency"], 6),
                        "cost_per_success": "" if metrics["cost"] is None else round(metrics["cost"], 6),
                        "fairness_jain": round(metrics["fairness"], 6),
                        "P_score": round(p_score(metrics), 6),
                    })
    finally:
        Switch.CUSTOM_UTIL_WEIGHT = original

    with (DATA_DIR / "custom_ablation.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = []
    for label in ("custom_fair", "custom_no_fair"):
        subset = [row for row in rows if row["variant"] == label]
        summary.append({
            "variant": label,
            "mean_P": round(statistics.mean(row["P_score"] for row in subset), 6),
            "mean_success_rate_pct": round(statistics.mean(row["success_rate_pct"] for row in subset), 6),
            "mean_normalized_latency": round(statistics.mean(row["normalized_latency"] for row in subset), 6),
            "mean_cost_per_success": round(statistics.mean(float(row["cost_per_success"]) for row in subset), 6),
            "mean_fairness_jain": round(statistics.mean(row["fairness_jain"] for row in subset), 6),
        })
    with (DATA_DIR / "custom_ablation_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
