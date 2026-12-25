"""由 summary.csv 和操作台路径日志生成全部实验图。"""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import MaxNLocator

ROOT = Path(__file__).resolve().parent
FONTS = {f.name for f in font_manager.fontManager.ttflist}
for font in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "PingFang SC", "Source Han Sans CN"):
    if font in FONTS:
        break
else:
    raise SystemExit("请安装一种中文字体，如 Noto Sans CJK SC")
INK, TEAL, GRID = "#18324B", "#007567", "#D5DFE5"
plt.rcParams.update({"font.family": font, "font.size": 11, "axes.unicode_minus": False,
                     "axes.labelcolor": INK, "text.color": INK, "ytick.color": INK,
                     "xtick.color": INK, "axes.edgecolor": "#99ADBA"})
MODES = ["random", "round_robin", "least_load", "custom"]
COLORS = ["#536789", "#B96513", "#805798", TEAL]
rows = list(csv.DictReader((ROOT / "summary.csv").open(encoding="utf8")))


def performance(axis, xlabel, ylabel, bounds):
    fig, ax = plt.subplots(figsize=(7.6, 3.35))
    fig.subplots_adjust(left=.116, right=.976, top=.817, bottom=.214)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", lw=.75, color=GRID)
    ax.set(xlabel=xlabel, ylabel=ylabel, ylim=bounds)
    ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
    for i, mode in enumerate(MODES):
        group = [r for r in rows if r["mode"] == mode and r["axis"] == axis]
        if axis == "cost":
            cost = group[0]["cost"]
            y = float(cost or 0)
            ax.bar(i, y, .55, color=COLORS[i], label=mode)
            ax.text(i, y+.14, f"{y:.2f}" if cost else "无可用数据", ha="center", weight="bold")
            ax.set_xticks(range(4), MODES)
        else:
            xs = [int(r["x"]) for r in group]
            ys = [(float(r["mean_s"] or "nan") if axis == "nodes" else 100 * float(r["rate"]))
                  for r in group]
            ax.plot(xs, ys, color=COLORS[i], marker=["o", "s", "^", "D"][i], markersize=5.7,
                    mfc="white" if i < 3 else TEAL, mew=1.35, lw=2.3 if i == 3 else 1.6,
                    ls=["--", "-.", ":", "-"][i], label=mode)
            ax.set_xticks(xs)
    ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(.48, 1.017),
              frameon=False, fontsize=10.5, columnspacing=1.65)
    fig.savefig(ROOT / f"{axis}.png", dpi=240)
    plt.close(fig)


def sequences():
    src = ROOT.parent / "student_tests/evidence/paths.jsonl"
    traces = [json.loads(line) for line in src.read_text(encoding="utf8").splitlines()]
    fig, axes = plt.subplots(1, 2, figsize=(8.3, 3.53))
    fig.subplots_adjust(left=.014, right=.987, top=.85, bottom=.035, wspace=.07)
    for ax, rec in zip(axes, traces[1:]):
        trace = rec["trace"]
        fault = rec["path"] == "failover"
        ax.set_title(("故障改派" if fault else "正常交付") + f'   /   费用 {trace[-1]["cost"]}',
                     fontsize=13, weight="bold", color=TEAL if fault else INK, pad=8)
        ax.set(xlim=(-.65, 3.28), ylim=(7.7, -.6))
        ax.axis("off")
        for i, name in enumerate(("请求方", "交换机", "A", "B")):
            ax.text(i, 0, name, ha="center", va="center", fontsize=11.5, weight="bold")
            ax.plot([i, i], [.42, 7.65], color="#B3C4CB", ls="--", lw=.9, zorder=0)
        def arrow(t, a, b, label, y, color=INK, old=False):
            ax.text(-.63, y, f"{t} s", va="center", color="#526B7B", fontsize=10)
            ax.annotate("", xy=(b, y), xytext=(a, y),
                        arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5,
                                        linestyle="--" if old else "-"))
            ax.text((a+b)/2, y-.13, label, ha="center", va="bottom", color=color, fontsize=10.5)
        for item in trace:
            e, acts = item["event"], item["actions"]
            t = e["time"]
            if e["type"] == "request":
                arrow(t, 0, 1, "请求 T1", 1.28)
            if e["type"] == "offline":
                arrow(t, 2, 1, "下线", 3.24, "#A84127")
            if e["type"] == "done":
                arrow(t, 2 if e["agent"] == "A" else 3, 1,
                      "有效回执" if acts else "旧回执丢弃", 5.26 if t == 5 else 6.26,
                      TEAL if acts else "#A84127", not acts)
            for op, k, *args in acts:
                if op == "start":
                    arrow(t, 1, 2 if args[0] == "A" else 3, "派发" if t == 1 else "改派",
                          2.26 if t == 1 else 4.23, TEAL)
                if op == "result":
                    arrow(t, 1, 0, "交付", 7.3 if fault else 6.26, TEAL)
    fig.savefig(ROOT / "paths.png", dpi=240)
    plt.close(fig)


if __name__ == "__main__":
    performance("rate", "到达率（请求/秒）", "按时完成率（%）", (87, 101))
    performance("nodes", "节点数（个）", "成功任务平均时延（秒）", (0, 16.5))
    performance("offline", "故障节点比例（%）", "按时完成率（%）", (79, 101.5))
    performance("cost", "调度策略", "单位成功成本（费用单位/个）", (0, 8))
    sequences()
