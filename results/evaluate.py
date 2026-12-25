"""对照实验：在同一事件序列上比较四种策略，并按 SCORING.md 计算 P 分数。

用法：
    python results/evaluate.py [--groups 1..8] [--seeds 1..10] [--out results/metrics.csv]

输出：
    results/metrics.csv —— 每次实验的原始指标；
    终端 —— 按策略聚合的平均 P 分数与各项指标。
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from simulator import scenario, simulate
from student import Switch


def make_send():
    box = {"switch": None}

    def send(event):
        if event["type"] == "reset":
            box["switch"] = Switch()
            return []
        if event["type"] == "snapshot":
            return box["switch"].snapshot()
        return box["switch"].step(event)

    return send


def score_p(metrics):
    r = metrics["rate"]
    latency = metrics["latency"]
    cost = metrics["cost"]
    fairness = metrics["fairness"]
    cost_term = min(1.0, 4.0 / cost) if cost else 1.0
    return 0.40 * r + 0.25 * (1.0 - latency) + r * (0.20 * cost_term + 0.15 * fairness)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--groups", default="1-8")
    parser.add_argument("--seeds", default="1-10")
    parser.add_argument("--modes", default="random,round_robin,least_load,custom")
    parser.add_argument("--out", default="results/metrics.csv")
    args = parser.parse_args()

    def parse_range(text, lo, hi):
        out = set()
        for part in text.split(","):
            if "-" in part:
                a, b = part.split("-", 1)
                out.update(range(int(a), int(b) + 1))
            else:
                out.add(int(part))
        return sorted(x for x in out if lo <= x <= hi)

    groups = parse_range(args.groups, 1, 8)
    seeds = parse_range(args.seeds, 1, 10**6)
    modes = tuple(args.modes.split(","))

    rows = []
    agg = {mode: {key: 0.0 for key in ("rate", "latency", "cost", "fairness", "p", "n")} for mode in modes}

    for g in groups:
        for seed in seeds:
            events = scenario(g, seed)
            for mode in modes:
                metrics = simulate(make_send(), events, mode)
                p = score_p(metrics)
                rows.append([g, seed, mode, metrics["rate"], metrics["latency"],
                             metrics["cost"], metrics["fairness"], metrics["blocked"],
                             metrics["throughput"], metrics["utilization"], p])
                for key in ("rate", "latency", "cost", "fairness", "p"):
                    agg[mode][key] += metrics[key] if key != "p" else p
                agg[mode]["n"] += 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["group", "seed", "mode", "rate", "latency", "cost",
                         "fairness", "blocked", "throughput", "utilization", "p"])
        writer.writerows(rows)

    print(f"{'mode':<12} {'P':>7} {'rate':>7} {'latency':>8} {'cost':>7} {'fairness':>8}")
    for mode in modes:
        a = agg[mode]
        n = a["n"] or 1
        print(f"{mode:<12} {a['p']/n:7.4f} {a['rate']/n:7.4f} {a['latency']/n:8.4f} "
              f"{a['cost']/n:7.3f} {a['fairness']/n:8.4f}")
    print(f"结果已保存到 {out.resolve()}")


if __name__ == "__main__":
    main()
