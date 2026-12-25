"""从汇总表和操作台回放生成报告插图。"""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parent
FONTS = {f.name for f in font_manager.fontManager.ttflist}
font = next(f for f in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC",
                        "WenQuanYi Zen Hei", "DejaVu Sans") if f in FONTS)
plt.rcParams.update({"font.family": font, "font.size": 11, "axes.unicode_minus": False,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#94a4b3", "text.color": "#172f47",
                     "axes.labelcolor": "#172f47", "xtick.color": "#334960",
                     "ytick.color": "#334960"})
STYLES = {"random": ("#577DA6", "o", "--"), "round_robin": ("#BD5924", "s", "-."),
          "least_load": ("#705395", "^", ":"), "custom": ("#00766C", "D", "-")}
with (ROOT / "summary.csv").open(encoding="utf-8") as f:
    rows = list(csv.DictReader(f))


def chart(axis, xlabel, ylabel, limits):
    fig, ax = plt.subplots(figsize=(8.3, 3.75), layout="constrained")
    ax.grid(axis="y", color="#dee6ed", linewidth=.8)
    ax.set_axisbelow(True)
    for i, (mode, (color, marker, line)) in enumerate(STYLES.items()):
        if axis == "cost":
            row = next(r for r in rows if r["axis"] == "failure" and float(r["x"]) == 25
                       and r["mode"] == mode)
            value = float(row["unit_cost"] or 0)
            ax.bar(i, value, color=color, width=.56, label=mode)
            ax.text(i, value+.12, f"{value:.3f}" if row["unit_cost"] else "无可用数据",
                    ha="center", color=color, weight="bold")
            ax.set_xticks(range(4), STYLES.keys())
        else:
            group = [r for r in rows if r["axis"] == axis and r["mode"] == mode]
            x = [float(r["x"]) for r in group]
            y = [float(r["mean_s" if axis == "nodes" else "rate_pct"] or "nan") for r in group]
            ax.plot(x, y, label=mode, color=color, marker=marker, ls=line, ms=7-i*.45,
                    mfc=color if i == 3 else "white", lw=2.5 if i == 3 else 1.7)
            ax.set_xticks(x, [f"{v:g}" for v in x])
    ax.set(xlabel=xlabel, ylabel=ylabel, ylim=limits)
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1), ncol=4, frameon=False,
              handletextpad=.5, columnspacing=1.4)
    fig.savefig(ROOT / f"{axis}.png", dpi=260)
    plt.close(fig)


def sequences():
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.75), layout="constrained")
    for ax, name, title in zip(axes, ["normal", "failover"], ["正常接续", "故障改路"]):
        path = ROOT.parent / "student_tests" / "logs" / (name+".jsonl")
        log = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        ax.axis("off")
        ax.set(xlim=(-.7, 3.4), ylim=(-.5, 7.7))
        ax.text(1.4, 7.2, title + f'   /   {log[-1]["cost"]} 点', ha="center", weight="bold", fontsize=14)
        lane = {"请求方": 0, "Switch": 1, "A": 2, "B": 3}
        for label, x in lane.items():
            ax.plot([x, x], [-.3, 6], color="#cdd7df", ls="--")
            ax.text(x, 6.35, label, ha="center", weight="bold")
        y = 5.5

        def arrow(t, src, dst, text, bad=False):
            nonlocal y
            color = "#b74723" if bad else "#00766C"
            ax.text(-.32, y, str(t)+"s", ha="right", va="center", fontsize=10)
            ax.annotate("", xy=(lane[dst], y), xytext=(lane[src], y),
                        arrowprops=dict(arrowstyle="->", color=color, lw=1.7))
            ax.text((lane[src]+lane[dst])/2, y+.07, text, ha="center", color=color, fontsize=10)
            y -= 1.03

        for row in log:
            e = row["event"]
            t = e["time"]
            if e["type"] == "request":
                arrow(t, "请求方", "Switch", "请求 T1")
            elif e["type"] == "offline":
                arrow(t, e["id"], "Switch", "下线", True)
            elif e["type"] == "done":
                valid = bool(row["actions"])
                arrow(t, e["agent"], "Switch", "回执" if valid else "旧回执丢弃", not valid)
            for act in row["actions"]:
                if act[0] == "start":
                    arrow(t, "Switch", act[2], "派发 T1")
                elif act[0] == "result":
                    arrow(t, "Switch", "请求方", "交付 T1")
    fig.savefig(ROOT / "sequence.png", dpi=250)
    plt.close(fig)


if __name__ == "__main__":
    chart("arrival", "到达率（请求/秒）", "按时完成率（%）", (80, 102))
    chart("nodes", "节点数（个）", "成功任务平均服务时延（秒）", (0, 14))
    chart("failure", "故障节点比例（%）", "按时完成率（%）", (40, 103))
    chart("cost", "调度策略", "单位成功任务成本（点/项）", (0, 7.4))
    sequences()
