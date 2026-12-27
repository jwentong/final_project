"""生成报告需要的系统结构图与成功/故障时序图。

运行：
    python report/make_diagrams.py

需要 matplotlib。生成图片位于 report/figures/。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

REPORT_DIR = Path(__file__).resolve().parent
FIG_DIR = REPORT_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

BLUE = "#2563eb"
GREEN = "#059669"
GRAY = "#64748b"
LIGHT_GRAY = "#94a3b8"
INK = "#0f2742"


def rounded_box(ax, x, y, w, h, facecolor, edgecolor, title=None, lines=None,
                title_size=11, line_size=9, title_color=INK, line_color="#475569",
                dashed=False, alpha=1.0):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.008,rounding_size=0.016",
        linewidth=1.2, edgecolor=edgecolor, facecolor=facecolor, alpha=alpha,
        linestyle="--" if dashed else "-", zorder=1,
    )
    ax.add_patch(patch)
    text_y = y + h - 0.06 if title else y + h / 2
    if title:
        ax.text(x + w / 2, y + h - 0.045, title, ha="center", va="top",
                fontsize=title_size, color=title_color, weight="bold", zorder=3)
    if lines:
        ax.text(x + w / 2, y + h / 2 - (0.025 if title else 0), lines,
                ha="center", va="center", fontsize=line_size, color=line_color,
                linespacing=1.45, zorder=3)


def arrow(ax, start, end, color=BLUE, linestyle="-", lw=1.6, alpha=1.0, zorder=2):
    patch = FancyArrowPatch(
        start, end, arrowstyle="-|>", mutation_scale=13,
        linewidth=lw, color=color, linestyle=linestyle, alpha=alpha, zorder=zorder,
    )
    ax.add_patch(patch)


def draw_architecture():
    fig, ax = plt.subplots(figsize=(12.2, 6.8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.975, "AgentSwitch 系统结构与事件—动作关系", ha="center", va="top",
            fontsize=17, color=INK, weight="bold")

    rounded_box(ax, 0.02, 0.20, 0.19, 0.58, "#e0f2fe", "#38bdf8",
                "请求方 / 操作台",
                "request / discover / cancel\n\nsnapshot\nonline · waiting · active\n\n事件日志与结果展示",
                title_size=12, line_size=9.5)
    rounded_box(ax, 0.255, 0.10, 0.43, 0.73, "#eff6ff", BLUE,
                "AgentSwitch 应用层交换机",
                None, title_size=14)
    rounded_box(ax, 0.275, 0.56, 0.18, 0.16, "#ffffff", "#93c5fd",
                "注册表 / 能力索引",
                "id · skills · capacity\ndelay · cost", title_size=10, line_size=8.5)
    rounded_box(ax, 0.48, 0.56, 0.18, 0.16, "#ffffff", "#93c5fd",
                "等待队列",
                "FIFO；跳过前驱未完成\nseq 保留", title_size=10, line_size=8.5)
    rounded_box(ax, 0.275, 0.33, 0.385, 0.15, "#ffffff", "#93c5fd",
                "活动会话与并发位",
                "active: task → node；busy < capacity；节点下线时任务回到等待队列",
                title_size=10, line_size=8.3)
    rounded_box(ax, 0.275, 0.15, 0.18, 0.13, "#ffffff", "#93c5fd",
                "调度器 / 策略",
                "static · random · round_robin\nleast_load · custom", title_size=9.5, line_size=8.0)
    rounded_box(ax, 0.48, 0.15, 0.18, 0.13, "#ffffff", "#93c5fd",
                "状态维护",
                "seen · completed\n历史利用率 · 轮询游标", title_size=9.5, line_size=8.2)

    rounded_box(ax, 0.735, 0.15, 0.235, 0.65, "#ecfdf5", GREEN,
                "仿真器 / 节点池", None, title_size=14)
    rounded_box(ax, 0.755, 0.56, 0.195, 0.15, "#ffffff", "#6ee7b7",
                "节点 A / B / C / D",
                "技能 · 容量 · 延时 · 费用\nstart 立即计费", title_size=9.5, line_size=8.3)
    rounded_box(ax, 0.755, 0.35, 0.195, 0.13, "#ffffff", "#6ee7b7",
                "事件时钟",
                "注册 / 完成 / 超时\n同刻：超时 → 完成 → 其他", title_size=9.5, line_size=8.2)
    rounded_box(ax, 0.755, 0.18, 0.195, 0.12, "#ffffff", "#6ee7b7",
                "独立记录",
                "费用 · 时延 · Jain 公平性", title_size=9.5, line_size=8.2)

    # 请求方 <-> 交换机
    arrow(ax, (0.215, 0.62), (0.255, 0.62), BLUE)
    arrow(ax, (0.255, 0.46), (0.215, 0.46), GREEN)
    ax.text(0.235, 0.655, "输入事件", ha="center", va="bottom", fontsize=9, color=BLUE)
    ax.text(0.235, 0.425, "step() 动作列表\n+ snapshot", ha="center", va="top",
            fontsize=8.5, color=GREEN, linespacing=1.3)

    # 交换机 <-> 仿真器/节点
    arrow(ax, (0.69, 0.62), (0.735, 0.62), GREEN)
    arrow(ax, (0.735, 0.46), (0.69, 0.46), BLUE)
    ax.text(0.712, 0.655, "start / result\n/ expire", ha="center", va="bottom",
            fontsize=8.5, color=GREEN, linespacing=1.3)
    ax.text(0.712, 0.425, "register / offline\n/ done / tick", ha="center", va="top",
            fontsize=8.5, color=BLUE, linespacing=1.3)

    ax.text(0.5, 0.055,
            "仿真器负责时钟、节点执行与独立计费；交换机在应用层决定“谁来执行、何时执行、失败后怎么办”。",
            ha="center", va="center", fontsize=9.5, color="#475569")
    ax.text(0.5, 0.022,
            "消息通道只运送事件与动作；选路、排队、并发位占用/释放和故障恢复由交换机维护。",
            ha="center", va="center", fontsize=8.5, color="#64748b")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "architecture.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def actor_box(ax, x, label):
    rounded_box(ax, x - 0.075, 0.90, 0.15, 0.07, "#eff6ff", BLUE, label,
                None, title_size=9.5, title_color=INK)
    ax.plot([x, x], [0.90, 0.10], linestyle=(0, (4, 4)), color=LIGHT_GRAY,
            linewidth=1.0, zorder=0)


def seq_arrow(ax, x1, x2, y, label, color, linestyle="-", label_above=True,
              alpha=1.0, fontsize=9.0):
    arrow(ax, (x1, y), (x2, y), color, linestyle=linestyle, alpha=alpha, lw=1.5)
    if label_above:
        ax.text((x1 + x2) / 2, y + 0.013, label, ha="center", va="bottom",
                fontsize=fontsize, color=color, alpha=alpha,
                bbox=dict(boxstyle="round,pad=0.18", facecolor="white",
                          edgecolor="none", alpha=0.88))
    else:
        ax.text((x1 + x2) / 2, y - 0.013, label, ha="center", va="top",
                fontsize=fontsize, color=color, alpha=alpha,
                bbox=dict(boxstyle="round,pad=0.18", facecolor="white",
                          edgecolor="none", alpha=0.88))


def draw_success_sequence():
    fig, ax = plt.subplots(figsize=(12.2, 7.8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    actor_box(ax, 0.10, "请求方 / 操作台")
    actor_box(ax, 0.38, "AgentSwitch")
    actor_box(ax, 0.68, "节点 A（仿真器）")
    actor_box(ax, 0.90, "节点 B（仿真器）")

    ax.text(0.012, 0.845, "t=0", fontsize=9, color=GRAY)
    seq_arrow(ax, 0.68, 0.38, 0.83, "register A (math, cap=1)", BLUE)
    seq_arrow(ax, 0.90, 0.38, 0.77, "register B (math, cap=1)", BLUE)
    seq_arrow(ax, 0.10, 0.38, 0.69, "discover skill=math", BLUE)
    seq_arrow(ax, 0.38, 0.10, 0.63, "found [A, B]（动作）", GREEN)
    seq_arrow(ax, 0.10, 0.38, 0.55, "request T1 (math, deadline=20)", BLUE)
    seq_arrow(ax, 0.38, 0.68, 0.48, "start T1 → A（动作）", GREEN)
    ax.text(0.012, 0.38, "t=2", fontsize=9, color=GRAY)
    seq_arrow(ax, 0.68, 0.38, 0.40, "done T1, agent=A", BLUE)
    seq_arrow(ax, 0.38, 0.10, 0.33, "result T1（动作）", GREEN)

    ax.text(0.56, 0.255,
            "状态变化：active={T1:A} → 回执匹配 → completed={T1}；\nA 的并发位归还，结果只交付一次。",
            ha="center", va="center", fontsize=9.2, color="#475569",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#f8fafc", edgecolor="#cbd5e1"),
            linespacing=1.35)
    ax.text(0.5, 0.09,
            "蓝色箭头为输入事件，绿色箭头为 Switch.step() 返回的动作；动作由仿真器执行。",
            ha="center", va="center", fontsize=9, color=GRAY)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "success_sequence.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def draw_failure_sequence():
    fig, ax = plt.subplots(figsize=(12.2, 7.8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    actor_box(ax, 0.10, "请求方 / 操作台")
    actor_box(ax, 0.38, "AgentSwitch")
    actor_box(ax, 0.68, "节点 A（仿真器）")
    actor_box(ax, 0.90, "节点 B（仿真器）")
    ax.text(0.5, 0.875, "初始：A、B 已注册，均为 math，capacity=1；T1 未指定 target。",
            ha="center", va="center", fontsize=9, color="#475569")

    ax.text(0.012, 0.79, "t=0", fontsize=9, color=GRAY)
    seq_arrow(ax, 0.10, 0.38, 0.78, "request T1 (math, deadline=20)", BLUE)
    seq_arrow(ax, 0.38, 0.68, 0.71, "start T1 → A（动作）", GREEN)
    ax.text(0.012, 0.585, "t=1", fontsize=9, color=GRAY)
    seq_arrow(ax, 0.68, 0.38, 0.59, "offline A", BLUE)
    seq_arrow(ax, 0.38, 0.90, 0.52, "重新排队；start T1 → B（动作）", GREEN)
    ax.text(0.012, 0.40, "t=2", fontsize=9, color=GRAY)
    seq_arrow(ax, 0.68, 0.38, 0.40, "done T1, agent=A（旧回执）", LIGHT_GRAY, linestyle="--")
    ax.text(0.74, 0.345, "执行者不匹配：忽略", ha="left", va="center", fontsize=8.8,
            color=GRAY, bbox=dict(boxstyle="round,pad=0.25", facecolor="#f8fafc", edgecolor="#cbd5e1"))
    ax.text(0.012, 0.275, "t=3", fontsize=9, color=GRAY)
    seq_arrow(ax, 0.90, 0.38, 0.27, "done T1, agent=B", BLUE)
    seq_arrow(ax, 0.38, 0.10, 0.20, "result T1（动作）", GREEN)

    ax.text(0.56, 0.115,
            "最终 snapshot：online=[B]，waiting=[]，active={}；\n两次 start 的费用都计费；结果仅交付一次。",
            ha="center", va="center", fontsize=9.2, color="#475569",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#f8fafc", edgecolor="#cbd5e1"),
            linespacing=1.35)
    ax.text(0.5, 0.025,
            "故障时旧执行者失效；只有当前 agent 的 done 才能产生 result。",
            ha="center", va="center", fontsize=9, color=GRAY)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "failure_sequence.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    draw_architecture()
    draw_success_sequence()
    draw_failure_sequence()
    print("saved diagrams under", FIG_DIR)
