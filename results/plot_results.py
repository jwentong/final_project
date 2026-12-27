"""根据 results/data 生成四张报告图。

需要 matplotlib：
    python results/plot_results.py

图 1：到达率 - 按时完成率；图 2：节点数 - 平均服务时延/完成率；
图 3：故障节点比例 - 完成率；图 4：策略 - 单位成功任务成本。
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import ticker  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"

RESULTS_DIR = Path(__file__).resolve().parent
DATA_DIR = RESULTS_DIR / "data"
FIG_DIR = RESULTS_DIR / "figures"
MODES = ("random", "round_robin", "least_load", "custom")
STYLES = {
    "random": {"label": "random", "color": "#64748b", "marker": "o", "linestyle": "--", "linewidth": 1.8},
    "round_robin": {"label": "round_robin", "color": "#d97706", "marker": "s", "linestyle": "-.", "linewidth": 1.8},
    "least_load": {"label": "least_load", "color": "#059669", "marker": "^", "linestyle": ":", "linewidth": 2.0},
    "custom": {"label": "custom", "color": "#2563eb", "marker": "D", "linestyle": "-", "linewidth": 2.8},
}


def read_rows(filename):
    with (DATA_DIR / filename).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def as_float(value):
    return None if value in ("", None) else float(value)


def add_grid(axis):
    axis.grid(True, color="#dbe5f0", linewidth=0.8, alpha=0.85)
    axis.set_axisbelow(True)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    axis.spines["left"].set_color("#94a3b8")
    axis.spines["bottom"].set_color("#94a3b8")


def plot_arrival():
    rows = read_rows("exp1_arrival.csv")
    x_values = sorted({as_float(row["arrival_rate_req_per_s"]) for row in rows})
    fig, axis = plt.subplots(figsize=(8.4, 4.9))
    for mode in MODES:
        pairs = sorted(
            (as_float(row["arrival_rate_req_per_s"]), as_float(row["success_rate_pct"]))
            for row in rows if row["strategy"] == mode
        )
        axis.plot([p[0] for p in pairs], [p[1] for p in pairs], **STYLES[mode])
    axis.set_xscale("log")
    axis.set_xticks(x_values)
    axis.set_xticklabels([f"{value:g}" for value in x_values])
    axis.xaxis.set_minor_locator(ticker.NullLocator())
    axis.set_xlim(min(x_values) * 0.85, max(x_values) * 1.15)
    axis.set_ylim(0, 102)
    axis.set_xlabel("到达率（请求/秒，对数刻度）")
    axis.set_ylabel("按时完成率（%）")
    axis.set_title("到达率与按时完成率（H1，300 请求，seed=42）", pad=12)
    axis.legend(loc="lower left", frameon=True, framealpha=0.95)
    add_grid(axis)
    fig.text(0.01, 0.005, "将请求到达时刻按比例缩放，deadline 同步平移，保持每个任务的允许时长。",
             fontsize=8.5, color="#64748b")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIG_DIR / "fig1_arrival_rate.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_nodes():
    rows = read_rows("exp2_nodes.csv")
    x_values = sorted({int(row["node_count"]) for row in rows})
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.6, 4.5), sharex=True,
                                      constrained_layout=True)
    for mode in MODES:
        latency = sorted(
            (int(row["node_count"]), as_float(row["avg_service_latency_s"]))
            for row in rows if row["strategy"] == mode and row["avg_service_latency_s"] != ""
        )
        rate = sorted(
            (int(row["node_count"]), as_float(row["success_rate_pct"]))
            for row in rows if row["strategy"] == mode
        )
        left.plot([p[0] for p in latency], [p[1] for p in latency], **STYLES[mode])
        right.plot([p[0] for p in rate], [p[1] for p in rate], **STYLES[mode])
    left.set_ylabel("成功任务平均服务时延（秒）")
    left.set_xlabel("节点数（个）")
    left.set_ylim(14, 20.8)
    left.set_xticks(x_values)
    add_grid(left)
    right.set_ylabel("按时完成率（%）")
    right.set_xlabel("节点数（个）")
    right.set_ylim(0, 100)
    right.set_xticks(x_values)
    add_grid(right)
    handles, labels = left.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.13),
               frameon=True, framealpha=0.95, fontsize=9)
    fig.suptitle("节点数、平均服务时延与按时完成率（H5，500 请求，seed=42）", y=1.21,
                 fontsize=12)
    fig.text(0.01, -0.04, "保留注册顺序中的前 K 个节点，全部请求保持不变；平均时延只统计按时成功任务。",
             fontsize=8.5, color="#64748b")
    fig.savefig(FIG_DIR / "fig2_node_count.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_faults():
    rows = read_rows("exp3_faults.csv")
    x_values = sorted({as_float(row["fault_ratio_pct"]) for row in rows})
    fig, axis = plt.subplots(figsize=(8.4, 4.9))
    for mode in MODES:
        pairs = sorted(
            (as_float(row["fault_ratio_pct"]), as_float(row["success_rate_pct"]))
            for row in rows if row["strategy"] == mode
        )
        axis.plot([p[0] for p in pairs], [p[1] for p in pairs], **STYLES[mode])
    axis.set_xticks(x_values)
    axis.set_xlim(-1, 51)
    axis.set_ylim(55, 85)
    axis.set_xlabel("故障节点比例（%）")
    axis.set_ylabel("按时完成率（%）")
    axis.set_title("故障节点比例与按时完成率（H5，500 请求，seed=42）", pad=12)
    axis.legend(loc="lower left", frameon=True, framealpha=0.95)
    add_grid(axis)
    fig.text(0.01, 0.005, "故障节点在 t=5s 下线、t=35s 恢复；纵轴从 55% 开始，以突出比例间的差异。",
             fontsize=8.5, color="#64748b")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIG_DIR / "fig3_fault_ratio.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_cost():
    rows = {row["strategy"]: row for row in read_rows("exp4_cost.csv")}
    values = []
    for mode in MODES:
        value = as_float(rows[mode]["cost_per_success"])
        values.append(value)
    fig, axis = plt.subplots(figsize=(7.6, 4.8))
    bars = axis.bar(
        [STYLES[mode]["label"] for mode in MODES],
        [value if value is not None else 0 for value in values],
        color=[STYLES[mode]["color"] for mode in MODES],
        width=0.62,
    )
    for bar, value in zip(bars, values):
        if value is None:
            axis.text(bar.get_x() + bar.get_width() / 2, 0.1, "无可用数据",
                      ha="center", va="bottom", fontsize=10, color="#64748b")
        else:
            axis.text(bar.get_x() + bar.get_width() / 2, value + 0.08, f"{value:.3f}",
                      ha="center", va="bottom", fontsize=10, color="#1e3a5f")
    finite = [value for value in values if value is not None]
    axis.set_ylim(0, (max(finite) if finite else 1) * 1.22)
    axis.set_ylabel("单位成功任务成本（仿真单位）")
    axis.set_xlabel("策略")
    axis.set_title("策略与单位成功任务成本（H8，600 请求，seed=42）", pad=12)
    add_grid(axis)
    fig.text(0.01, 0.005, "单位成功任务成本 = 全部派发费用 ÷ 按时成功任务数；失败与重试也计费。",
             fontsize=8.5, color="#64748b")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIG_DIR / "fig4_strategy_cost.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plot_arrival()
    plot_nodes()
    plot_faults()
    plot_cost()
    print("saved figures under", FIG_DIR)


if __name__ == "__main__":
    main()
