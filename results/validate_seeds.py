"""用公开生成器的 10 个随机种子复核四种策略的稳健性。

这是一项补充验证（报告中的四张主图仍使用 seed=42 的固定实验）。
在仓库根目录运行：
    python results/validate_seeds.py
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
MODES = ("random", "round_robin", "least_load", "custom")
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
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for group in GROUPS:
        for seed in SEEDS:
            events = scenario(group, seed)
            requests = sum(1 for event in events if event["type"] == "request")
            nodes = len({event["agent"]["id"] for event in events if event["type"] == "register"})
            for mode in MODES:
                metrics = simulate(Sender(), events, mode)
                rows.append({
                    "group": group,
                    "seed": seed,
                    "strategy": mode,
                    "requests": requests,
                    "nodes": nodes,
                    "success_rate_pct": round(metrics["rate"] * 100, 6),
                    "normalized_latency": round(metrics["latency"], 6),
                    "cost_per_success": "" if metrics["cost"] is None else round(metrics["cost"], 6),
                    "fairness_jain": round(metrics["fairness"], 6),
                    "P_score": round(p_score(metrics), 6),
                })
    csv_path = DATA_DIR / "seed_validation.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = []
    for mode in MODES:
        subset = [row for row in rows if row["strategy"] == mode]
        summary.append({
            "strategy": mode,
            "mean_P": round(statistics.mean(row["P_score"] for row in subset), 6),
            "mean_success_rate_pct": round(statistics.mean(row["success_rate_pct"] for row in subset), 6),
            "mean_normalized_latency": round(statistics.mean(row["normalized_latency"] for row in subset), 6),
            "mean_cost_per_success": round(statistics.mean(float(row["cost_per_success"]) for row in subset), 6),
            "mean_fairness_jain": round(statistics.mean(row["fairness_jain"] for row in subset), 6),
            "min_P": round(min(row["P_score"] for row in subset), 6),
        })
    with (DATA_DIR / "seed_validation_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)

    by_group = []
    for group in GROUPS:
        subset = [row for row in rows if row["group"] == group]
        entry = {"group": group}
        for mode in MODES:
            values = [row["P_score"] for row in subset if row["strategy"] == mode]
            entry[mode] = round(statistics.mean(values), 6)
        by_group.append(entry)
    with (DATA_DIR / "seed_validation_by_group.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(by_group[0].keys()))
        writer.writeheader()
        writer.writerows(by_group)

    # 统计 custom 相对“最好基准”的胜负，便于报告中的反例分析。
    lookup = {(row["group"], row["seed"], row["strategy"]): row for row in rows}
    wins = losses = 0
    worst = None
    for group in GROUPS:
        for seed in SEEDS:
            custom = lookup[(group, seed, "custom")]["P_score"]
            best_baseline = max(lookup[(group, seed, mode)]["P_score"] for mode in MODES[:3])
            if custom >= best_baseline:
                wins += 1
            else:
                losses += 1
                delta = custom - best_baseline
                if worst is None or delta < worst["delta"]:
                    worst = {"group": group, "seed": seed, "custom_P": custom,
                             "best_baseline_P": best_baseline, "delta": round(delta, 6)}
    info = {
        "seeds": SEEDS,
        "groups": GROUPS,
        "custom_wins_vs_best_baseline": wins,
        "custom_losses_vs_best_baseline": losses,
        "worst_case": worst,
    }
    (DATA_DIR / "seed_validation_notes.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("saved", csv_path)
    for entry in summary:
        print(entry)
    print(info)


if __name__ == "__main__":
    main()
