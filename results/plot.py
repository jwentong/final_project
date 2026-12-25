"""从 summary.csv 生成报告图。需 matplotlib 和中文字体。"""
import csv
import math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

root = Path(__file__).resolve().parent
fonts = {f.name for f in font_manager.fontManager.ttflist}
font = next((name for name in ("Microsoft YaHei", "SimHei", "PingFang SC",
             "Noto Sans CJK SC", "Source Han Sans SC") if name in fonts), None)
if font is None:
    raise SystemExit("请先安装中文字体，如 Noto Sans CJK SC")
plt.rcParams.update({"font.family":font, "font.size":11, "axes.spines.top":False,
                     "axes.spines.right":False, "axes.edgecolor":"#a7b6c1",
                     "axes.labelcolor":"#20354c","text.color":"#20354c",
                     "xtick.color":"#384961","ytick.color":"#384961"})
with (root/"summary.csv").open(encoding="utf8") as f:
    rows = list(csv.DictReader(f))
modes = ["random", "round_robin", "least_load", "custom"]
colors = ["#506cb3","#cf7918","#8759a0","#00806c"]


def canvas():
    fig, ax = plt.subplots(figsize=(8.3, 3.55), layout="constrained")
    ax.grid(axis="y", color="#dae4e9", linewidth=.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=6)
    return fig, ax


for axis, xlab in [("rate","到达率（请求/秒）"),("nodes","在线节点数（个）"),
                   ("failure","故障节点比例（%）")]:
    fig, ax = canvas()
    for i, mode in enumerate(modes):
        sub = [r for r in rows if r["axis"]==axis and r["mode"]==mode]
        x = [int(r["x"]) for r in sub]
        y = [(float(r["mean_seconds"] or "nan") if axis=="nodes" else float(r["rate"])*100)
             for r in sub]
        ax.plot(x, y, label=mode, color=colors[i], marker="os^D"[i],
                markersize=[9,7,6,5][i], markerfacecolor="white" if i<3 else colors[i],
                linestyle=["--",":","-.","-"][i], linewidth=2 if i==3 else 1.5)
    ax.set_xticks(x)
    ax.set_xlabel(xlab)
    ax.set_ylabel("成功任务平均时延（秒）" if axis=="nodes" else "按时完成率（%）")
    ax.legend(loc="lower center", bbox_to_anchor=(.5,1), ncol=4, frameon=False)
    fig.savefig(root/f"{axis}.png", dpi=240)
    plt.close(fig)

fig, ax = canvas()
sub = [r for r in rows if r["point"]=="failure-60"]
values = [float(r["cost"] or "nan") for r in sub]
useful = [int(r["useful_paid"])/int(r["success"]) if int(r["success"]) else math.nan for r in sub]
loss = [v-u for v,u in zip(values,useful)]
ax.bar(modes, useful, width=.54, color="#305882", label="成功任务末次执行")
bars = ax.bar(modes, loss, width=.54, bottom=useful, color="#dc8825", hatch="//",
              edgecolor="#a25408", linewidth=.5, label="中断及失败尝试")
ax.bar_label(bars, labels=[f"{v:.3f}" if math.isfinite(v) else "无数据" for v in values], padding=4)
ax.legend(loc="lower center", bbox_to_anchor=(.5,1), ncol=2, frameon=False)
ax.set_ylim(0, max([v for v in values if math.isfinite(v)] or [1])*1.16)
ax.set_ylabel("单位成功成本（费用单位/项）")
ax.set_xlabel("调度策略")
fig.savefig(root/"cost.png", dpi=240)
