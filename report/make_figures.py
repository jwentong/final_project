"""生成报告插图：系统架构图、成功交换时序图、故障恢复时序图。"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)
FONT = "C:/Windows/Fonts/msyh.ttc"


def f(size):
    return ImageFont.truetype(FONT, size)


def box(d, xy, text, fill, outline="#334155", fs=14, radius=8):
    d.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=2)
    x0, y0, x1, y1 = xy
    lines = text.split("\n")
    th = fs + 6
    top = y0 + (y1 - y0 - th * len(lines)) / 2
    for i, line in enumerate(lines):
        w = d.textlength(line, font=f(fs))
        d.text((x0 + (x1 - x0 - w) / 2, top + i * th), line, fill="#111827", font=f(fs))


def arrow(d, p1, p2, color="#475569", width=2, label=None, fs=12, label_dy=-18):
    d.line([p1, p2], fill=color, width=width)
    import math
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    L = 10
    d.polygon([p2,
               (p2[0] - L * math.cos(ang - 0.45), p2[1] - L * math.sin(ang - 0.45)),
               (p2[0] - L * math.cos(ang + 0.45), p2[1] - L * math.sin(ang + 0.45))], fill=color)
    if label:
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + label_dy
        w = d.textlength(label, font=f(fs))
        d.text((mx - w / 2, my), label, fill="#1f2937", font=f(fs))


def architecture():
    img = Image.new("RGB", (1440, 720), "white")
    d = ImageDraw.Draw(img)
    d.text((40, 20), "AgentSwitch 系统架构与电话交换原理对照", fill="#111827", font=f(22))
    d.text((40, 54), "左侧为数字程控电话交换的经典功能分解，右侧为本项目的应用层任务交换实现", fill="#6b7280", font=f(13))

    # 左：电话交换
    d.text((50, 95), "数字程控电话交换（实验四对照）", fill="#1d4ed8", font=f(16))
    box(d, (50, 140, 250, 200), "主叫话机\n拨号 / 摘机", "#dbeafe")
    box(d, (50, 240, 250, 300), "号码分析与信令\nDIGIT / 权限 / 路由", "#dbeafe")
    box(d, (50, 340, 250, 400), "接续控制\n呼叫状态机", "#dbeafe")
    box(d, (50, 440, 250, 500), "话路交换\nT-S 时隙 / 中继", "#dbeafe")
    box(d, (50, 540, 250, 600), "被叫话机与话单\n应答 / 计费 / 释放", "#dbeafe")
    for y1, y2 in [(200, 240), (300, 340), (400, 440), (500, 540)]:
        arrow(d, (150, y1), (150, y2))

    # 右：AgentSwitch
    d.text((1060, 95), "AgentSwitch（期末项目）", fill="#b91c1c", font=f(16))
    box(d, (1060, 140, 1360, 200), "仿真器 / 操作台\n生成事件、推进时钟", "#fee2e2")
    box(d, (1060, 240, 1360, 300), "事件—动作协议\nstep(event) / snapshot()", "#fee2e2")
    box(d, (1060, 340, 1360, 420), "Switch 核心\n注册表 · 能力索引 · 等待队列\n并发位 · 前驱依赖 · 超时取消", "#fee2e2")
    box(d, (1060, 460, 1360, 520), "选路策略\nstatic / random / round_robin\nleast_load / custom", "#fee2e2")
    box(d, (1060, 560, 1360, 620), "Agent 节点池\n技能 / 容量 / 时延 / 费用", "#fee2e2")
    for y1, y2 in [(200, 240), (300, 340), (420, 460), (520, 560)]:
        arrow(d, (1210, y1), (1210, y2), color="#b91c1c")

    # 对照映射
    d.text((320, 110), "概念映射（控制面与资源面）", fill="#111827", font=f(15))
    pairs = [
        ("号码 / 号码表", "节点 ID / 能力索引"),
        ("信令 DIGIT / 振铃", "事件 register / request / done"),
        ("接续与路由选择", "start 动作 + 五种选路策略"),
        ("话路与时隙占用", "节点并发位 busy < capacity"),
        ("挂机 / 释放话路", "result / expire / cancelled"),
        ("话单与计费", "仿真器独立统计费用与指标"),
    ]
    for i, (left, right) in enumerate(pairs):
        y = 155 + i * 65
        box(d, (310, y, 590, y + 44), left, "#f1f5f9", fs=13)
        box(d, (670, y, 1010, y + 44), right, "#fef2f2", fs=13)
        arrow(d, (590, y + 22), (668, y + 22), color="#64748b", width=2, label_dy=-16)

    # 底层分工
    box(d, (50, 645, 1380, 700),
        "底层分组传输：TCP/IP 可靠字节流、进程隔离、4 秒响应与 64 KiB 限制    |    "
        "应用层任务调度：能力匹配、并发容量、依赖汇合、截止期与成本优化",
        "#f8fafc", outline="#94a3b8", fs=13)
    img.save(OUT / "architecture.png")


def sequence(title, participants, messages, path, height=620):
    """messages: (from_idx, to_idx, label, note)；note 统一放在右侧注释列。"""
    img = Image.new("RGB", (1400, height), "white")
    d = ImageDraw.Draw(img)
    d.text((40, 20), title, fill="#111827", font=f(21))
    n = len(participants)
    xs = [110 + i * 310 for i in range(n)]
    bottom = height - 55
    for x, name in zip(xs, participants):
        box(d, (x - 100, 65, x + 100, 103), name, "#e2e8f0", fs=14)
        d.line([(x, 103), (x, bottom)], fill="#94a3b8", width=2)
    d.text((1150, 112), "说明", fill="#6b7280", font=f(13))
    y = 155
    gap = (bottom - y) / max(1, len(messages))
    for idx, (a, b, label, note) in enumerate(messages):
        yy = y + idx * gap
        x1, x2 = xs[a], xs[b]
        col = "#b91c1c" if a == b else "#1d4ed8"
        if a == b:
            d.line([(x1, yy), (x1 + 45, yy), (x1 + 45, yy + 18), (x1, yy + 18)],
                   fill=col, width=2)
            arrow(d, (x1 + 20, yy + 18), (x1, yy + 18), color=col, width=2)
        else:
            arrow(d, (x1, yy), (x2, yy), color=col, width=2)
        w = d.textlength(label, font=f(13))
        d.text(((x1 + x2) / 2 - w / 2, yy - 22), label, fill="#111827", font=f(13))
        if note:
            d.text((1150, yy - 10), note, fill="#6b7280", font=f(12))
    img.save(path)


def main():
    architecture()
    sequence(
        "图 2　一次成功交换时序图",
        ["仿真器 / 操作台", "Switch", "Agent A", "Agent B"],
        [
            (0, 1, "register(A), register(B)", "建立注册表与能力索引"),
            (0, 1, "request(T1, math, deadline=20)", "进入等待队列"),
            (1, 2, "start(T1, A)", "能力匹配、busy<capacity、deadline 可行"),
            (2, 1, "done(T1, A)", "t = now + delay"),
            (1, 0, "result(T1)", "核对 running[T1]==A，释放并发位"),
            (0, 1, "snapshot()", "online/waiting/active 只读快照"),
        ],
        OUT / "success_sequence.png", 520)

    sequence(
        "图 3　节点故障恢复时序图",
        ["仿真器 / 操作台", "Switch", "Agent A", "Agent B"],
        [
            (0, 1, "register(A), register(B)", ""),
            (0, 1, "request(T1, math)", ""),
            (1, 2, "start(T1, A)", "T1 在 A 执行"),
            (0, 1, "offline(A)", "A 故障下线"),
            (1, 1, "T1 回到 waiting 队首", "不占用任何资源，立即 _schedule"),
            (1, 3, "start(T1, B)", "新执行节点，原 call 不改写"),
            (3, 1, "done(T1, B)", ""),
            (1, 0, "result(T1)", "唯一交付"),
            (2, 1, "旧 done(T1, A)", "running[T1]!=A → 返回 []"),
        ],
        OUT / "failure_sequence.png", 640)
    print("figures:", [p.name for p in sorted(OUT.glob("*.png"))])


if __name__ == "__main__":
    main()
