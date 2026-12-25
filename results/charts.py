"""生成可在浏览器中直接打开的 SVG 图表，无需安装绘图库。"""
from html import escape
from math import ceil

INK, MUTED, GRID = "#162d45", "#405971", "#d5dfe8"
COLORS = ("#3366ad", "#ad550d", "#7749a0", "#007867")
DASH = ("11 5", "3 5", "13 4 3 4", "none")
TITLES = {
    "arrival": ("请求到达率与按时完成率", "到达率（请求/秒）", "按时完成率（%）"),
    "nodes": ("节点数量与平均服务时延", "节点数（个）", "平均服务时延（秒）"),
    "fault": ("节点故障比例与完成率", "故障节点比例（%）", "完成率（%）"),
    "cost": ("不同调度策略的单位成功任务成本", "调度策略", "单位成功成本（费用单位/任务）"),
}


def chart(name, rows, modes, path):
    title, xlabel, ylabel = TITLES[name]
    bar = name == "cost"
    height = 625 if bar else 710
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 {height}" width="1040" height="{height}">',
           f'<title>{title}</title>', '<rect width="100%" height="100%" fill="white"/>',
           '<g font-family="Arial, Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif">']

    def label(x, y, s, size=20, anchor="middle", color=INK, bold=False, rotate=False):
        turn = f'transform="rotate(-90 {x} {y})"' if rotate else ""
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" '
                   f'font-size="{size}" font-weight="{700 if bold else 400}" {turn}>{escape(str(s))}</text>')

    def series(i, points):
        color = COLORS[i]
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" '
                   f'stroke-width="3.5" stroke-dasharray="{DASH[i]}"/>')
        for x, y in points:
            svg.append(f'<g transform="translate({x:.2f},{y:.2f})" fill="white" stroke="{color}" stroke-width="3">')
            svg.append(('<circle r="6"/>', '<path d="M0 -7 L7 6 H-7 Z"/>',
                        '<rect x="-5" y="-5" width="10" height="10"/>',
                        f'<path d="M0 -6 L6 0 L0 6 L-6 0 Z" fill="{color}"/>')[i])
            svg.append('</g>')

    label(520, 39, title, 29, bold=True)
    left, right, top, bottom = 115, 985, 115, 465 if bar else 373
    metric = {"cost": "unit_cost", "nodes": "mean_latency_s"}.get(name, "rate_pct")
    values = {(r["mode"], r["x"]): r for r in rows}
    xs = sorted({r["x"] for r in rows})
    valid = [r[metric] for r in rows if r[metric] is not None]
    if metric == "rate_pct":
        step, lower, upper = 10, max(0, int(min(valid) // 10) * 10 - 10), 100
    else:
        step, lower = (1 if bar else 2), 0
        upper = max(step, ceil(max(valid, default=0) * 1.07 / step) * step)

    def ypos(value):
        return bottom - (value - lower) / (upper - lower) * (bottom - top)

    label(30, (top + bottom) / 2, ylabel, 20, rotate=True)
    for tick in range(lower, upper + 1, step):
        y = ypos(tick)
        label(left - 16, y + 6, tick, 19, "end", MUTED)
        svg.append(f'<path d="M{left} {y} H{right}" stroke="{GRID}" stroke-width="1.6"/>')
    svg.append(f'<path d="M{left} {top} V{bottom} H{right}" stroke="{MUTED}" fill="none"/>')
    label(550, bottom + 66, xlabel, 21, bold=True)
    if bar:
        for i, mode in enumerate(modes):
            key = 95 + 240 * i
            svg.append(f'<rect x="{key+11}" y="67" width="26" height="16" fill="{COLORS[i]}"/>')
            label(key + 51, 83, mode, 21, "start", bold=True)
        for i, mode in enumerate(modes):
            row = values[mode, xs[0]]
            x = left + (i + .5) * (right - left) / len(modes)
            unit = row[metric]
            label(x, bottom + 31, mode, 21, bold=True)
            if unit is None:
                label(x, bottom - 15, "无可用数据")
                continue
            y = ypos(unit)
            svg.append(f'<rect x="{x-59}" y="{y}" width="118" height="{bottom-y}" fill="{COLORS[i]}"/>')
            label(x, y - 10, f"{unit:.4f}", 22, bold=True)
            label(x, bottom - 18, f"{row['total_cost']} ÷ {row['success']}", 19, color="white", bold=True)
        label(520, 585, "混合业务组 8，600 个请求，种子 42。柱内为总派发费用 ÷ 按时成功数，含失败和重试费用。", 18, color=MUTED)
    else:
        xx = [left + 10 + (x-xs[0]) / (xs[-1]-xs[0]) * (right-left-20) for x in xs]
        for x, pos in zip(xs, xx):
            label(pos, bottom + 30, f"{x:g}")
        for i, mode in enumerate(modes):
            key = 95 + 240 * i
            series(i, [(key, 76), (key + 38, 76)])
            label(key + 51, 83, mode, 21, "start", bold=True)
            segment = []
            for x, pos in zip(xs, xx):
                v = values[mode, x][metric]
                if v is None:
                    if segment:
                        series(i, segment)
                    segment = []
                else:
                    segment.append((pos, ypos(v)))
            if segment:
                series(i, segment)
        # 曲线接近时可直接按表中数值比较。节点实验同时列出成功率。
        caption = "平均时延（秒） / 成功率" if name == "nodes" else ylabel
        label(45, 484, caption, 19, "start", bold=True)
        start = 265 if name == "nodes" else 195
        centers = [start + (j+.5) * (1000-start) / len(xs) for j in range(len(xs))]
        for pos, x in zip(centers, xs):
            label(pos, 484, f"{x:g}", 19, bold=True)
        for i, mode in enumerate(modes):
            y = 495 + 41 * i
            bg = "#e3f3ef" if mode == "custom" else ("#eef3f8" if i%2 == 0 else "#f8fafc")
            svg.append(f'<rect x="35" y="{y}" width="970" height="40" fill="{bg}"/>')
            label(46, y+27, mode, 19, "start", COLORS[i], True)
            for pos, x in zip(centers, xs):
                row = values[mode, x]
                rate = row["rate_pct"]
                v = row[metric]
                txt = f"{rate:.2f}"
                if name == "nodes":
                    txt = f"{v:.2f} / {rate:.2f}%" if v is not None else "— / 0.00%"
                label(pos, y+27, txt, 18)
        note = {"arrival":"24 个节点，600 个请求。调整到达时刻时，每个任务的允许时长保持不变。",
                "nodes":"平均到达率为 5 请求/秒，时延只统计按时成功的任务，包含排队时间。",
                "fault":"共 24 个节点，第 30 秒同时下线指定节点，之后不恢复。平均到达率为 5 请求/秒。"}[name]
        label(520, 692, note, 18, color=MUTED)
    svg.append('</g></svg>')
    path.write_text("\n".join(svg) + "\n", encoding="utf-8", newline="\n")


def draw(rows, folder, modes):
    folder.mkdir(exist_ok=True)
    for index, name in enumerate(TITLES, 1):
        subset = [r for r in rows if r["experiment"] == name]
        chart(name, subset, modes, folder / f"{index:02}_{name}.svg")
