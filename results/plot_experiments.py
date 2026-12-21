"""T11 四张对照图：读取 results/raw/exp*.json 生成 results/figures/*.png。

用法（在项目根目录，先运行 results/run_experiments.py）：
    python results/plot_experiments.py
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
FIG = ROOT / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

STRATEGIES = ("static", "random", "round_robin", "least_load", "custom")
LABELS = {
    "static": "static",
    "random": "random",
    "round_robin": "round_robin",
    "least_load": "least_load",
    "custom": "custom（参考）",
}
STYLE = {
    "static": dict(color="#64748b", marker="o", linestyle="-", linewidth=1.6),
    "random": dict(color="#2563eb", marker="s", linestyle="-", linewidth=1.6),
    "round_robin": dict(color="#16a34a", marker="^", linestyle="-", linewidth=1.6),
    "least_load": dict(color="#9333ea", marker="D", linestyle="-", linewidth=1.6),
    "custom": dict(color="#dc2626", marker="*", linestyle="--", linewidth=2.0, markersize=9),
}

available = {f.name for f in font_manager.fontManager.ttflist}
for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei"):
    if name in available:
        plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 120


def load(name):
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def save(fig, name):
    out = FIG / name
    fig.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")


def style_axis(ax, xlabel, ylabel, title):
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(loc="best", fontsize=8)


def fig1_arrival():
    data = load("exp1_arrival_rate.json")
    xs = [p["realized_rate"] for p in data["points"]]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for mode in STRATEGIES:
        ys = [p["summary"][mode]["on_time_rate"] * 100 for p in data["points"]]
        ax.plot(xs, ys, label=LABELS[mode], **STYLE[mode])
    style_axis(ax, "到达率（请求/秒）", "按时完成率（%）",
               "图1 到达率与按时完成率（10 节点，100 请求，3 个种子均值）")
    ax.set_ylim(min(80, min(ax.get_ylim()[0], 90)), 101)
    save(fig, "fig1_arrival_rate.png")


def fig2_nodes():
    data = load("exp2_nodes.json")
    xs = [p["node_count"] for p in data["points"]]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.2, 6.4), sharex=True)
    for mode in STRATEGIES:
        delay = [p["summary"][mode]["avg_service_delay"] for p in data["points"]]
        rate = [p["summary"][mode]["success_rate"] * 100 for p in data["points"]]
        ax1.plot(xs, delay, label=LABELS[mode], **STYLE[mode])
        ax2.plot(xs, rate, label=LABELS[mode], **STYLE[mode])
    style_axis(ax1, "", "平均服务时延（秒）",
               "图2 节点数与平均服务时延、成功率（300 请求，到达率 1.5 请求/秒，3 个种子均值）")
    ax1.set_ylabel("平均服务时延（秒，仅成功任务）")
    ax2.set_xlabel("节点数（个）")
    ax2.set_ylabel("成功率（%）")
    ax2.grid(True, linestyle=":", alpha=0.5)
    ax2.legend(loc="best", fontsize=8)
    ax2.set_ylim(0, 105)
    fig.tight_layout()
    save(fig, "fig2_nodes_delay.png")


def fig3_failure():
    data = load("exp3_failure_ratio.json")
    xs = [p["ratio"] * 100 for p in data["points"]]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for mode in STRATEGIES:
        ys = [p["summary"][mode]["on_time_rate"] * 100 for p in data["points"]]
        ax.plot(xs, ys, label=LABELS[mode], **STYLE[mode])
    style_axis(ax, "故障节点比例（%）", "完成率（%）",
               "图3 故障节点比例与完成率（10 节点，300 请求，到达率 4.0 请求/秒，3 个种子均值）")
    ax.set_xticks(xs)
    ax.set_ylim(min(60, min(ax.get_ylim()[0], 70)), 101)
    save(fig, "fig3_failure_ratio.png")


def fig4_cost():
    data = load("exp4_strategy_cost.json")
    summary = data["summary"]
    names = list(STRATEGIES)
    values = [summary[m]["cost_per_success"] for m in names]
    colors = [STYLE[m]["color"] for m in names]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    bars = ax.bar([LABELS[m] for m in names], [v if v is not None else 0 for v in values],
                  color=colors, width=0.62, alpha=0.88)
    for bar, v in zip(bars, values):
        text = "无可用数据" if v is None else f"{v:.2f}"
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.08, text,
                ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("策略名称")
    ax.set_ylabel("单位成功任务成本（费用 / 按时成功任务数）")
    ax.set_title("图4 各策略的单位成功任务成本（8 类场景 × 3 个种子，等权均值）")
    ax.grid(True, axis="y", linestyle=":", alpha=0.5)
    ax.set_ylim(0, max(v for v in values if v is not None) * 1.2)
    save(fig, "fig4_strategy_cost.png")


def main():
    fig1_arrival()
    fig2_nodes()
    fig3_failure()
    fig4_cost()


if __name__ == "__main__":
    sys.exit(main())
