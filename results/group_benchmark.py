# -*- coding: utf-8 -*-
"""8 类隐藏同构场景（simulator.scenario）下的 5 策略对比。
生成 results/group_scores.csv、results/group_scores_summary.csv、results/exp4_cost.csv
以及 results/fig5_group_scores.png。
"""
import os
import sys
import csv
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

try:
    fm.fontManager.addfont(r"C:\Windows\Fonts\msyh.ttc")
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
except Exception:
    pass
plt.rcParams["axes.unicode_minus"] = False

from channel import Channel
from simulator import scenario, simulate

MODES = ["static", "random", "round_robin", "least_load", "custom"]
NAMES = {1: "H1 常规", 2: "H2 大规模", 3: "H3 突发", 4: "H4 热点",
         5: "H5 异构高负载", 6: "H6 随机离线", 7: "H7 并行汇合", 8: "H8 混合"}


def P(m):
    R = m["rate"]; L = m["latency"]; C = m["cost"]; J = m["fairness"]
    if C is None:
        return 0.0
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)


def main(seeds=(42, 43, 44, 45, 46)):
    rows = []
    t0 = time.time()
    for sd in seeds:
        for g in range(1, 9):
            ev = scenario(g, sd)
            for mode in MODES:
                ch = Channel()
                try:
                    m = simulate(ch, ev, mode)
                finally:
                    ch.close()
                row = dict(group=g, seed=sd, mode=mode, **m)
                row["P"] = P(m)
                rows.append(row)
            print("seed=%d group=%d done (%.0fs)" % (sd, g, time.time() - t0), flush=True)

    fields = ["group", "seed", "mode", "rate", "latency", "cost", "fairness",
              "blocked", "throughput", "utilization", "P"]
    with open(os.path.join(HERE, "group_scores.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fields})

    # 按 group/mode 求均值
    from collections import defaultdict
    agg = defaultdict(list)
    for r in rows:
        agg[(r["group"], r["mode"])].append(r)
    summ = []
    for (g, mode), rs in sorted(agg.items()):
        s = {"group": g, "mode": mode}
        for k in ["rate", "latency", "cost", "fairness", "blocked", "P"]:
            s[k] = sum(x[k] for x in rs) / len(rs)
        summ.append(s)
    with open(os.path.join(HERE, "group_scores_summary.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0].keys()))
        w.writeheader()
        w.writerows(summ)

    # 各策略 8 组×5 种子平均 P、平均成本
    print("\n=== mean over 8 groups x 5 seeds ===")
    for mode in MODES:
        sub = [r for r in rows if r["mode"] == mode]
        print("%-11s P=%.4f  rate=%.4f cost=%.2f fairness=%.3f" % (
            mode, sum(r["P"] for r in sub) / len(sub),
            sum(r["rate"] for r in sub) / len(sub),
            sum(r["cost"] for r in sub if r["cost"] is not None) / max(1, sum(1 for r in sub if r["cost"] is not None)),
            sum(r["fairness"] for r in sub) / len(sub)))

    # 单位成功任务成本（exp4）：每个策略在 8 组×5 种子上的平均
    cost_rows = []
    for mode in MODES:
        sub = [r["cost"] for r in rows if r["mode"] == mode and r["cost"] is not None]
        cost_rows.append({"mode": mode, "mean_unit_cost": sum(sub) / len(sub),
                          "std": (sum((x - sum(sub) / len(sub)) ** 2 for x in sub) / len(sub)) ** 0.5})
    with open(os.path.join(HERE, "exp4_cost.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["mode", "mean_unit_cost", "std"])
        w.writeheader()
        w.writerows(cost_rows)

    # 图4：单位成功任务成本
    fig, ax = plt.subplots(figsize=(8, 4.2))
    labels = ["static", "random", "round_robin", "least_load", "custom"]
    vals = [next(c["mean_unit_cost"] for c in cost_rows if c["mode"] == m) for m in labels]
    errs = [next(c["std"] for c in cost_rows if c["mode"] == m) for m in labels]
    bars = ax.bar(labels, vals, yerr=errs, capsize=3)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.05, "%.2f" % v, ha="center", fontsize=8)
    ax.set_ylabel("单位成功任务成本（仿真单位）")
    ax.set_title("图4  各策略的单位成功任务成本（8 类场景 × 5 种子的平均）")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig4_cost.png"), dpi=170)
    plt.close(fig)

    # 图5：8 类场景 P 值（custom vs 其他）
    fig, ax = plt.subplots(figsize=(11, 4.6))
    import numpy as np
    x = np.arange(1, 9)
    w = 0.16
    for i, mode in enumerate(MODES):
        ys = [next(s["P"] for s in summ if s["group"] == g and s["mode"] == mode) for g in range(1, 9)]
        ax.bar(x + (i - 2) * w, ys, width=w, label=mode)
    ax.set_xticks(x)
    ax.set_xticklabels([NAMES[g] for g in range(1, 9)], fontsize=8)
    ax.set_ylabel("P（综合性能分）")
    ax.set_title("图5  8 类场景下各策略的综合性能 P（5 个随机种子平均）")
    ax.legend(fontsize=7)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig5_group_scores.png"), dpi=170)
    plt.close(fig)
    print("DONE")


if __name__ == "__main__":
    main()
