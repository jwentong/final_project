"""读取 results/summary.csv，画出四张对照图。

用法：python results/plot_figures.py（需要 matplotlib，仅画图用，核心代码不依赖它）
"""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"], "axes.unicode_minus": False,
    "font.size": 10.5, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8a8f98",
    "axes.grid": True, "grid.color": "#e3e6e8", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "savefig.dpi": 220, "savefig.bbox": "tight",
})
# 颜色之外再用线型和标记区分，黑白打印也能认
STYLE = {
    "custom": dict(color="#257de0", marker="o", linestyle="-", linewidth=2.4, zorder=5),
    "random": dict(color="#f47230", marker="s", linestyle="--"),
    "round_robin": dict(color="#00b894", marker="^", linestyle="-."),
    "least_load": dict(color="#6a4ce2", marker="D", linestyle=":"),
}
rows = list(csv.DictReader(open(HERE / "summary.csv", encoding="utf-8-sig")))


def series(experiment, mode, key, scale=1.0):
    part = [r for r in rows if r["experiment"] == experiment and r["mode"] == mode]
    return ([float(r["x"]) for r in part], [scale * float(r[key]) for r in part],
            [scale * float(r[key + "_ci95"]) for r in part])


def lines(ax, experiment, key, scale=1.0):
    for mode, style in STYLE.items():
        x, y, e = series(experiment, mode, key, scale)
        ax.errorbar(x, y, yerr=e, label=mode, markersize=6, capsize=3, elinewidth=1,
                    markeredgecolor="white", markeredgewidth=0.8, **style)


def save(fig, name):
    fig.savefig(HERE / name)
    plt.close(fig)


fig, ax = plt.subplots(figsize=(6.6, 3.7))
lines(ax, "arrival", "on_time", 100)
ax.set(xlabel="到达率（请求/秒）", ylabel="按时完成率（%）", ylim=(82, 101), xticks=[1, 2, 4, 6, 8, 10, 12],
       yticks=[82, 85, 88, 91, 94, 97, 100])
ax.legend(title="策略", loc="lower left")
save(fig, "fig1_arrival_rate.png")

fig, (top, low) = plt.subplots(2, 1, figsize=(6.6, 5.4), sharex=True, height_ratios=[3, 2])
lines(top, "nodes", "service_delay")
top.set(ylabel="平均服务时延（秒）", ylim=(0, None))
top.legend(title="策略", loc="upper right")
lines(low, "nodes", "on_time", 100)
low.set(xlabel="节点数（个）", ylabel="按时完成率（%）", ylim=(50, 102), xticks=[4, 8, 12, 16, 24, 32])
save(fig, "fig2_node_count.png")

fig, ax = plt.subplots(figsize=(6.6, 3.7))
lines(ax, "failure", "on_time", 100)
ax.set(xlabel="故障节点比例（%）", ylabel="完成率（%）", ylim=(60, 102), xticks=[0, 12.5, 25, 37.5, 50, 75],
       xticklabels=["0", "12.5", "25", "37.5", "50", "75"])
ax.legend(title="策略", loc="lower left")
save(fig, "fig3_failure_ratio.png")

fig, ax = plt.subplots(figsize=(6.6, 3.5))
modes = ["static", "random", "round_robin", "least_load", "custom"]
for i, mode in enumerate(modes):
    _, y, e = series("cost", mode, "unit_cost")
    ax.bar(i, y[0], width=0.56, color=STYLE.get(mode, {"color": "#8a8f98"})["color"],
           hatch=None if mode == "custom" else "//", edgecolor="white", linewidth=0)
    ax.errorbar(i, y[0], yerr=e[0], color="#33393d", capsize=4, elinewidth=1.2)
    ax.text(i, y[0] + e[0] + 0.12, f"{y[0]:.2f}", ha="center")
ax.set(xlabel="策略名称", ylabel="单位成功任务成本（费用/成功任务）", ylim=(0, 7.4))
ax.set_xticks(range(len(modes)), modes)
ax.grid(axis="x", visible=False)
save(fig, "fig4_unit_cost.png")
