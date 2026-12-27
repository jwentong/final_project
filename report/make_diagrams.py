# -*- coding: utf-8 -*-
"""生成报告所需的架构图与两张时序图。"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "diagrams")
os.makedirs(OUT, exist_ok=True)


def box(ax, x, y, w, h, text, fc="#eaf2fb", ec="#2f5597", fs=9.6):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.010,rounding_size=0.02",
                       linewidth=1.3, edgecolor=ec, facecolor=fc)
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.45)


def arrow(ax, p1, p2, text="", color="#333333", rad=0.0, fs=8.6, off=(0, 0.016), va="bottom"):
    a = FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=11,
                        linewidth=1.2, color=color, connectionstyle="arc3,rad=%s" % rad)
    ax.add_patch(a)
    if text:
        mx, my = (p1[0] + p2[0]) / 2 + off[0], (p1[1] + p2[1]) / 2 + off[1]
        ax.text(mx, my, text, ha="center", va=va, fontsize=fs, color=color)


def architecture():
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    box(ax, 0.02, 0.58, 0.26, 0.30,
        "请求方 / 操作台\n(console.py)\n\n发出 register / request\n查看 snapshot", fc="#fdf2e9", ec="#c55a11", fs=8.8)
    box(ax, 0.37, 0.50, 0.29, 0.44,
        "Switch（student.py）\n\n注册表 · 能力发现\n等待队列 · 活动会话\n并发位占用 · 调度策略\n事件 → 动作", fc="#e2efda", ec="#548235", fs=8.8)
    box(ax, 0.75, 0.58, 0.23, 0.30,
        "模拟服务节点\nA / B / …\n\nskills · capacity\ndelay · cost", fc="#eaf2fb", ec="#2f5597", fs=8.8)
    box(ax, 0.37, 0.08, 0.29, 0.28,
        "仿真器 / 时钟\n(simulator.py)\n\n生成事件 · 推进时间\n独立计费 · 超时 tick", fc="#f2f2f2", ec="#7f7f7f", fs=8.8)
    arrow(ax, (0.28, 0.79), (0.37, 0.79), "事件", fs=8.2, off=(0, 0.018))
    arrow(ax, (0.37, 0.65), (0.28, 0.65), "动作", rad=-0.15, fs=8.2, off=(0, -0.052), va="top")
    arrow(ax, (0.66, 0.80), (0.75, 0.80), "start", fs=8.2, off=(0, 0.018))
    arrow(ax, (0.75, 0.66), (0.66, 0.66), "done", rad=-0.15, fs=8.2, off=(0, -0.052), va="top")
    arrow(ax, (0.53, 0.36), (0.53, 0.50), "tick / done", fs=8.0, off=(0.095, 0.0), va="center")
    arrow(ax, (0.48, 0.50), (0.48, 0.36), "动作", fs=8.0, off=(-0.045, 0.0), va="center")
    fig.tight_layout(pad=0.2)
    fig.savefig(os.path.join(OUT, "arch.png"), dpi=220, bbox_inches="tight")
    plt.close(fig)


def sequence(actors, steps, notes, fname, height=5.4):
    fig, ax = plt.subplots(figsize=(7.2, height))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    xs = [0.11 + i * (0.78 / (len(actors) - 1)) for i in range(len(actors))]
    top, bottom = 0.90, 0.09
    for x, name in zip(xs, actors):
        ax.add_patch(FancyBboxPatch((x - 0.075, top), 0.15, 0.06,
                                    boxstyle="round,pad=0.004,rounding_size=0.01",
                                    linewidth=1.1, edgecolor="#2f5597", facecolor="#eaf2fb"))
        ax.text(x, top + 0.03, name, ha="center", va="center", fontsize=9.6)
        ax.plot([x, x], [top, bottom], color="#8ea9c8", linestyle="--", linewidth=0.9)
    n = len(steps)
    ys = [top - 0.035 - (i + 1) * (top - bottom - 0.05) / (n + 0.4) for i in range(n)]
    for (a, b, label, kind), y in zip(steps, ys):
        x1, x2 = xs[a], xs[b]
        if a == b:
            ax.text(x1 + 0.012, y, label, ha="left", va="center", fontsize=7.8,
                    bbox=dict(boxstyle="round,pad=0.25", facecolor="#fff2cc", edgecolor="#bf9000", linewidth=0.7))
            continue
        color = "#c00000" if kind == "event" else "#2f5597"
        ax.annotate("", xy=(x2, y), xytext=(x1, y),
                    arrowprops=dict(arrowstyle="-|>", color=color, linewidth=1.25,
                                    shrinkA=2, shrinkB=2))
        ax.text((x1 + x2) / 2, y + 0.008, label, ha="center", va="bottom", fontsize=7.8, color=color)
    for y, text in notes:
        ax.text(0.5, y, text, ha="center", va="center", fontsize=7.8,
                bbox=dict(boxstyle="round,pad=0.35", facecolor="#f2f2f2", edgecolor="#7f7f7f", linewidth=0.7))
    fig.tight_layout(pad=0.2)
    fig.savefig(os.path.join(OUT, fname), dpi=220, bbox_inches="tight")
    plt.close(fig)


def success_sequence():
    actors = ["请求方 R", "Switch S", "节点 A"]
    steps = [
        (0, 1, "register A（math, cap=1, delay=2, cost=6）", "event"),
        (0, 1, "request T1（skill=math, deadline=10）", "event"),
        (1, 2, "start T1 A（t=0 占用并发位，计费 6）", "action"),
        (2, 1, "done T1 A（t=2）", "event"),
        (1, 0, "result T1（交付一次）", "action"),
        (1, 1, "释放 A 的并发位；若队列有任务则 start 下一个", "note"),
    ]
    notes = [(0.035, "顺序说明：事件与动作交替；t=2 收到回执后先返回终态 result，再调度等待任务。\n一次任务只交付一次，交付后 active 为空。")]
    sequence(actors, steps, notes, "success_seq.png", height=5.6)


def fault_sequence():
    actors = ["请求方 R", "Switch S", "节点 A", "节点 B"]
    steps = [
        (0, 1, "register A / register B（math）", "event"),
        (0, 1, "request T1（deadline=10, 未指定节点）", "event"),
        (1, 2, "start T1 A（t=0，计费 A）", "action"),
        (0, 1, "offline A（t=1）", "event"),
        (1, 3, "start T1 B（改派，占用转移，计费 B）", "action"),
        (2, 1, "done T1 A（t=2，旧回执）", "event"),
        (1, 1, "忽略旧回执：A 不是当前执行者", "note"),
        (3, 1, "done T1 B（t=3）", "event"),
        (1, 0, "result T1（交付一次，释放 B）", "action"),
    ]
    notes = [(0.035, "路径总派发两次，两次 cost 都计入；A 的旧回执不得交付，\nB 的回执按当前执行者校验后交付。")]
    sequence(actors, steps, notes, "fault_seq.png", height=6.4)


if __name__ == "__main__":
    architecture()
    success_sequence()
    fault_sequence()
    print("diagrams written to", OUT)
