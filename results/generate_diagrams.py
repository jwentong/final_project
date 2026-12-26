#!/usr/bin/env python3
"""Generate publication-grade architecture and sequence diagrams for AgentSwitch.

Outputs (300 DPI PNG):
  - results/diagram_architecture.png
  - results/diagram_seq_normal.png
  - results/diagram_seq_fault.png
"""
from __future__ import annotations

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle


RESULTS_DIR = Path(__file__).resolve().parent

# Unified academic color palette (colorblind-safe, crisp on white A4 print)
C_NAVY = "#1B365D"
C_BLUE = "#2563EB"
C_BLUE_BG = "#EFF6FF"
C_BLUE_BORDER = "#3B82F6"
C_TEAL = "#0F766E"
C_TEAL_BG = "#F0FDFA"
C_TEAL_BORDER = "#14B8A6"
C_AMBER = "#B45309"
C_AMBER_BG = "#FFFBEB"
C_AMBER_BORDER = "#F59E0B"
C_RED = "#B91C1C"
C_RED_BG = "#FEF2F2"
C_RED_BORDER = "#EF4444"
C_SLATE = "#334155"
C_SLATE_BG = "#F8FAFC"
C_SLATE_BORDER = "#94A3B8"
C_TEXT = "#0F172A"
C_MUTED = "#475569"
C_PURPLE = "#5B21B6"
C_PURPLE_BG = "#F5F3FF"
C_PURPLE_BORDER = "#8B5CF6"


def setup_matplotlib() -> None:
    plt.rcParams.update(
        {
            "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
        }
    )


def draw_box(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fc: str = "#FFFFFF",
    ec: str = C_NAVY,
    lw: float = 1.4,
    ls: str = "-",
    radius: float = 0.10,
    zorder: int = 2,
):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.02,rounding_size={radius}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        linestyle=ls,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def draw_arrow(
    ax,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    color: str = C_SLATE,
    lw: float = 1.5,
    ls: str = "-",
    style: str = "-|>",
    mutation_scale: float = 13,
    zorder: int = 4,
    rad: float = 0.0,
):
    arrow = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle=style,
        mutation_scale=mutation_scale,
        color=color,
        linewidth=lw,
        linestyle=ls,
        connectionstyle=f"arc3,rad={rad}",
        zorder=zorder,
    )
    ax.add_patch(arrow)
    return arrow


def draw_pill_label(
    ax,
    x: float,
    y: float,
    text: str,
    *,
    fc: str = "white",
    ec: str = C_SLATE_BORDER,
    tc: str = C_TEXT,
    fontsize: float = 8.0,
    weight: str = "normal",
    ha: str = "center",
    va: str = "center",
    zorder: int = 6,
    pad: float = 0.22,
):
    ax.text(
        x,
        y,
        text,
        ha=ha,
        va=va,
        fontsize=fontsize,
        fontweight=weight,
        color=tc,
        zorder=zorder,
        bbox=dict(
            boxstyle=f"round,pad={pad}",
            facecolor=fc,
            edgecolor=ec,
            linewidth=0.9,
        ),
    )


# ---------------------------------------------------------------------------
# Diagram 1: System Architecture
# ---------------------------------------------------------------------------
def build_architecture_diagram() -> Path:
    fig, ax = plt.subplots(figsize=(14.8, 9.0))
    ax.set_xlim(0, 14.8)
    ax.set_ylim(0, 9.0)
    ax.axis("off")

    # Title
    ax.text(
        7.4,
        8.66,
        "AgentSwitch 应用层任务交换机系统分层与内部模块架构",
        ha="center",
        va="center",
        fontsize=15.5,
        fontweight="bold",
        color=C_NAVY,
    )
    ax.text(
        7.4,
        8.28,
        "控制面在线决策（student.py） · 底层分组传输（channel.py / worker.py） · 离散事件仿真与独立计费（simulator.py）",
        ha="center",
        va="center",
        fontsize=9.6,
        color=C_MUTED,
    )

    # Outer frame for Application Task-Switching Plane
    draw_box(
        ax,
        0.25,
        3.30,
        14.30,
        4.66,
        fc="#FAFCFF",
        ec="#CBD5E1",
        lw=1.2,
        ls="--",
        radius=0.14,
        zorder=1,
    )
    ax.text(
        0.46,
        7.76,
        "应用层任务交换平面（Application-Layer Task Switching Plane）",
        ha="left",
        va="center",
        fontsize=9.8,
        fontweight="bold",
        color=C_NAVY,
        zorder=2,
    )

    # ---- Left Column: Requester & Workbench ----
    lx, ly, lw_box, lh = 0.42, 3.52, 2.75, 4.00
    draw_box(ax, lx, ly, lw_box, lh, fc=C_PURPLE_BG, ec=C_PURPLE_BORDER, lw=1.4, radius=0.12, zorder=2)
    draw_box(ax, lx, ly + lh - 0.50, lw_box, 0.50, fc=C_PURPLE, ec=C_PURPLE, lw=1.0, radius=0.08, zorder=3)
    ax.text(lx + lw_box / 2, ly + lh - 0.25, "请求方与交互操作台", ha="center", va="center",
            fontsize=10.2, fontweight="bold", color="white", zorder=4)

    draw_box(ax, lx + 0.14, ly + 2.12, lw_box - 0.28, 1.22, fc="white", ec=C_PURPLE_BORDER, lw=1.1, radius=0.08, zorder=3)
    ax.text(lx + lw_box / 2, ly + 3.12, "任务请求方 / 业务事件源", ha="center", va="center",
            fontsize=9.0, fontweight="bold", color=C_PURPLE, zorder=4)
    ax.text(lx + 0.24, ly + 2.58,
            "• 发起 request(skill, deadline,\n  deps, target)\n• 能力查询 discover\n• 撤销未完成任务 cancel",
            ha="left", va="center", fontsize=7.8, color=C_SLATE, linespacing=1.34, zorder=4)

    draw_box(ax, lx + 0.14, ly + 0.76, lw_box - 0.28, 1.20, fc="white", ec=C_PURPLE_BORDER, lw=1.1, radius=0.08, zorder=3)
    ax.text(lx + lw_box / 2, ly + 1.74, "交互操作台 (frontend/)", ha="center", va="center",
            fontsize=9.0, fontweight="bold", color=C_PURPLE, zorder=4)
    ax.text(lx + 0.24, ly + 1.22,
            "• 驱动真实 Switch 实例\n• 拓扑 / 路径 / 负载 / 队列\n• 现场改容、上下线与指标",
            ha="left", va="center", fontsize=7.8, color=C_SLATE, linespacing=1.38, zorder=4)

    draw_box(ax, lx + 0.14, ly + 0.16, lw_box - 0.28, 0.44, fc="#EDE9FE", ec=C_PURPLE_BORDER, lw=0.9, radius=0.06, zorder=3)
    ax.text(lx + lw_box / 2, ly + 0.38, "电话交换类比：主叫终端 / 控制台", ha="center", va="center",
            fontsize=7.9, fontweight="bold", color=C_PURPLE, zorder=4)

    # ---- Center Column: AgentSwitch Core Control Plane ----
    cx, cy, cw, ch = 4.28, 3.46, 6.26, 4.12
    draw_box(ax, cx, cy, cw, ch, fc=C_BLUE_BG, ec=C_NAVY, lw=1.8, radius=0.12, zorder=2)
    draw_box(ax, cx, cy + ch - 0.52, cw, 0.52, fc=C_NAVY, ec=C_NAVY, lw=1.0, radius=0.08, zorder=3)
    ax.text(cx + cw / 2, cy + ch - 0.26,
            "AgentSwitch 控制面核心（student.py: Switch）",
            ha="center", va="center", fontsize=10.6, fontweight="bold", color="white", zorder=4)

    # Top row inside Switch: 3 state modules
    m_w = 1.90
    m_h = 1.34
    m_y = cy + 2.10
    gap_x = 0.13
    modules_top = [
        (
            cx + 0.15,
            "注册表与能力索引",
            "• agents / skill_index\n• 节点上下线维护\n• 重复注册保留占用\n• discover 升序匹配",
        ),
        (
            cx + 0.15 + m_w + gap_x,
            "依赖等待队列",
            "• FIFO / DAG 依赖表\n• 未就绪前驱跳过\n• 满载排队、空位唤醒\n• 同刻 tick 超时清理",
        ),
        (
            cx + 0.15 + 2 * (m_w + gap_x),
            "活动会话表",
            "• active[tid] → node\n• 并发位占用与释放\n• 过期回执归属校验\n• 故障退队与唯一交付",
        ),
    ]
    for mx, mtitle, mbody in modules_top:
        draw_box(ax, mx, m_y, m_w, m_h, fc="white", ec=C_BLUE_BORDER, lw=1.2, radius=0.08, zorder=3)
        ax.text(mx + m_w / 2, m_y + m_h - 0.21, mtitle, ha="center", va="center",
                fontsize=8.9, fontweight="bold", color=C_NAVY, zorder=4)
        ax.plot([mx + 0.10, mx + m_w - 0.10], [m_y + m_h - 0.37, m_y + m_h - 0.37],
                color="#DBEAFE", lw=1.0, zorder=4)
        ax.text(mx + 0.11, m_y + 0.48, mbody, ha="left", va="center",
                fontsize=7.7, color=C_SLATE, linespacing=1.34, zorder=4)

    # Middle row inside Switch: Online Stats + Routing Engine
    m2_y = cy + 0.74
    m2_h = 1.22
    w_stat = 2.66
    w_route = 3.16
    draw_box(ax, cx + 0.15, m2_y, w_stat, m2_h, fc="white", ec=C_BLUE_BORDER, lw=1.2, radius=0.08, zorder=3)
    ax.text(cx + 0.15 + w_stat / 2, m2_y + m2_h - 0.21, "在线资源统计模块", ha="center", va="center",
            fontsize=8.9, fontweight="bold", color=C_NAVY, zorder=4)
    ax.plot([cx + 0.25, cx + 0.05 + w_stat], [m2_y + m2_h - 0.37, m2_y + m2_h - 0.37],
            color="#DBEAFE", lw=1.0, zorder=4)
    ax.text(cx + 0.25, m2_y + 0.43,
            "• 随事件推进累计 usage / capacity\n• 实时估算同能力组利用率与公平性 J\n• 追踪派发成本均值 C 与完成态势",
            ha="left", va="center", fontsize=7.6, color=C_SLATE, linespacing=1.38, zorder=4)

    rx_route = cx + 0.15 + w_stat + 0.14
    draw_box(ax, rx_route, m2_y, w_route, m2_h, fc="#DBEAFE", ec=C_BLUE, lw=1.4, radius=0.08, zorder=3)
    ax.text(rx_route + w_route / 2, m2_y + m2_h - 0.21, "路由决策引擎（Routing Engine）", ha="center", va="center",
            fontsize=8.9, fontweight="bold", color=C_NAVY, zorder=4)
    ax.plot([rx_route + 0.10, rx_route + w_route - 0.10], [m2_y + m2_h - 0.37, m2_y + m2_h - 0.37],
            color="#93C5FD", lw=1.0, zorder=4)
    ax.text(rx_route + 0.12, m2_y + 0.43,
            "• 基准：static / random / round_robin / least_load\n• custom：可行性护栏 (t + delay < deadline)\n• 联合权衡完成率 R、时延 L、成本 C 与公平性 J",
            ha="left", va="center", fontsize=7.0, color=C_TEXT, linespacing=1.42, zorder=4)

    # Bottom protocol bar inside Switch (cleanly fits inside cw=6.26 with generous side margins)
    draw_box(ax, cx + 0.15, cy + 0.14, cw - 0.30, 0.44, fc=C_NAVY, ec=C_NAVY, lw=1.0, radius=0.06, zorder=3)
    ax.text(
        cx + cw / 2,
        cy + 0.36,
        "step(event)：先输出终态动作，再派发等待任务   |   snapshot()：返回 {online, waiting, active}",
        ha="center",
        va="center",
        fontsize=7.0,
        fontweight="bold",
        color="white",
        zorder=4,
    )

    # ---- Right Column: Simulated Service Agents ----
    rx, ry, rw, rh = 11.62, 3.52, 2.76, 4.00
    draw_box(ax, rx, ry, rw, rh, fc=C_TEAL_BG, ec=C_TEAL_BORDER, lw=1.4, radius=0.12, zorder=2)
    draw_box(ax, rx, ry + rh - 0.50, rw, 0.50, fc=C_TEAL, ec=C_TEAL, lw=1.0, radius=0.08, zorder=3)
    ax.text(rx + rw / 2, ry + rh - 0.25, "模拟智能体服务节点池", ha="center", va="center",
            fontsize=10.2, fontweight="bold", color="white", zorder=4)

    agents_info = [
        ("Agent A", "math | cap=1 | d=2s, c=6", 1, 1, C_AMBER),
        ("Agent B", "math | cap=2 | d=5s, c=2", 1, 2, C_TEAL),
        ("Agent C ... N", "code / search | 异构节点池", 2, 4, C_BLUE),
    ]
    for idx, (aname, spec, busy, cap, bar_color) in enumerate(agents_info):
        ay = ry + 2.48 - idx * 0.90
        draw_box(ax, rx + 0.14, ay, rw - 0.28, 0.78, fc="white", ec=C_TEAL_BORDER, lw=1.1, radius=0.08, zorder=3)
        ax.text(rx + 0.24, ay + 0.58, aname, ha="left", va="center",
                fontsize=8.8, fontweight="bold", color=C_TEAL, zorder=4)
        ax.text(rx + rw - 0.24, ay + 0.58, f"占用 {busy}/{cap}", ha="right", va="center",
                fontsize=7.7, fontweight="bold", color=bar_color, zorder=4)
        ax.text(rx + 0.24, ay + 0.33, spec, ha="left", va="center",
                fontsize=7.5, color=C_SLATE, zorder=4)
        bar_x, bar_y, bar_w, bar_h = rx + 0.24, ay + 0.10, rw - 0.48, 0.11
        ax.add_patch(Rectangle((bar_x, bar_y), bar_w, bar_h, fc="#E2E8F0", ec="none", zorder=4))
        ax.add_patch(Rectangle((bar_x, bar_y), bar_w * (busy / cap), bar_h, fc=bar_color, ec="none", zorder=5))

    draw_box(ax, rx + 0.14, ry + 0.16, rw - 0.28, 0.42, fc="#CCFBF1", ec=C_TEAL_BORDER, lw=0.9, radius=0.06, zorder=3)
    ax.text(rx + rw / 2, ry + 0.37, "电话交换类比：被叫局 / 话路资源", ha="center", va="center",
            fontsize=7.9, fontweight="bold", color=C_TEAL, zorder=4)

    # ---- Horizontal Arrows between Columns ----
    mid_lc = (lx + lw_box + cx) / 2
    draw_arrow(ax, lx + lw_box + 0.05, 6.00, cx - 0.05, 6.00, color=C_PURPLE, lw=1.8)
    draw_pill_label(ax, mid_lc, 6.46, "request\ndiscover / cancel",
                    fc="white", ec=C_PURPLE_BORDER, tc=C_PURPLE, fontsize=7.5, weight="bold")

    draw_arrow(ax, cx - 0.05, 4.78, lx + lw_box + 0.05, 4.78, color=C_NAVY, lw=1.8)
    draw_pill_label(ax, mid_lc, 4.18, "found / result\nreject / expire\nsnapshot()",
                    fc="white", ec=C_BLUE_BORDER, tc=C_NAVY, fontsize=7.4)

    mid_cr = (cx + cw + rx) / 2
    draw_arrow(ax, cx + cw + 0.05, 6.00, rx - 0.05, 6.00, color=C_BLUE, lw=1.8)
    draw_pill_label(ax, mid_cr, 6.46, "start(tid, node)\n占用并发位",
                    fc="white", ec=C_BLUE_BORDER, tc=C_NAVY, fontsize=7.5, weight="bold")

    draw_arrow(ax, rx - 0.05, 4.78, cx + cw + 0.05, 4.78, color=C_TEAL, lw=1.8)
    draw_pill_label(ax, mid_cr, 4.18, "register / offline\ndone(tid, node)\n状态与回执",
                    fc="white", ec=C_TEAL_BORDER, tc=C_TEAL, fontsize=7.4)

    # ---- Lower Layer 1: Underlay Packet Transport ----
    tx, ty, tw, th = 0.25, 1.92, 14.30, 0.94
    draw_box(ax, tx, ty, tw, th, fc=C_SLATE_BG, ec=C_SLATE_BORDER, lw=1.4, radius=0.10, zorder=2)
    ax.text(tx + 0.22, ty + 0.68,
            "底层分组网络传输层与进程信道（Packet Transport & IPC: IP/TCP · channel.py · worker.py JSON-over-stdio）",
            ha="left", va="center", fontsize=9.4, fontweight="bold", color=C_SLATE, zorder=3)
    ax.text(tx + 0.22, ty + 0.28,
            "功能分工边界：底层分组网络仅负责报文分组封装、地址转发与点到点可靠递送（单次响应上限 64 KiB / 4 s，内存 ≤ 192 MiB）；\n"
            "节点能力解析、并发位准入、DAG 依赖协调、超时清理与故障改路均由上层 AgentSwitch 在应用层独立承担。",
            ha="left", va="center", fontsize=8.0, color=C_MUTED, linespacing=1.32, zorder=3)

    # ---- Lower Layer 2: Discrete-Event Simulator & Independent Billing ----
    sx, sy, sw, sh = 0.25, 0.24, 14.30, 1.22
    draw_box(ax, sx, sy, sw, sh, fc=C_AMBER_BG, ec=C_AMBER_BORDER, lw=1.5, radius=0.10, zorder=2)
    ax.text(sx + 0.22, sy + 0.98,
            "离散事件仿真器与独立计费 / 评测边界（simulator.py — 教师端隔离运行，学生代码禁止读取评测真值）",
            ha="left", va="center", fontsize=9.4, fontweight="bold", color=C_AMBER, zorder=3)

    sim_cards = [
        (sx + 0.20, 4.46, "① 事件优先级队列与时钟推进",
         "heapq 推进仿真秒 now；同刻严格序：\ntick(-1) → done(0) → 其余输入(1)"),
        (sx + 4.90, 4.46, "② 协议合规性强制校验",
         "拦截容量超限、前驱未就绪、超时后交付、\n重复交付、非法终态与漏处理超时"),
        (sx + 9.60, 4.50, "③ 独立话单计费与指标评估",
         "每次 start 立即扣费（含失败重派）；独立\n累计 usage/capacity，计算 R、L、C、J、P"),
    ]
    for scx, scw, stitle, sbody in sim_cards:
        draw_box(ax, scx, sy + 0.12, scw, 0.68, fc="white", ec=C_AMBER_BORDER, lw=1.0, radius=0.06, zorder=3)
        ax.text(scx + 0.14, sy + 0.60, stitle, ha="left", va="center",
                fontsize=8.3, fontweight="bold", color=C_AMBER, zorder=4)
        ax.text(scx + 0.14, sy + 0.30, sbody, ha="left", va="center",
                fontsize=7.6, color=C_SLATE, linespacing=1.28, zorder=4)

    # Vertical connectors across layers (generous spacing for crisp arrowheads!)
    connectors = [
        (1.80, "事件输入 / 结果展示", "仿真业务流注入"),
        (7.41, "JSON 单步协议（stdin/stdout）", "独立校验与话单计费"),
        (13.00, "节点生命周期 / 回执注入", "延迟执行 done 调度"),
    ]
    for vx, lbl_top, lbl_bot in connectors:
        top_start = 3.46 if abs(vx - 7.41) < 0.1 else 3.52
        draw_arrow(ax, vx, top_start, vx, 2.88, color=C_SLATE, lw=1.4, style="<|-|>", mutation_scale=11)
        ax.text(vx + 0.12, 3.16, lbl_top, ha="left", va="center", fontsize=7.4, color=C_MUTED, zorder=5)
        draw_arrow(ax, vx, 1.90, vx, 1.48, color=C_AMBER, lw=1.4, style="<|-|>", mutation_scale=11)
        ax.text(vx + 0.12, 1.69, lbl_bot, ha="left", va="center", fontsize=7.4, color=C_AMBER, zorder=5)

    out = RESULTS_DIR / "diagram_architecture.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Diagram 2: Normal Connection & Concurrent Delivery Sequence
# ---------------------------------------------------------------------------
def build_seq_normal_diagram() -> Path:
    fig, ax = plt.subplots(figsize=(13.2, 8.8))
    ax.set_xlim(0, 13.2)
    ax.set_ylim(0, 9.6)
    ax.axis("off")

    ax.text(
        6.6,
        9.28,
        "AgentSwitch 正常接续与并发交付时序图",
        ha="center",
        va="center",
        fontsize=15.0,
        fontweight="bold",
        color=C_NAVY,
    )
    ax.text(
        6.6,
        8.92,
        "场景设置：节点 A、B 均支持 math（capacity=1, delay=4s）；T1(deadline=10) 与 T2(deadline=12) 并发执行并唯一交付",
        ha="center",
        va="center",
        fontsize=9.3,
        color=C_MUTED,
    )

    lanes = [
        (1.75, "请求方 / 仿真器", C_PURPLE, C_PURPLE_BG),
        (5.05, "AgentSwitch 控制面", C_NAVY, C_BLUE_BG),
        (8.15, "节点 A (math, cap=1)", C_TEAL, C_TEAL_BG),
        (10.85, "节点 B (math, cap=1)", C_BLUE, C_BLUE_BG),
    ]
    top_y = 8.12
    bot_y = 0.78
    for lx, title, ec, fc in lanes:
        draw_box(ax, lx - 1.08, top_y, 2.16, 0.50, fc=fc, ec=ec, lw=1.5, radius=0.08, zorder=4)
        ax.text(lx, top_y + 0.25, title, ha="center", va="center", fontsize=9.2, fontweight="bold", color=ec, zorder=5)
        ax.plot([lx, lx], [top_y, bot_y], color="#94A3B8", lw=1.2, ls="--", zorder=1)

    ax.text(0.36, top_y + 0.25, "时刻", ha="center", va="center", fontsize=9.0, fontweight="bold", color=C_MUTED)
    ax.plot([0.36, 0.36], [top_y, bot_y], color="#CBD5E1", lw=1.0, zorder=1)

    def mark_time(y: float, label: str, color: str = C_SLATE):
        ax.scatter([0.36], [y], color=color, s=26, zorder=4)
        ax.text(0.50, y, label, ha="left", va="center", fontsize=8.4, fontweight="bold", color=color, zorder=5)

    def seq_msg(x1, x2, y, label, *, color=C_NAVY, ls="-", dy=0.08, fontsize=8.2, weight="normal", label_x=None):
        draw_arrow(ax, x1, y, x2, y, color=color, lw=1.6, ls=ls, mutation_scale=12, zorder=4)
        mid = (x1 + x2) / 2 if label_x is None else label_x
        ax.text(
            mid,
            y + dy,
            label,
            ha="center",
            va="bottom",
            fontsize=fontsize,
            fontweight=weight,
            color=color,
            zorder=6,
            bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.90),
        )

    def phase_band(y_hi, y_lo, title, fc="#F8FAFC", ec="#E2E8F0"):
        ax.add_patch(Rectangle((0.86, y_lo), 11.15, y_hi - y_lo, fc=fc, ec=ec, lw=0.8, zorder=0))
        ax.text(12.15, (y_hi + y_lo) / 2, title, ha="left", va="center",
                fontsize=8.1, fontweight="bold", color=C_MUTED, zorder=4)

    phase_band(7.96, 6.22, "阶段 1\n注册与\n能力发现", fc="#F8FAFC")
    phase_band(6.14, 3.92, "阶段 2\n请求接续\n并发占用", fc="#F0F9FF")
    phase_band(3.84, 1.80, "阶段 3\n回执校验\n释放交付", fc="#F0FDFA")
    phase_band(1.72, 0.88, "阶段 4\n快照核验", fc="#FAF5FF")

    x_req, x_sw, x_a, x_b = [l[0] for l in lanes]

    # Activation bars
    ax.add_patch(Rectangle((x_a - 0.11, 3.44), 0.22, 5.42 - 3.44, fc="#99F6E4", ec=C_TEAL, lw=1.2, zorder=3))
    ax.text(x_a + 0.18, 4.90, "T1 执行 (4s)\nbusy[A]=1/1", ha="left", va="center",
            fontsize=7.5, fontweight="bold", color=C_TEAL, zorder=5,
            bbox=dict(boxstyle="round,pad=0.12", fc="#F0FDFA", ec="none", alpha=0.85))

    ax.add_patch(Rectangle((x_b - 0.11, 2.34), 0.22, 4.18 - 2.34, fc="#BFDBFE", ec=C_BLUE, lw=1.2, zorder=3))
    ax.text(x_b + 0.18, 3.24, "T2 执行 (4s)\nbusy[B]=1/1", ha="left", va="center",
            fontsize=7.5, fontweight="bold", color=C_BLUE, zorder=5,
            bbox=dict(boxstyle="round,pad=0.12", fc="#EFF6FF", ec="none", alpha=0.85))

    # Stage 1: Register A & B, Discover
    mark_time(7.66, "t=0")
    seq_msg(x_a, x_sw, 7.66, 'register(A: skills=["math"], cap=1, delay=4)', color=C_TEAL, dy=0.07)
    seq_msg(x_b, x_sw, 7.22, 'register(B: skills=["math"], cap=1, delay=4)', color=C_BLUE, dy=0.07)
    seq_msg(x_req, x_sw, 6.78, 'discover(skill="math", target=null)', color=C_PURPLE, dy=0.07)
    seq_msg(x_sw, x_req, 6.38, '[["found", ["A", "B"]]]  （按 ID 升序）', color=C_NAVY, ls="--", dy=0.07, weight="bold")

    # Stage 2: Request T1 -> start T1@A; Request T2 -> start T2@B
    mark_time(5.82, "t=1", C_NAVY)
    seq_msg(x_req, x_sw, 5.82, 'request(T1: math, deadline=10)', color=C_PURPLE, dy=0.07, weight="bold")
    seq_msg(x_sw, x_a - 0.11, 5.42, '[["start", "T1", "A"]]  （记账 cost(A)）', color=C_TEAL, dy=0.07, weight="bold")
    draw_pill_label(ax, x_sw + 0.10, 5.04, 'active={"T1":"A"} | busy[A]=1/1',
                    fc="white", ec=C_TEAL_BORDER, tc=C_TEAL, fontsize=7.5, ha="center")

    mark_time(4.56, "t=2", C_BLUE)
    seq_msg(x_req, x_sw, 4.56, 'request(T2: math, deadline=12)', color=C_PURPLE, dy=0.07, weight="bold")
    seq_msg(x_sw, x_b - 0.11, 4.18, '[["start", "T2", "B"]]  （A 满载，改选空闲 B，记账 cost(B)）',
            color=C_BLUE, dy=0.07, weight="bold", fontsize=8.0, label_x=(x_sw + x_b) / 2 + 0.25)

    # Stage 3: Done T1@A -> Result T1; Done T2@B -> Result T2
    mark_time(3.44, "t=5", C_TEAL)
    seq_msg(x_a - 0.11, x_sw, 3.44, 'done(id="T1", agent="A")', color=C_TEAL, dy=0.07)
    draw_pill_label(ax, x_sw + 1.05, 3.12, '校验 active["T1"]=="A" 且 5<10 [通过] → 释放 A',
                    fc="#ECFDF5", ec=C_TEAL_BORDER, tc=C_TEAL, fontsize=7.5, weight="bold")
    seq_msg(x_sw, x_req, 2.74, '[["result", "T1"]]  （唯一交付）', color=C_TEAL, ls="--", dy=0.07, weight="bold")

    mark_time(2.34, "t=6", C_BLUE)
    seq_msg(x_b - 0.11, x_sw, 2.34, 'done(id="T2", agent="B")', color=C_BLUE, dy=0.07)
    seq_msg(x_sw, x_req, 1.96, '[["result", "T2"]]  （释放 B，并发交付）',
            color=C_BLUE, ls="--", dy=0.07, weight="bold", fontsize=8.0)

    # Stage 4: Snapshot
    mark_time(1.44, "t=7", C_PURPLE)
    seq_msg(x_req, x_sw, 1.44, 'snapshot()', color=C_PURPLE, dy=0.06)
    seq_msg(x_sw, x_req, 1.02, '{"online":["A","B"], "waiting":[], "active":{}}',
            color=C_NAVY, ls="--", dy=0.06, fontsize=7.7, weight="bold")

    # Bottom summary note
    draw_box(ax, 0.36, 0.14, 12.50, 0.46, fc=C_SLATE_BG, ec=C_SLATE_BORDER, lw=1.0, radius=0.06, zorder=3)
    ax.text(
        6.61,
        0.37,
        "正常路径关键验证：注册与能力发现含忙节点且按 ID 升序；A / B 并发位独立占用与释放；"
        "回执核验归属与截止时刻（t < deadline）后唯一交付；终态快照确认 active 为空。",
        ha="center",
        va="center",
        fontsize=8.2,
        color=C_SLATE,
        zorder=4,
    )

    out = RESULTS_DIR / "diagram_seq_normal.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Diagram 3: Fault Rerouting & Stale Receipt Handling Sequence (PRD Fig 2 / Case 30)
# ---------------------------------------------------------------------------
def build_seq_fault_diagram() -> Path:
    fig, ax = plt.subplots(figsize=(13.4, 9.2))
    ax.set_xlim(0, 13.4)
    ax.set_ylim(0, 9.8)
    ax.axis("off")

    ax.text(
        6.7,
        9.48,
        "AgentSwitch 故障改路与过期回执处理时序图（对应 PRD 图 2 / 公开用例 30）",
        ha="center",
        va="center",
        fontsize=14.6,
        fontweight="bold",
        color=C_NAVY,
    )
    ax.text(
        6.7,
        9.12,
        "场景设置：A、B 均支持 math（cap=1, delay=4s）；T1 截止时刻 deadline=10s，t=3 时 A 离线触发改派 B，t=5 时拦截 A 的滞留旧回执",
        ha="center",
        va="center",
        fontsize=9.2,
        color=C_MUTED,
    )

    lanes = [
        (1.75, "请求方 / 仿真器", C_PURPLE, C_PURPLE_BG),
        (4.95, "AgentSwitch 控制面", C_NAVY, C_BLUE_BG),
        (7.80, "节点 A (math, cap=1)", C_AMBER, C_AMBER_BG),
        (10.35, "节点 B (math, cap=1)", C_TEAL, C_TEAL_BG),
    ]
    top_y = 8.32
    bot_y = 0.88
    for idx, (lx, title, ec, fc) in enumerate(lanes):
        draw_box(ax, lx - 1.04, top_y, 2.08, 0.50, fc=fc, ec=ec, lw=1.5, radius=0.08, zorder=4)
        ax.text(lx, top_y + 0.25, title, ha="center", va="center", fontsize=9.1, fontweight="bold", color=ec, zorder=5)
        if idx == 2:
            ax.plot([lx, lx], [top_y, 5.42], color=C_AMBER, lw=1.4, ls="--", zorder=1)
            ax.plot([lx, lx], [5.42, bot_y], color="#CBD5E1", lw=1.1, ls=":", zorder=1)
        else:
            ax.plot([lx, lx], [top_y, bot_y], color="#94A3B8", lw=1.2, ls="--", zorder=1)

    ax.text(0.34, top_y + 0.25, "时刻", ha="center", va="center", fontsize=9.0, fontweight="bold", color=C_MUTED)
    ax.plot([0.34, 0.34], [top_y, bot_y], color="#CBD5E1", lw=1.0, zorder=1)

    draw_box(ax, 11.48, top_y, 1.72, 0.50, fc=C_SLATE_BG, ec=C_SLATE_BORDER, lw=1.2, radius=0.08, zorder=4)
    ax.text(12.34, top_y + 0.25, "会话与计费状态", ha="center", va="center",
            fontsize=8.6, fontweight="bold", color=C_SLATE, zorder=5)

    def mark_time(y: float, label: str, color: str = C_SLATE):
        ax.scatter([0.34], [y], color=color, s=28, zorder=4)
        ax.text(0.48, y, label, ha="left", va="center", fontsize=8.4, fontweight="bold", color=color, zorder=5)

    def seq_msg(x1, x2, y, label, *, color=C_NAVY, ls="-", dy=0.08, fontsize=8.1, weight="normal", label_x=None):
        draw_arrow(ax, x1, y, x2, y, color=color, lw=1.65, ls=ls, mutation_scale=12, zorder=4)
        mid = (x1 + x2) / 2 if label_x is None else label_x
        ax.text(
            mid,
            y + dy,
            label,
            ha="center",
            va="bottom",
            fontsize=fontsize,
            fontweight=weight,
            color=color,
            zorder=6,
            bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.92),
        )

    def status_card(y_center: float, text: str, fc: str, ec: str, tc: str):
        draw_box(ax, 11.48, y_center - 0.38, 1.72, 0.76, fc=fc, ec=ec, lw=1.1, radius=0.07, zorder=4)
        ax.text(12.34, y_center, text, ha="center", va="center",
                fontsize=7.4, color=tc, fontweight="bold", linespacing=1.30, zorder=5)

    # Event bands
    ax.add_patch(Rectangle((0.84, 7.22), 10.50, 0.94, fc="#F8FAFC", ec="#E2E8F0", lw=0.7, zorder=0))
    ax.add_patch(Rectangle((0.84, 6.02), 10.50, 1.12, fc="#FFFBEB", ec="#FDE68A", lw=0.8, zorder=0))
    ax.add_patch(Rectangle((0.84, 4.18), 10.50, 1.74, fc="#FEF2F2", ec="#FECACA", lw=1.0, zorder=0))
    ax.add_patch(Rectangle((0.84, 2.86), 10.50, 1.24, fc="#FFF7ED", ec="#FED7AA", lw=1.0, zorder=0))
    ax.add_patch(Rectangle((0.84, 0.98), 10.50, 1.80, fc="#F0FDFA", ec="#99F6E4", lw=1.0, zorder=0))

    x_req, x_sw, x_a, x_b = [l[0] for l in lanes]

    # Activation bars
    ax.add_patch(Rectangle((x_a - 0.11, 5.42), 0.22, 6.32 - 5.42, fc="#FDE68A", ec=C_AMBER, lw=1.2, zorder=3))
    ax.plot([x_a - 0.20, x_a + 0.20], [5.42 - 0.16, 5.42 + 0.16], color=C_RED, lw=2.6, zorder=6)
    ax.plot([x_a - 0.20, x_a + 0.20], [5.42 + 0.16, 5.42 - 0.16], color=C_RED, lw=2.6, zorder=6)
    ax.text(x_a + 0.26, 5.42, "A 离线停服", ha="left", va="center", fontsize=7.8, fontweight="bold", color=C_RED, zorder=6)

    ax.add_patch(Rectangle((x_b - 0.11, 2.46), 0.22, 4.46 - 2.46, fc="#99F6E4", ec=C_TEAL, lw=1.2, zorder=3))
    ax.text(x_b + 0.16, 3.46, "T1 重派\n执行 (4s)\nbusy=1/1", ha="left", va="center",
            fontsize=7.4, fontweight="bold", color=C_TEAL, zorder=5)

    # t=0: Register A & B
    mark_time(7.84, "t=0")
    seq_msg(x_a, x_sw, 7.86, 'register(A: math, cap=1, delay=4)', color=C_AMBER, dy=0.06)
    seq_msg(x_b, x_sw, 7.42, 'register(B: math, cap=1, delay=4)', color=C_TEAL, dy=0.06)
    status_card(7.68, "online: [A, B]\nactive: {}\n累计费用: 0", C_SLATE_BG, C_SLATE_BORDER, C_SLATE)

    # t=1: Request T1 -> start T1@A
    mark_time(6.82, "t=1", C_AMBER)
    seq_msg(x_req, x_sw, 6.82, 'request(T1: math, deadline=10)', color=C_PURPLE, dy=0.07, weight="bold")
    seq_msg(x_sw, x_a - 0.11, 6.32, '[["start", "T1", "A"]]  （首次派发，预计 t=5 完成）',
            color=C_AMBER, dy=0.07, weight="bold", fontsize=8.0)
    status_card(6.58, 'active: {T1: A}\nbusy[A]=1/1\n费用: +cost(A)', C_AMBER_BG, C_AMBER_BORDER, C_AMBER)

    # t=3: A offline -> clear ownership, reroute to B
    mark_time(5.42, "t=3", C_RED)
    seq_msg(x_a - 0.18, x_sw, 5.42, 'offline(id="A")  （节点 A 中断）', color=C_RED, dy=0.08, weight="bold")
    draw_pill_label(
        ax,
        x_sw + 0.15,
        4.96,
        '移除在线节点 A → 清除归属，T1 退回等待队列 → 立即改派 B',
        fc="white",
        ec=C_RED_BORDER,
        tc=C_RED,
        fontsize=7.6,
        weight="bold",
    )
    seq_msg(x_sw, x_b - 0.11, 4.46, '[["start", "T1", "B"]]  （故障改路，预计 t=7 完成）',
            color=C_TEAL, dy=0.07, weight="bold", fontsize=8.0, label_x=(x_sw + x_b) / 2 + 0.15)
    status_card(4.96, 'active: {T1: B}\n二次计费!\n费用: c(A)+c(B)', C_RED_BG, C_RED_BORDER, C_RED)

    # t=5: Stale receipt from A -> silently ignored
    mark_time(3.66, "t=5", C_RED)
    seq_msg(x_a, x_sw + 0.24, 3.66, 'done(id="T1", agent="A")  [滞留旧回执]',
            color=C_RED, ls=":", dy=0.10, weight="bold", fontsize=8.0, label_x=(x_a + x_sw) / 2 + 0.20)
    # Red intercept X cleanly positioned right at arrow head (below text baseline)
    ax.plot([x_sw + 0.05, x_sw + 0.23], [3.57, 3.75], color=C_RED, lw=2.3, zorder=7)
    ax.plot([x_sw + 0.05, x_sw + 0.23], [3.75, 3.57], color=C_RED, lw=2.3, zorder=7)
    draw_pill_label(
        ax,
        x_sw + 0.35,
        3.16,
        '核验 active.get("T1") == "B" ≠ "A"  →  静默忽略，返回 []（不交付、不释放 B）',
        fc="#FEF2F2",
        ec=C_RED_BORDER,
        tc=C_RED,
        fontsize=7.6,
        weight="bold",
    )
    status_card(3.46, '返回动作: []\nactive 仍为 {T1:B}\nB 继续执行', "#FFF7ED", C_AMBER_BORDER, C_AMBER)

    # t=7: Valid receipt from B -> unique delivery + release + snapshot
    mark_time(2.46, "t=7", C_TEAL)
    seq_msg(x_b - 0.11, x_sw, 2.46, 'done(id="T1", agent="B")  [有效回执]',
            color=C_TEAL, dy=0.07, weight="bold")
    draw_pill_label(
        ax,
        x_sw + 1.15,
        2.10,
        '核验 active["T1"]=="B" 且 7 < deadline(10) [通过] → 释放 B',
        fc="#ECFDF5",
        ec=C_TEAL_BORDER,
        tc=C_TEAL,
        fontsize=7.5,
        weight="bold",
    )
    seq_msg(x_sw, x_req, 1.72, '[["result", "T1"]]  （唯一交付）', color=C_TEAL, ls="--", dy=0.07, weight="bold")
    seq_msg(x_req, x_sw, 1.38, 'snapshot()', color=C_PURPLE, dy=0.05, fontsize=7.8)
    seq_msg(x_sw, x_req, 1.06, '{"online":["B"], "waiting":[], "active":{}}',
            color=C_NAVY, ls="--", dy=0.05, fontsize=7.6, weight="bold")
    status_card(1.88, '唯一交付 T1 [成功]\nbusy[B]: 1→0\n总费用: c(A)+c(B)', C_TEAL_BG, C_TEAL_BORDER, C_TEAL)

    # Bottom summary banner
    draw_box(ax, 0.34, 0.14, 12.86, 0.58, fc=C_SLATE_BG, ec=C_SLATE_BORDER, lw=1.1, radius=0.06, zorder=3)
    ax.text(
        6.77,
        0.43,
        "故障恢复与一致性保障：① 归属核验阻断滞留旧回执（t=5 返回 []），防止重复交付与误释放新节点；\n"
        "② 独立计费遵循每次 start 立即扣费原则，总成本为 cost(A) + cost(B)，在单位成功成本指标 C 中如实量化故障重试代价。",
        ha="center",
        va="center",
        fontsize=8.1,
        color=C_SLATE,
        linespacing=1.35,
        zorder=4,
    )

    out = RESULTS_DIR / "diagram_seq_fault.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


def main() -> None:
    setup_matplotlib()
    paths = [
        build_architecture_diagram(),
        build_seq_normal_diagram(),
        build_seq_fault_diagram(),
    ]
    for p in paths:
        print(f"Generated: {p}")


if __name__ == "__main__":
    main()
