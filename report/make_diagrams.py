"""生成实验报告中的架构图与两张时序图（按 16 cm 版心宽度设计，220 dpi）。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).resolve().parent / "assets"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
})

BLUE = "#2f54eb"
NAVY = "#1f2d4d"
GREEN = "#1f8a5b"
RED = "#c0392b"
GREY = "#44506a"
FILL_BLUE = "#eef3ff"
FILL_GREEN = "#eaf8f1"
FILL_GREY = "#f4f6fa"
FILL_WARM = "#fff6e8"


def box(ax, x, y, w, h, text, fc, ec, fs=7, weight="normal", lw=0.9, ls="-", color=NAVY, radius=0.8, z=2):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0.02,rounding_size={radius}",
                       linewidth=lw, edgecolor=ec, facecolor=fc, linestyle=ls, zorder=z)
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            color=color, fontweight=weight, zorder=z + 1, linespacing=1.35)
    return p


def arrow(ax, p1, p2, color=NAVY, lw=1.0, style="-|>", ls="-", z=4):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=8, color=color,
                                 linewidth=lw, linestyle=ls, zorder=z))


def label(ax, x, y, text, color=NAVY, fs=6.3):
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=color, zorder=8,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.95),
            linespacing=1.2)


# ============================================================ 架构图
def architecture():
    fig, ax = plt.subplots(figsize=(6.9, 4.15))
    ax.set_xlim(0, 112)
    ax.set_ylim(0, 66)
    ax.axis("off")

    box(ax, 1.5, 1.2, 109, 63.4, "", "none", "#aab6cc", lw=0.8, ls=(0, (4, 2.5)), radius=1.2)
    ax.text(3.5, 61.7, "仿真器 simulator.py：事件时刻与时钟 · tick/done · 独立计费与指标统计（P/R/L/C/J）",
            fontsize=6.6, color=GREY, va="center")

    box(ax, 4.5, 43.0, 21, 12.2, "请求方（AI Agent）\n只说要完成什么任务\n不知道谁可服务", FILL_BLUE, BLUE,
        fs=7.0, weight="bold")
    box(ax, 4.5, 12.0, 21, 23.0,
        "操作台 frontend/\n\nserver.py + index.html\n注册 · 上下线 · 请求\n推进时钟 · 拓扑路线\n队列 · 负载 · 日志",
        FILL_GREY, GREY, fs=6.5)
    ax.text(15.0, 36.9, "同一 Switch：step() / snapshot()", ha="center", fontsize=6.1, color=GREY)

    box(ax, 36.5, 12.0, 38.0, 43.0, "", "white", NAVY, lw=1.4, radius=1.0)
    ax.text(55.5, 52.1, "Switch（student.py 核心状态机）", ha="center", va="center",
            fontsize=9.0, fontweight="bold", color=NAVY)
    mods = [
        (38.5, 39.9, 16.5, 9.2, "注册表 nodes\n能力/容量/耗时/成本\n在线 · 累计占用"),
        (56.0, 39.9, 16.5, 9.2, "等待队列 waiting\n按入队序排列\n依赖未满足 / 无空位"),
        (38.5, 29.0, 16.5, 9.2, "活动会话 active\n任务 → 执行节点\n占用并发位"),
        (56.0, 29.0, 16.5, 9.2, "调度与选路\n_select / _dispatch\nstatic·random·RR\nleast_load·custom"),
    ]
    for x, y, w, h, t in mods:
        box(ax, x, y, w, h, t, FILL_BLUE, "#8aa2e8", fs=6.3, radius=0.6)
    box(ax, 38.5, 14.2, 34.0, 12.0,
        "事件处理 step(event)\nregister · discover · request · done\ntick · cancel · offline · snapshot\n同刻：到期 → 完成 → 其他；交付严格早于截止",
        FILL_WARM, "#d9a441", fs=6.0, radius=0.6)

    box(ax, 83.5, 31.5, 22.5, 23.0,
        "模拟服务节点池\n\nA：math cap2 2s ¥6\nB：math cap1 5s ¥2\nC：log cap2 1s ¥1\nD：code/log cap1 3s ¥4\n\n每个并发位仅服务一个任务",
        FILL_GREEN, GREEN, fs=6.5)
    ax.text(94.75, 56.6, "节点可随时下线 / 重注册", ha="center", fontsize=6.3, color=GREY)

    arrow(ax, (25.5, 50.6), (36.5, 50.6), BLUE, 1.1)
    label(ax, 31.0, 52.7, "request/cancel", BLUE, 6.0)
    arrow(ax, (36.5, 45.6), (25.5, 45.6), GREEN, 1.1)
    label(ax, 31.0, 43.5, "result（仅一次）", GREEN, 6.0)

    arrow(ax, (25.5, 24.0), (36.5, 24.0), GREY, 1.0, style="<|-|>")
    label(ax, 31.0, 26.1, "事件 / 动作", GREY, 6.1)

    arrow(ax, (74.5, 38.0), (83.5, 47.5), BLUE, 1.1)
    label(ax, 78.5, 44.5, "start\n(T1→A)", BLUE, 6.0)
    arrow(ax, (83.5, 35.0), (74.5, 23.0), GREEN, 1.1)
    label(ax, 80.0, 27.4, "done 回执\n(执行者+时刻)", GREEN, 5.9)

    ax.text(56.5, 4.8,
            "仿真器只提供事件时刻、产生 tick/done、独立计费；接续、排队、改路与交付均由 Switch 依据当前事件在线决策。",
            ha="center", fontsize=6.1, color=GREY)
    fig.tight_layout(pad=0.15)
    fig.savefig(OUT / "fig_arch.png", dpi=240, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ============================================================ 时序图
def sequence(rows, fname, steps, note=None, width=6.7, height=5.0):
    fig, ax = plt.subplots(figsize=(width, height))
    n = len(rows)
    xs = [13 + i * (74 / max(1, n - 1)) for i in range(n)]
    ax.set_xlim(0, 101)
    ax.set_ylim(0, 74)
    ax.axis("off")

    top = 66
    bottom = 8.5
    for x, (name, sub) in zip(xs, rows):
        is_switch = name == "Switch"
        fc, ec = (FILL_BLUE, BLUE) if is_switch else ((FILL_GREEN, GREEN) if "节点" in name else (FILL_GREY, GREY))
        box(ax, x - 10.2, top, 20.4, 7.2, f"{name}\n{sub}", fc, ec, fs=6.8, weight="bold", radius=0.7, lw=0.9)
        ax.plot([x, x], [bottom, top], color="#9aa7bd", lw=0.7, ls=(0, (3, 3)), zorder=1)

    ys = [top - 8.5 - i * ((top - 8.5 - bottom) / max(1, len(steps))) for i in range(len(steps))]
    for y, (tlabel, kind, payload) in zip(ys, steps):
        ax.text(0.8, y, tlabel, fontsize=6.6, color=GREY, va="center")
        ax.plot([8.5, 99.5], [y, y], color="#e8ecf5", lw=0.5, zorder=0)
        if kind == "msg":
            src, dst, text, color, ls = payload
            x1, x2 = xs[src], xs[dst]
            arrow(ax, (x1, y + 0.8), (x2, y + 0.8), color, 1.0, ls=ls)
            ax.text((x1 + x2) / 2, y + 2.6, text, ha="center", fontsize=6.3, color=color, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
        elif kind == "self":
            idx_life, text, color = payload
            x = xs[idx_life]
            ax.annotate("", xy=(x + 4.2, y - 0.9), xytext=(x, y - 0.9),
                        arrowprops=dict(arrowstyle="-|>", color=color, lw=0.9,
                                        connectionstyle="bar,fraction=-0.22"))
            ax.text(x + 5.2, y - 0.2, text, ha="left", va="center", fontsize=6.0, color=color,
                    zorder=6, linespacing=1.3,
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.88))
        elif kind == "x":
            src, dst, text, color = payload
            x1, x2 = xs[src], xs[dst]
            arrow(ax, (x1, y + 0.8), (x2, y + 0.8), color, 1.0, ls=(0, (4, 2)))
            ax.text((x1 + x2) / 2, y + 2.6, text, ha="center", fontsize=6.3, color=color, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
            ax.text(x2 - 1.2, y + 0.8, "×", fontsize=10.5, color=RED, ha="center", va="center",
                    fontweight="bold", zorder=8,
                    bbox=dict(boxstyle="circle,pad=0.12", fc="white", ec=RED, lw=0.9))

    if note:
        ax.text(50, 3.8, note, ha="center", fontsize=6.2, color=NAVY)
    fig.tight_layout(pad=0.15)
    fig.savefig(OUT / fname, dpi=240, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def seq_success():
    rows = [("请求方", "AI Agent / 操作台"), ("Switch", "注册表·队列·会话"), ("节点 A", "math · cap1 · 2s · ¥2")]
    steps = [
        ("t=1", "msg", (0, 1, "request  T1：math，deadline=10", BLUE, "-")),
        ("t=1", "self", (1, "查注册表：math 候选 {A,B} 均空闲 → 选 A\n占用 A 的一个并发位，active={T1:A}", NAVY)),
        ("t=1", "msg", (1, 2, "start  T1 → A（记账 ¥2）", BLUE, "-")),
        ("t=3", "self", (1, "快照：online=[A,B]，waiting=[]，active={T1:A}\nA 继续执行，无状态变化", GREY)),
        ("t=5", "msg", (2, 1, "done  T1 @A（完成时刻 5 < 截止 10）", GREEN, "-")),
        ("t=5", "self", (1, "校验：T1 仍由 A 执行且完成时刻匹配 → 接受\n释放 A 的并发位，active={}", GREEN)),
        ("t=5", "msg", (1, 0, "result  T1（仅交付一次）", GREEN, "-")),
    ]
    sequence(rows, "fig_seq_success.png", steps,
             note="同刻若同时有到期事件，先处理 tick 再处理 done；完成时刻必须严格小于截止时刻。费用只计一次（¥2）。")


def seq_failure():
    rows = [("请求方", "AI Agent / 操作台"), ("Switch", "注册表·队列·会话"),
            ("节点 A", "math · cap1 · 2s · ¥2"), ("节点 B", "math · cap1 · 4s · ¥5")]
    steps = [
        ("t=1", "msg", (0, 1, "request  T1：math，deadline=10", BLUE, "-")),
        ("t=1", "msg", (1, 2, "start  T1 → A（记账 ¥2）", BLUE, "-")),
        ("t=1", "self", (1, "active={T1:A}，等待队列为空", NAVY)),
        ("t=3", "msg", (2, 1, "offline  A（故障下线）", RED, "-")),
        ("t=3", "self", (1, "A 离线：T1 按原序回 waiting，立即改派 B（active={T1:B}）", NAVY)),
        ("t=3", "msg", (1, 3, "start  T1 → B（改派，记账 ¥5）", BLUE, "-")),
        ("t=5", "x", (2, 1, "旧 done  T1 @A（过期回执）", GREY)),
        ("t=5", "self", (1, "执行者 A ≠ 当前 B → 忽略旧回执，不重复交付", GREY)),
        ("t=7", "msg", (3, 1, "done  T1 @B（完成时刻 7 < 截止 10）", GREEN, "-")),
        ("t=7", "msg", (1, 0, "result  T1（唯一一次交付）", GREEN, "-")),
    ]
    sequence(rows, "fig_seq_failure.png", steps,
             note="故障路径共派发两次，费用 = ¥2 + ¥5 = ¥7；改派保留原入队位置，避免被后到任务插队。", width=6.9)


if __name__ == "__main__":
    architecture()
    seq_success()
    seq_failure()
    for p in sorted(OUT.glob("*.png")):
        print(p.name, p.stat().st_size)
