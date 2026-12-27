# -*- coding: utf-8 -*-
"""读取 results/data 中实测原始值，绘制四张报告对照图（仅绘图阶段使用 Matplotlib）。

运行（项目根目录）：python results/plot_results.py
不改写原始数据；若没有成功任务，成本图标为“无可用数据”。
"""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 10.0,
    # 论文插图内的文字（坐标轴、刻度、图例、数值标注）全部用纯黑色；颜色只用于数据线/柱。
    "text.color": "#000000",
    "axes.labelcolor": "#000000",
    "xtick.color": "#000000",
    "ytick.color": "#000000",
    "legend.labelcolor": "#000000",
    "axes.labelsize": 10.5,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "legend.fontsize": 8.6,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "axes.edgecolor": "#444444",
    "axes.linewidth": 0.8,
})

ORDER = ("random", "round_robin", "least_load", "custom")
LABEL = {"random": "random（随机）", "round_robin": "round_robin（轮询）",
         "least_load": "least_load（最小负载）", "custom": "custom（本文）"}
COLOR = {"random": "#6F6F6F", "round_robin": "#DD8A00",
         "least_load": "#1769AA", "custom": "#7B3294"}
# 三种基准用空心标记与不同线型；曲线重合时仍可从标记边缘和图注辨认。
STYLE = {
    "random": dict(color=COLOR["random"], linestyle=(0, (4, 2)), marker="o", ms=5.0,
                   mfc="white", mec=COLOR["random"], mew=1.2, lw=1.35, zorder=2),
    "round_robin": dict(color=COLOR["round_robin"], linestyle=(0, (1.4, 1.4)), marker="s", ms=4.8,
                        mfc="white", mec=COLOR["round_robin"], mew=1.2, lw=1.35, zorder=3),
    "least_load": dict(color=COLOR["least_load"], linestyle=(0, (5, 1.5, 1.2, 1.5)), marker="^", ms=5.2,
                       mfc="white", mec=COLOR["least_load"], mew=1.2, lw=1.35, zorder=4),
    "custom": dict(color=COLOR["custom"], linestyle="-", marker="D", ms=5.2,
                   mfc=COLOR["custom"], mec=COLOR["custom"], mew=0.7, lw=2.15, zorder=5),
}


def load(name):
    with (DATA / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row, key):
    v = row[key]
    return None if v == "" else float(v)


def grouped(rows, xkey):
    out = defaultdict(list)
    for row in rows:
        out[row["mode"]].append((float(row[xkey]), row))
    for values in out.values():
        values.sort(key=lambda pair: pair[0])
    return out


def style_axes(ax, ygrid=True):
    ax.grid(axis="y" if ygrid else "both", color="#D8DEE4", linewidth=0.55, alpha=0.9, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(direction="out", length=3.2, width=0.7, pad=3)


def save(fig, filename):
    fig.tight_layout(pad=0.35)
    path = FIG / filename
    fig.savefig(path, dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.045)
    plt.close(fig)
    print("保存", path.relative_to(ROOT))


def plot_arrival():
    rows = load("arrival_rate_raw.csv")
    data = grouped(rows, "observed_arrival_rate")
    fig, ax = plt.subplots(figsize=(6.35, 3.85))
    for mode in ORDER:
        x = [p[0] for p in data[mode]]
        y = [100 * num(r, "rate") for _, r in data[mode]]
        ax.plot(x, y, label=LABEL[mode], **STYLE[mode])
    ax.set_xlabel("请求到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_xlim(0.0, 13.9)
    ax.set_ylim(82, 102)
    ax.set_yticks([85, 90, 95, 100])
    ax.xaxis.set_major_locator(MultipleLocator(2))
    style_axes(ax)
    ax.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", edgecolor="#D0D0D0",
              framealpha=0.96, columnspacing=1.0, handlelength=2.4, borderpad=0.45).set_zorder(10)
    save(fig, "fig1_arrival_rate.png")


def plot_nodes():
    rows = load("node_count_raw.csv")
    data = grouped(rows, "node_count")
    fig, ax = plt.subplots(figsize=(6.35, 3.85))
    for mode in ORDER:
        x = [p[0] for p in data[mode]]
        y = [num(r, "service_latency_mean_s") for _, r in data[mode]]
        ax.plot(x, y, label=LABEL[mode], **STYLE[mode])
    ax.set_xlabel("在线节点数量（个）")
    ax.set_ylabel("成功任务平均服务时延（秒）")
    ax.set_xticks(sorted({p[0] for p in data["custom"]}))
    ax.set_xlim(1.4, 16.6)
    ax.set_ylim(0, 48)
    style_axes(ax)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#D0D0D0",
              framealpha=0.96, borderpad=0.45).set_zorder(10)
    save(fig, "fig2_node_count_latency.png")


def plot_fault():
    rows = load("fault_fraction_raw.csv")
    data = grouped(rows, "fault_fraction_pct")
    fig, ax = plt.subplots(figsize=(6.35, 3.85))
    for mode in ORDER:
        x = [p[0] for p in data[mode]]
        y = [100 * num(r, "rate") for _, r in data[mode]]
        ax.plot(x, y, label=LABEL[mode], **STYLE[mode])
    ax.set_xlabel("离线节点比例（%）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_xlim(-2.5, 82.5)
    ax.set_ylim(38, 103)
    ax.set_xticks(list(range(0, 81, 10)))
    ax.set_yticks([40, 50, 60, 70, 80, 90, 100])
    style_axes(ax)
    ax.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", edgecolor="#D0D0D0",
              framealpha=0.96, columnspacing=1.0, handlelength=2.4, borderpad=0.45).set_zorder(10)
    save(fig, "fig3_fault_fraction.png")


def plot_cost():
    rows = {r["mode"]: r for r in load("strategy_cost_raw.csv")}
    fig, ax = plt.subplots(figsize=(6.35, 3.85))
    xs = range(len(ORDER))
    heights = []
    for mode in ORDER:
        cost = num(rows[mode], "cost")
        # 无成功任务时按约定标为无可用数据，不画虚构数值或零成本柱。
        heights.append(0.0 if cost is None else cost)
    bars = ax.bar(xs, heights, width=0.56, color=[COLOR[m] for m in ORDER],
                  edgecolor="#333333", linewidth=0.55, zorder=3)
    for i, mode in enumerate(ORDER):
        cost = num(rows[mode], "cost")
        if cost is None:
            ax.text(i, 0.12, "无可用数据", ha="center", va="bottom", fontsize=9.0)
        else:
            ax.text(i, cost + 0.11, f"{cost:.3f}", ha="center", va="bottom", fontsize=9.3, color="#000000")
    ax.axhline(4.0, color="#777777", linewidth=1.0, linestyle=(0, (4, 2.5)), zorder=1,
               label="评分成本参考值 4")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(["random\n随机", "round_robin\n轮询", "least_load\n最小负载", "custom\n本文"])
    ax.set_xlabel("路由策略")
    ax.set_ylabel("单位成功任务成本（仿真单位）")
    ax.set_ylim(0, 7.05)
    style_axes(ax)
    ax.set_xlim(-0.55, len(ORDER) - 0.45)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#D0D0D0",
              framealpha=0.96, borderpad=0.42, handlelength=2.3).set_zorder(10)
    save(fig, "fig4_unit_cost.png")


if __name__ == "__main__":
    plot_arrival()
    plot_nodes()
    plot_fault()
    plot_cost()
