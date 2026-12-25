"""从四组实验的逐次记录生成报告插图。"""
import csv
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
FIG = ROOT / "figures"
COLORS = {"random": "#536DA4", "round_robin": "#C65A17", "least_load": "#825497", "custom": "#006D68"}
plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"],
                     "axes.unicode_minus": False, "font.size": 11, "text.color": "#193550",
                     "axes.labelcolor": "#193550", "xtick.color": "#334D64", "ytick.color": "#334D64",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                     "axes.edgecolor": "#ABBCC7", "xtick.major.size": 0, "ytick.major.size": 0})


def records(i):
    with (ROOT / "data" / f"exp{i}.csv").open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def line(i, key, xlabel, name):
    data = records(i)
    groups = sorted(set(float(r[key]) for r in data))
    xs = [mean(float(r["arrival_rate"]) for r in data if float(r[key]) == x) if i == 1
          else x * 100 if i == 3 else x for x in groups]
    fields = ["raw_latency", "rate"] if i == 2 else ["rate"]
    fig, grid = plt.subplots(len(fields), 1, sharex=True, squeeze=False, figsize=(8, 4.1 if i == 2 else 3.45))
    for ax, field in zip(grid[:, 0], fields):
        ax.grid(axis="y", color="#DBE4E9")
        ax.set_axisbelow(True)
        for (mode, color), marker, style in zip(COLORS.items(), "os^D", ["--", ":", "-.", "-"]):
            ys = [mean(float(r[field]) for r in data if float(r[key]) == g and r["mode"] == mode)
                  * (100 if field == "rate" else 1) for g in groups]
            ax.plot(xs, ys, label=mode, color=color, marker=marker, ls=style, markersize=6,
                    markerfacecolor=color if mode=="custom" else "white", lw=2.5 if mode=="custom" else 1.8)
            if mode == "custom" and i != 2:
                for j in [-2,-1]:
                    offset = (-5, 8) if i == 1 and j == -2 else (0, 16)
                    ax.annotate(f"{ys[j]:.1f}%", (xs[j],ys[j]), xytext=offset, textcoords="offset points",
                                ha="right" if offset[0] else "center", weight="bold", color=color,
                                bbox=dict(facecolor="white", edgecolor="none", pad=0.3))
        ax.set_ylabel("平均时延（秒）" if field=="raw_latency" else "按时完成率（%）")
        if i==2:
            ax.set_ylabel("时延（秒）" if field=="raw_latency" else "完成率（%）")
            ax.set_yticks([3, 5, 7] if field=="raw_latency" else [40,70,100])
            ax.set_ylim((2,7.3) if field=="raw_latency" else (34,108))
        else:
            ax.set_ylim((90,101.8) if i==1 else (37,106))
    if i==1:
        ax.set_xscale("log", base=2)
        ax.set_xticks(xs, [f"{x:.2f}" for x in xs])
    else:
        ax.set_xticks(xs)
    ax.set_xlabel(xlabel)
    fig.legend(*ax.get_legend_handles_labels(), ncol=4, loc="upper center", frameon=False, columnspacing=1.6)
    fig.subplots_adjust(left=.125, right=.95, top=.85, bottom=.185 if i==2 else .215, hspace=.13)
    fig.savefig(FIG / name, dpi=300)
    plt.close(fig)


def costs():
    data = records(4)
    fig, ax = plt.subplots(figsize=(8, 3.35))
    for y, (mode, color) in enumerate(COLORS.items()):
        value = mean(float(r["cost"]) for r in data if r["mode"]==mode and r["cost"])
        ax.barh(y, value, height=.58, color=color)
        ax.text(value+.08, y, f"{value:.2f}", va="center", weight="bold", fontsize=13)
    ax.set_yticks(range(4), COLORS.keys())
    ax.set_xlim(0,6.35)
    ax.set_ylim(3.55,-.95)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#DBE4E9")
    ax.axvline(4, color="#193550", lw=1.6, ls="--")
    ax.text(4.08,-.62,"评分参考值 4",va="center")
    ax.set_xlabel("单位成功成本（仿真费用单位 / 个）")
    fig.subplots_adjust(left=.19,right=.98,top=.99,bottom=.21)
    fig.savefig(FIG / "fig4_cost_per_success.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    FIG.mkdir(exist_ok=True)
    line(1, "scale", "平均到达率（请求 / 秒，对数刻度）", "fig1_arrival_rate_vs_on_time.png")
    line(2, "nodes", "节点数（个）", "fig2_nodes_vs_latency.png")
    line(3, "ratio", "故障节点比例（%）", "fig3_failure_ratio_vs_completion.png")
    costs()
