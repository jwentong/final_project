# -*- coding: utf-8 -*-
"""绘制报告用的架构图、成功时序图、故障恢复时序图、custom 算法流程图。"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import matplotlib.font_manager as fm

HERE = os.path.dirname(os.path.abspath(__file__))
fm.fontManager.addfont(r"C:\Windows\Fonts\msyh.ttc")
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False


def box(ax, x, y, w, h, text, fc="#e8f0fe", fs=10, ec="#3366aa"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12",
                                fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, x1, y1, x2, y2, style="->", ls="-", color="#444444"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=13,
                                 lw=1.25, color=color, linestyle=ls))


# ---------------- 1) 架构图 ----------------
def fig_arch():
    fig, ax = plt.subplots(figsize=(13, 6.6))
    ax.set_xlim(0, 13); ax.set_ylim(0, 6.6); ax.axis("off")

    box(ax, 0.2, 2.6, 2.4, 2.0, "请求方 / 操作台\n\n发起 request\ncancel / discover\n查看 result", "#fff4e0", 9.5)
    box(ax, 8.2, 2.6, 2.6, 2.0, "模拟服务节点\nA、B、…\n\ncapacity / delay / cost\n执行任务", "#e8f7e8", 9.5)
    box(ax, 3.2, 2.6, 4.3, 2.0, "", "#e8f0fe")
    ax.text(5.35, 4.38, "Switch（student.py）", ha="center", fontsize=11, fontweight="bold")
    box(ax, 3.35, 3.55, 1.9, 0.6, "注册表 nodes", "#ffffff", 8.5)
    box(ax, 5.35, 3.55, 2.0, 0.6, "等待队列 waiting", "#ffffff", 8.5)
    box(ax, 3.35, 2.8, 1.9, 0.6, "活动会话 active", "#ffffff", 8.5)
    box(ax, 5.35, 2.8, 2.0, 0.6, "已完成 completed", "#ffffff", 8.5)

    # events in
    arrow(ax, 2.6, 4.25, 3.2, 4.25)
    ax.text(2.9, 4.42, "事件", ha="center", fontsize=8)
    arrow(ax, 3.2, 3.05, 2.6, 3.05)
    ax.text(2.9, 2.88, "动作", ha="center", fontsize=8)
    # switch to node
    arrow(ax, 7.5, 4.25, 8.2, 4.25)
    ax.text(7.85, 4.42, "start", ha="center", fontsize=8)
    arrow(ax, 8.2, 3.05, 7.5, 3.05)
    ax.text(7.85, 2.88, "done", ha="center", fontsize=8)

    # 仿真器 / 时钟
    box(ax, 3.2, 5.25, 4.3, 0.85, "离线仿真器 / 时钟：tick、offline、register、done", "#f0f0f0", 9)
    arrow(ax, 5.35, 5.25, 5.35, 4.6, ls="--")
    # 策略
    box(ax, 6.3, 0.55, 5.1, 0.85, "选路策略：static / random / round_robin / least_load / custom",
        "#fde8e8", 8.5)
    # 说明文字
    ax.text(0.2, 1.45, "输入事件：register / offline / discover / request / done / cancel / tick\n"
                       "输出动作：found / start / result / expire / reject / cancelled\n"
                       "约束：capacity 个并发位；now < deadline；deps 全部完成后才能派发",
            fontsize=7.8, va="center")
    ax.set_title("AgentSwitch 系统架构（事件驱动：事件 → 状态更新 → 选路 → 动作）", fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig_arch.png"), dpi=170)
    plt.close(fig)


# ---------------- 2) 时序图 ----------------
def seq(title, items, fname):
    """items: list of (time_label, (x1,y1)->(x2,y2), text, style)"""
    fig, ax = plt.subplots(figsize=(11.5, 6.2))
    ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")
    xs = {"请求方": 0.9, "Switch": 3.6, "节点 A": 6.4, "节点 B": 8.8}
    ax.text(xs["请求方"], 9.55, "请求方", ha="center", fontsize=10, fontweight="bold")
    ax.text(xs["Switch"], 9.55, "Switch（student.py）", ha="center", fontsize=10, fontweight="bold")
    ax.text(xs["节点 A"], 9.55, "节点 A", ha="center", fontsize=10, fontweight="bold")
    ax.text(xs["节点 B"], 9.55, "节点 B", ha="center", fontsize=10, fontweight="bold")
    for k, x in xs.items():
        ax.plot([x, x], [0.7, 9.3], ls="--", color="#999999", lw=1)
    y = 8.9
    for tlabel, a, b, text in items:
        ya = y
        ax.text(0.02, ya, tlabel, fontsize=8.5, va="center")
        ax.annotate("", xy=(xs[b], ya), xytext=(xs[a], ya),
                    arrowprops=dict(arrowstyle="->", lw=1.3, color="#225599"))
        ax.text((xs[a] + xs[b]) / 2, ya + 0.16, text, ha="center", fontsize=8.4)
        y -= 0.86
    ax.set_title(title, fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, fname), dpi=170)
    plt.close(fig)


def fig_sequences():
    ok = [
        ("t=0 注册", "节点 A", "Switch", "register(agent=A: math, cap=1, delay=2, cost=3) → []"),
        ("t=0 注册", "节点 B", "Switch", "register(agent=B: math, cap=1, delay=3, cost=5) → []"),
        ("t=1 请求", "请求方", "Switch", "request T1(skill=math, deadline=15, deps=[])"),
        ("t=1 派发", "Switch", "节点 A", "start T1 A（占用 A 的并发位，cost+3）"),
        ("t=3 回执", "节点 A", "Switch", "done T1 agent=A"),
        ("t=3 交付", "Switch", "请求方", "result T1（释放 A，完成集合加入 T1）"),
        ("t=3 之后", "Switch", "请求方", "snapshot: online=[A,B], waiting=[], active={}"),
    ]
    seq("成功接续时序图：注册 → 请求 → 派发 → 回执 → 交付（同一任务只交付一次）", ok,
        "fig_seq_success.png")
    bad = [
        ("t=0 注册", "节点 A", "Switch", "register(A)"),
        ("t=0 注册", "节点 B", "Switch", "register(B)"),
        ("t=1 请求", "请求方", "Switch", "request T1(deadline=15) → start T1 A"),
        ("t=3 下线", "节点 A", "Switch", "offline A → start T1 B（改派，cost 再计一次）"),
        ("t=5 旧回执", "节点 A", "Switch", "done T1 agent=A → []（不是当前执行者，忽略）"),
        ("t=7 回执", "节点 B", "Switch", "done T1 agent=B → result T1（交付一次，释放 B）"),
        ("t=7 之后", "Switch", "请求方", "snapshot: online=[B], waiting=[], active={}"),
    ]
    seq("故障恢复时序图：A 下线 → 改派给 B → A 的旧回执被忽略 → B 回执交付", bad,
        "fig_seq_failure.png")


# ---------------- 3) custom 算法流程 ----------------
def fig_flow():
    fig, ax = plt.subplots(figsize=(12, 6.4))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6.4); ax.axis("off")
    box(ax, 0.1, 2.8, 1.9, 1.0, "事件到达\nstep(event)", "#fff4e0", 9)
    box(ax, 2.4, 2.8, 2.1, 1.0, "更新状态\nregister/offline/\nrequest/done/cancel/tick", "#e8f0fe", 8.2)
    box(ax, 4.9, 2.8, 1.8, 1.0, "终态动作\n(result/expire/\nreject/cancelled)", "#e8f0fe", 8.2)
    box(ax, 7.1, 2.8, 2.0, 1.0, "_dispatch(now)\nmode==custom?", "#fde8e8", 8.6)
    box(ax, 9.5, 4.2, 2.3, 1.0, "扫描 waiting 中\n就绪任务（deps 满足）", "#e8f7e8", 8.2)
    box(ax, 9.5, 2.0, 2.3, 1.0, "每个候选节点\nnow+delay<deadline\n且有空位", "#e8f7e8", 8.2)
    box(ax, 7.0, 0.25, 3.0, 1.0, "score=W_DELAY·delay/rem +\nW_COST·cost/4 + W_LOAD·load/cap\n+ W_UTIL·usage/cap_time", "#f0f0f0", 7.6)
    box(ax, 3.2, 0.25, 3.2, 1.0, "按 (deadline, score, nid) 取最小\n输出 [start, tid, nid] 并循环", "#f0f0f0", 8.2)
    arrow(ax, 2.0, 3.3, 2.4, 3.3)
    arrow(ax, 4.5, 3.3, 4.9, 3.3)
    arrow(ax, 6.7, 3.3, 7.1, 3.3)
    arrow(ax, 9.1, 3.5, 9.5, 4.5)
    arrow(ax, 9.1, 3.1, 9.5, 2.5)
    arrow(ax, 10.2, 4.2, 10.2, 3.0)
    arrow(ax, 9.5, 1.8, 8.5, 1.2)
    arrow(ax, 7.0, 0.75, 6.4, 0.75)
    arrow(ax, 3.2, 0.75, 2.2, 2.8)
    arrow(ax, 7.1, 3.0, 6.7, 3.0)
    ax.set_title("custom 选路：可行性过滤 → 综合评分 → EDF 任务优先级（一次事件可循环派发多个）",
                 fontsize=11.5)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig_flow.png"), dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    fig_arch()
    fig_sequences()
    fig_flow()
    print("report figs done")
