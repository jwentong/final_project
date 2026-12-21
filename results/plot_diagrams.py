"""生成报告 2.x 节所需的三张示意图：系统架构图、成功接续时序图、故障恢复时序图。

用法（在项目根目录）：
    python results/plot_diagrams.py
输出：results/figures/figA_architecture.png、figB_success_sequence.png、figC_fault_sequence.png
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

available = {f.name for f in font_manager.fontManager.ttflist}
for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC"):
    if name in available:
        plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 120

INK = "#1F2A44"
INDIGO = "#4F46E5"
AMBER = "#D97706"
GREEN = "#059669"
RED = "#DC2626"
SLATE = "#64748B"


def box(ax, x, y, w, h, title, lines=(), fc="#FFFFFF", ec=INK, title_color=INK, lw=1.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                linewidth=lw, edgecolor=ec, facecolor=fc, zorder=2))
    ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=11.5,
            fontweight="bold", color=title_color, zorder=3)
    for i, line in enumerate(lines):
        ax.text(x + w / 2, y + h - 0.38 - i * 0.21, line, ha="center", va="top", fontsize=8.8,
                color=INK if title_color != "#FFFFFF" else "#E2E8F0", zorder=3)


def arrow(ax, p1, p2, label="", color=INDIGO, style="-|>", ls="-", fs=8.5, offset=(0, 0.09)):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=12, linewidth=1.5,
                                 color=color, linestyle=ls, shrinkA=2, shrinkB=2, zorder=1))
    if label:
        mx, my = (p1[0] + p2[0]) / 2 + offset[0], (p1[1] + p2[1]) / 2 + offset[1]
        ax.text(mx, my, label, ha="center", va="bottom", fontsize=fs, color=color, zorder=4)


def fig_architecture():
    fig, ax = plt.subplots(figsize=(11.5, 6.2))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    box(ax, 0.3, 3.7, 2.5, 1.9, "请求方 / 操作台",
        ["发起 request / cancel", "discover 查询", "设置节点上下线", "查看拓扑、队列与结果"], fc="#EEF2FF", ec=INDIGO, title_color=INDIGO)
    box(ax, 3.9, 3.3, 3.7, 2.7, "AgentSwitch（student.py）",
        ["纯状态机：step(event) → 动作列表", "注册表 · 等待队列 · 活动会话 · 已完成集合",
         "选路：static / random / round_robin /", "least_load / custom 综合评分",
         "并发位占用与释放 · 故障改路 · 截止时间"], fc="#0F172A", ec="#0F172A", title_color="#FFFFFF")
    box(ax, 8.7, 3.3, 2.5, 2.7, "模拟服务节点",
        ["节点 A：math，cap 1", "delay 2，cost 3", "节点 B：math+code，cap 2",
         "delay 4，cost 2", "…… 任意数量节点"], fc="#ECFDF5", ec=GREEN, title_color=GREEN)

    box(ax, 0.3, 0.4, 5.0, 2.3, "评测进程与仿真器（教师提供）",
        ["worker.py：逐行收发 JSON 事件 / 动作", "仿真器：独立维护节点、运行中任务、负载、",
         "已完成集合、超时与计费；校验每个动作合法性", "事件优先级：tick(-1) → done(0) → 其他(1)"],
        fc="#FFF7ED", ec=AMBER, title_color=AMBER)
    box(ax, 5.9, 0.4, 5.3, 2.3, "本地操作台（frontend/）",
        ["server.py 持有同一个 Switch 实例，事件驱动", "界面只读 snapshot() 与真实事件日志",
         "拓扑与动态路径 · 负载条 · 等待队列 · 结果", "轨迹回放：教师 simulator 录制的事件序列"],
        fc="#F8FAFC", ec=SLATE, title_color=SLATE)

    arrow(ax, (2.8, 4.95), (3.9, 4.95), "request / cancel / discover / 上下线", offset=(0, 0.1))
    arrow(ax, (3.9, 4.25), (2.8, 4.25), "start / result / found", color=AMBER, offset=(0, -0.28))
    arrow(ax, (7.6, 4.95), (8.7, 4.95), "start（占用并发位，立即计费）", color=INDIGO)
    arrow(ax, (8.7, 4.15), (7.6, 4.15), "done 回执（id, agent）", color=GREEN, offset=(0, -0.28))
    arrow(ax, (5.0, 3.3), (4.6, 2.7), "每步事件 / 动作", color=AMBER, offset=(-0.5, 0.08))
    arrow(ax, (3.0, 2.7), (3.2, 3.3), "仿真器校验与投递", color=AMBER, ls="--", offset=(0.9, -0.2))
    arrow(ax, (8.5, 2.7), (8.0, 3.3), "同一实例 · snapshot / 日志", color=SLATE, ls="--", offset=(0.9, -0.2))

    fig.tight_layout()
    out = FIG / "figA_architecture.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out)


def seq_diagram(filename, title, actors, steps, actor_colors):
    """actors: [(name, x)]; steps: [(time_label, from_idx, to_idx, text, color, dashed)]"""
    fig, ax = plt.subplots(figsize=(10.5, 0.85 * len(steps) + 2.2))
    n = len(steps)
    top = n * 1.0 + 1.1
    bottom = 0.35
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0, top + 0.9)
    ax.axis("off")
    ax.text(5.25, top + 0.55, title, ha="center", va="center", fontsize=12.5, fontweight="bold", color=INK)

    for name, x, color in zip(actors, [a[1] for a in actors], actor_colors):
        ax.add_patch(FancyBboxPatch((x - 1.05, top - 0.12), 2.1, 0.42,
                                    boxstyle="round,pad=0.02,rounding_size=0.08",
                                    facecolor=color, edgecolor=color, zorder=3))
        ax.text(x, top + 0.09, name, ha="center", va="center", fontsize=10, color="#FFFFFF",
                fontweight="bold", zorder=4)
        ax.plot([x, x], [bottom, top - 0.12], color="#94A3B8", linewidth=1.0, linestyle=(0, (4, 3)), zorder=0)

    for i, (tlabel, a, b, text, color, dashed) in enumerate(steps):
        y = top - 0.55 - i * 0.82
        xa, xb = actors[a][1], actors[b][1]
        ls = (0, (5, 3)) if dashed else "-"
        ax.add_patch(FancyArrowPatch((xa, y), (xb, y), arrowstyle="-|>", mutation_scale=12,
                                     linewidth=1.6, color=color, linestyle=ls,
                                     shrinkA=4, shrinkB=4, zorder=2))
        ax.text(0.25, y, tlabel, ha="left", va="center", fontsize=9, color=SLATE)
        ax.text((xa + xb) / 2, y + 0.09, text, ha="center", va="bottom", fontsize=9, color=color)
    fig.tight_layout()
    out = FIG / filename
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out)


def fig_success():
    actors = [("请求方", 1.25), ("Switch", 4.1), ("节点 A", 7.0), ("节点 B", 9.4)]
    steps = [
        ("t = 0", 0, 1, "register A（math, cap 1, delay 2, cost 3）", INDIGO, False),
        ("t = 0", 0, 1, "register B（math, cap 1, delay 5, cost 2）", INDIGO, False),
        ("t = 1", 0, 1, "request T1（skill=math, deadline=10）", INDIGO, False),
        ("t = 1", 1, 2, "start T1（占用 A 的并发位，立即计费 3）", AMBER, False),
        ("t = 3", 2, 1, "done T1 @A（回执与当前执行者一致）", GREEN, False),
        ("t = 3", 1, 0, "result T1（交付一次，释放 A）", GREEN, False),
        ("t = 3", 1, 1, "snapshot：online [A,B]，waiting []，active {}", SLATE, True),
    ]
    seq_diagram("figB_success_sequence.png", "成功接续时序：注册 → 派发 → 回执 → 唯一交付",
                actors, steps, [INDIGO, INK, GREEN, GREEN])


def fig_fault():
    actors = [("请求方", 1.25), ("Switch", 4.1), ("节点 A", 7.0), ("节点 B", 9.4)]
    steps = [
        ("t = 1", 0, 1, "request T1（skill=math, deadline=10）", INDIGO, False),
        ("t = 1", 1, 2, "start T1（归属 A，计费 A.cost）", AMBER, False),
        ("t = 3", 0, 1, "offline A（清除归属，T1 回到等待队列）", RED, False),
        ("t = 3", 1, 3, "start T1（改派 B，再次计费 B.cost）", AMBER, False),
        ("t = 5", 2, 1, "done T1 @A（旧回执：当前执行者是 B，忽略，返回 []）", SLATE, True),
        ("t = 7", 3, 1, "done T1 @B（有效回执）", GREEN, False),
        ("t = 7", 1, 0, "result T1（交付一次，释放 B）", GREEN, False),
    ]
    seq_diagram("figC_fault_sequence.png", "故障恢复时序：下线改路 → 旧回执失效 → 新回执唯一交付",
                actors, steps, [INDIGO, INK, RED, GREEN])


def main():
    fig_architecture()
    fig_success()
    fig_fault()


if __name__ == "__main__":
    main()
