#!/usr/bin/env python3
"""从 results/raw 生成汇总 CSV 与四张用于报告的图（Pillow，无第三方网络依赖）。"""
from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
FIG = ROOT / "results" / "figures"
DERIVED = ROOT / "results" / "derived"
FIG.mkdir(parents=True, exist_ok=True)
DERIVED.mkdir(parents=True, exist_ok=True)

S = 2
BG = "#F6F2EA"
CARD = "#FFFDF8"
INK = "#17232D"
MUTED = "#5F707C"
FAINT = "#8B989F"
GRID = "#E8E3D9"
AXIS = "#B8B4AA"
FONT_DIR = Path("C:/Windows/Fonts")

MODES = ["random", "round_robin", "least_load", "custom"]
COLORS = {
    "random": "#E08A2E",
    "round_robin": "#9168B7",
    "least_load": "#2F7FBE",
    "custom": "#0E9772",
    "static": "#8C9AA4",
}
LABELS = {
    "random": "random · 随机",
    "round_robin": "round_robin · 轮询",
    "least_load": "least_load · 最小负载",
    "custom": "custom · 自主策略",
    "static": "static · 最小 ID",
}
MARKERS = {"random": "circle", "round_robin": "square", "least_load": "diamond", "custom": "circle"}
DASH = {"random": None, "round_robin": (18, 11), "least_load": (4, 10), "custom": None}

_fonts = {}


def font(name: str, size: int):
    key = (name, size)
    if key not in _fonts:
        path = FONT_DIR / name
        _fonts[key] = ImageFont.truetype(str(path), size * S)
    return _fonts[key]


def rgb(hex_color: str):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def mix(c1: str, c2: str, t: float) -> str:
    a, b = rgb(c1), rgb(c2)
    return "#" + "".join(f"{round(a[i] + (b[i]-a[i])*t):02X}" for i in range(3))


class Sheet:
    def __init__(self, width: int, height: int):
        self.w, self.h = width, height
        self.image = Image.new("RGB", (width * S, height * S), BG)
        self.d = ImageDraw.Draw(self.image)

    def rect(self, box, fill, radius=0, outline=None, width=1):
        self.d.rounded_rectangle(
            [round(v * S) for v in box],
            radius=round(radius * S),
            fill=fill,
            outline=outline,
            width=round(width * S),
        )

    def line(self, points, fill, width=1):
        self.d.line(
            [(round(x * S), round(y * S)) for x, y in points],
            fill=fill,
            width=round(width * S),
            joint="curve",
        )

    def text(self, x, y, text, *, fnt="msyh.ttc", size=30, fill=INK, anchor="la"):
        self.d.text((round(x * S), round(y * S)), text, font=font(fnt, size), fill=fill, anchor=anchor)

    def text_width(self, text, *, fnt="msyh.ttc", size=30):
        return self.d.textlength(text, font=font(fnt, size)) / S

    def circle(self, x, y, radius, fill, outline=None, width=1):
        self.d.ellipse(
            [round((x - radius) * S), round((y - radius) * S), round((x + radius) * S), round((y + radius) * S)],
            fill=fill,
            outline=outline,
            width=round(width * S),
        )

    def dashed(self, p1, p2, fill, width=1.5, dash=8, gap=8, vertical=False, horizontal=False):
        x1, y1 = p1
        x2, y2 = p2
        if vertical:
            y = y1
            while y < y2:
                self.line([(x1, y), (x1, min(y + dash, y2))], fill, width)
                y += dash + gap
        elif horizontal:
            x = x1
            while x < x2:
                self.line([(x, y1), (min(x + dash, x2), y1)], fill, width)
                x += dash + gap
        else:
            length = math.hypot(x2 - x1, y2 - y1)
            position = 0.0
            while position < length:
                a, b = position / length, min(position + dash, length) / length
                self.line([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a), (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)], fill, width)
                position += dash + gap

    def dashed_path(self, points, fill, width=4, dash=18, gap=11):
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            length = math.hypot(x2 - x1, y2 - y1)
            if not length:
                continue
            pos = 0.0
            while pos < length:
                end = min(pos + dash, length)
                self.line(
                    [
                        (x1 + (x2 - x1) * pos / length, y1 + (y2 - y1) * pos / length),
                        (x1 + (x2 - x1) * end / length, y1 + (y2 - y1) * end / length),
                    ],
                    fill,
                    width,
                )
                pos += dash + gap

    def marker(self, x, y, shape, color, radius=8.5, ring=CARD):
        if shape == "circle":
            self.circle(x, y, radius + 2.6, ring)
            self.circle(x, y, radius, color)
        elif shape == "square":
            r = radius * 0.92
            self.rect((x - r - 2.4, y - r - 2.4, x + r + 2.4, y + r + 2.4), ring, radius=3)
            self.rect((x - r, y - r, x + r, y + r), color, radius=2)
        elif shape == "diamond":
            for rr, fill in ((radius + 3.0, ring), (radius + 0.6, color)):
                self.d.polygon(
                    [
                        (round(x * S), round((y - rr) * S)),
                        (round((x + rr) * S), round(y * S)),
                        (round(x * S), round((y + rr) * S)),
                        (round((x - rr) * S), round(y * S)),
                    ],
                    fill=fill,
                )

    def save(self, path: Path):
        out = self.image.resize((self.w, self.h), Image.Resampling.LANCZOS)
        out.save(path, "PNG", optimize=True)
        return out


def nice_ticks(lo: float, hi: float, target=6):
    span = hi - lo
    raw = span / target
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    start = math.ceil(lo / step) * step
    values = []
    value = start
    while value <= hi + step * 1e-9:
        values.append(round(value, 10))
        value += step
    decimals = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
    return values, decimals


def header(sheet: Sheet, kicker: str, title: str, subtitle: str, *, page: str):
    sheet.rect((82, 69, 132, 76), "#0E9772", radius=3)
    sheet.text(150, 59, kicker, fnt="consolab.ttf", size=22, fill="#0B7660")
    sheet.text(82, 104, title, fnt="msyhbd.ttc", size=59, fill=INK)
    sheet.text(84, 197, subtitle, fnt="msyh.ttc", size=29, fill=MUTED)
    sheet.text(1718, 75, page, fnt="consolab.ttf", size=21, fill=FAINT, anchor="ra")


def legend(sheet: Sheet, y: int, modes=MODES, *, right_note=""):
    x = 86
    for mode in modes:
        color = COLORS[mode]
        sheet.line([(x, y + 16), (x + 48, y + 16)], color, 5)
        sheet.marker(x + 24, y + 16, MARKERS[mode], color, radius=7.2)
        sheet.text(x + 60, y + 1, LABELS[mode], fnt="msyh.ttc", size=25, fill=INK)
        x += 60 + sheet.text_width(LABELS[mode], size=25) + 45
    if right_note:
        sheet.text(1718, y + 3, right_note, fnt="msyh.ttc", size=23, fill=FAINT, anchor="ra")


def chart_card(sheet: Sheet, top=332, bottom=1012):
    sheet.rect((75, top + 7, 1726, bottom + 8), "#E9E3D7", radius=30)
    sheet.rect((75, top, 1725, bottom), CARD, radius=30, outline="#E7E0D4", width=1)


def footnote(sheet: Sheet, text: str, page: str = ""):
    sheet.text(86, sheet.h - 64, text, fnt="msyh.ttc", size=21, fill=FAINT)
    if page:
        sheet.text(1716, sheet.h - 62, page, fnt="consolab.ttf", size=19, fill=FAINT, anchor="ra")


def axes(sheet: Sheet, *, left, right, top, bottom, x_ticks, x_positions, y_ticks, decimals_y,
         x_labels=None, label_x_axis="", label_y_axis="", grid_x=True):
    # horizontal grid
    for value in y_ticks:
        y = bottom - (value - y_ticks[0]) / (y_ticks[-1] - y_ticks[0]) * (bottom - top)
        sheet.line([(left, y), (right, y)], GRID, 1.4)
        label = f"{value:.{decimals_y}f}"
        sheet.text(left - 22, y, label, fnt="msyh.ttc", size=25, fill=MUTED, anchor="rm")
    if grid_x:
        for x in x_positions:
            sheet.dashed((x, top), (x, bottom), "#EEE9DF", width=1.2, dash=4, gap=8, vertical=True)
    sheet.line([(left, bottom), (right, bottom)], AXIS, 1.8)
    if x_labels:
        for x_pos, lab in zip(x_positions, x_labels):
            sheet.text(x_pos, bottom + 20, lab, fnt="msyh.ttc", size=24, fill=MUTED, anchor="ma")
    sheet.text((left + right) / 2, bottom + 76, label_x_axis, fnt="msyh.ttc", size=28, fill=INK, anchor="ma")
    sheet.text(left, top - 51, label_y_axis, fnt="msyhbd.ttc", size=26, fill=INK)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def load(name):
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def mean_std(values):
    return statistics.mean(values), (statistics.stdev(values) if len(values) > 1 else 0.0)


# ---------------------------------------------------------------------------
# 图 1：到达率—按时完成率
# ---------------------------------------------------------------------------

def figure1():
    data = load("fig1_arrival_rate.json")
    runs = data["runs"]
    rates = data["parameters"]["arrival_rates_rps"]
    rows = []
    for rate in rates:
        for mode in MODES:
            subset = [r for r in runs if r["label"]["arrival_rate"] == rate and r["mode"] == mode]
            values = [r["metrics"]["rate"] * 100 for r in subset]
            mean = statistics.mean(values)
            sd = statistics.stdev(values) if len(values) > 1 else 0.0
            rows.append({"arrival_rate_rps": rate, "mode": mode, "seeds": len(subset),
                         "mean_on_time_rate_pct": round(mean, 3), "sd_on_time_rate_pct": round(sd, 3)})
    write_csv(DERIVED / "fig1_arrival_rate_summary.csv", list(rows[0]), rows)

    sheet = Sheet(1800, 1100)
    header(sheet, "EXPERIMENT 01  /  ARRIVAL RATE", "请求得更密，谁先守不住按时交付？",
           "固定任务序列与允许时长，只压缩到达间隔；8 个节点、每次 300 项请求。", page="FIG. 01")
    legend(sheet, 261, right_note="5 个固定种子 · 均值 ± 1 标准差")
    chart_card(sheet)
    left, right, top, bottom = 176, 1668, 414, 900
    y_lo, y_hi = 75, 100
    x_lo, x_hi = 0, 15.2

    def px(v):
        return left + (v - x_lo) / (x_hi - x_lo) * (right - left)

    def py(v):
        return bottom - (v - y_lo) / (y_hi - y_lo) * (bottom - top)

    y_ticks = [75, 80, 85, 90, 95, 100]
    x_positions = [px(r) for r in rates]
    for val in y_ticks:
        y = py(val)
        sheet.line([(left, y), (right, y)], GRID, 1.4)
        sheet.text(left - 22, y, str(val), fnt="msyh.ttc", size=25, fill=MUTED, anchor="rm")
    for x, rate in zip(x_positions, rates):
        sheet.dashed((x, top), (x, bottom), "#EEE9DF", width=1.2, dash=4, gap=8, vertical=True)
        sheet.text(x, bottom + 21, str(rate), fnt="msyh.ttc", size=24, fill=MUTED, anchor="ma")
    sheet.line([(left, bottom), (right, bottom)], AXIS, 1.8)
    sheet.text((left + right) / 2, bottom + 78, "请求到达率（请求/秒）", fnt="msyh.ttc", size=29, fill=INK, anchor="ma")
    sheet.text(left, top - 52, "按时完成率（%）", fnt="msyhbd.ttc", size=27, fill=INK)

    stats = {}
    for mode in MODES:
        values, errors = [], []
        for rate in rates:
            vals = [r["metrics"]["rate"] * 100 for r in runs if r["label"]["arrival_rate"] == rate and r["mode"] == mode]
            m, sd = mean_std(vals)
            values.append(m)
            errors.append(sd)
        stats[mode] = values
        color = COLORS[mode]
        points = [(px(rate), py(value)) for rate, value in zip(rates, values)]
        # ±1 SD, drawn as slim capped bars.
        for index, ((x, y0), error) in enumerate(zip(points, errors)):
            if error > 0.01:
                ya = py(min(100, values[index] + error))
                yb = py(max(y_lo, values[index] - error))
                sheet.line([(x, ya), (x, yb)], mix(color, BG, 0.55), 1.6)
                sheet.line([(x - 5, ya), (x + 5, ya)], mix(color, BG, 0.55), 1.6)
                sheet.line([(x - 5, yb), (x + 5, yb)], mix(color, BG, 0.55), 1.6)
        if DASH[mode]:
            sheet.dashed_path(points, color, width=4.2 if mode == "custom" else 3.7, dash=DASH[mode][0], gap=DASH[mode][1])
        else:
            sheet.line(points, color, 5.2 if mode == "custom" else 4.1)
    for mode in reversed(MODES):
        for rate, value in zip(rates, stats[mode]):
            sheet.marker(px(rate), py(value), MARKERS[mode], COLORS[mode], radius=8.3)

    # Callout at the largest gap between custom and the best baseline.
    gaps = []
    for i, rate in enumerate(rates):
        best_other = max(stats[m][i] for m in MODES if m != "custom")
        gaps.append((stats["custom"][i] - best_other, i))
    gap, idx = max(gaps)
    if gap >= 0.3:
        rate = rates[idx]
        x, y = px(rate), py(stats["custom"][idx])
        if x > 1350:
            card = (x - 530, y + 74, x - 35, y + 139)
        else:
            card = (x - 287, y + 74, x + 208, y + 139)
        sheet.rect(card, "#EAF5F0", radius=13, outline="#BDDFD3", width=1.2)
        sheet.text(card[0] + 18, card[1] + 11, f"+{gap:.1f} 个百分点", fnt="msyhbd.ttc", size=24, fill="#086C54")
        sheet.line([(x, y + 18), (min(card[2], max(card[0], x - 120)), card[1])], "#0E9772", 1.8)
    footnote(sheet, "数据：results/raw/fig1_arrival_rate.json  ·  每点 4 种策略在 5 个种子上的均值  ·  原始逐次结果随项目提交")
    return sheet.save(FIG / "图1_到达率与按时完成率.png")


# ---------------------------------------------------------------------------
# 图 2：节点数—成功任务平均服务时延 + 成功率
# ---------------------------------------------------------------------------

def figure2():
    data = load("fig2_nodes.json")
    runs = data["runs"]
    node_counts = data["parameters"]["node_counts"]
    rows = []
    for nodes in node_counts:
        for mode in MODES:
            subset = [r for r in runs if r["label"]["nodes"] == nodes and r["mode"] == mode]
            delays = [r["observed"]["avg_delay_success_seconds"] for r in subset if r["observed"]["avg_delay_success_seconds"] is not None]
            rates = [r["metrics"]["rate"] * 100 for r in subset]
            rows.append({"nodes": nodes, "mode": mode, "runs": len(subset),
                         "mean_success_delay_s": round(statistics.mean(delays), 4),
                         "sd_success_delay_s": round(statistics.stdev(delays), 4) if len(delays) > 1 else 0,
                         "mean_on_time_rate_pct": round(statistics.mean(rates), 3),
                         "sd_on_time_rate_pct": round(statistics.stdev(rates), 3) if len(rates) > 1 else 0,
                         "success_count_mean": round(statistics.mean(r["observed"]["success"] for r in subset), 2)})
    write_csv(DERIVED / "fig2_nodes_summary.csv", list(rows[0]), rows)

    sheet = Sheet(1800, 1160)
    header(sheet, "EXPERIMENT 02  /  NODE COUNT", "多装节点，时延就会一直下降吗？",
           "固定 8 请求/秒的泊松业务，逐组增加相同的快/慢节点对；每次 300 项请求。", page="FIG. 02")
    legend(sheet, 258, right_note="5 个固定种子 · 均值 ± 1 标准差")
    chart_card(sheet, top=324, bottom=1082)
    left, right = 190, 1662
    # --- upper: average successful delivery delay in seconds ---
    top, bottom = 402, 754
    y_lo, y_hi = 0, 9
    x_lo, x_hi = 5, 43

    def px(n):
        return left + (n - x_lo) / (x_hi - x_lo) * (right - left)

    def py(millis, a=top, b=bottom, lo=y_lo, hi=y_hi):
        return b - (millis - lo) / (hi - lo) * (b - a)

    for val in range(0, 10, 2):
        y = py(val)
        sheet.line([(left, y), (right, y)], GRID, 1.4)
        sheet.text(left - 22, y, str(val), fnt="msyh.ttc", size=25, fill=MUTED, anchor="rm")
    for n in node_counts:
        sheet.dashed((px(n), top), (px(n), bottom), "#EEE9DF", width=1.2, dash=4, gap=8, vertical=True)
        sheet.text(px(n), bottom + 17, str(n), fnt="msyh.ttc", size=24, fill=MUTED, anchor="ma")
    sheet.line([(left, bottom), (right, bottom)], AXIS, 1.8)
    sheet.text(left, top - 47, "成功任务平均服务时延（秒）", fnt="msyhbd.ttc", size=26, fill=INK)
    sheet.text(right - 8, top + 4, "到达 → 交付，仅统计按时成功任务", fnt="msyh.ttc", size=21, fill=FAINT, anchor="ra")

    for mode in MODES:
        values, errors = [], []
        for n in node_counts:
            vals = [r["observed"]["avg_delay_success_seconds"] for r in runs if r["label"]["nodes"] == n and r["mode"] == mode and r["observed"]["avg_delay_success_seconds"] is not None]
            m, sd = mean_std(vals)
            values.append(m)
            errors.append(sd)
        color = COLORS[mode]
        points = [(px(n), py(v)) for n, v in zip(node_counts, values)]
        for (x, _), error, value in zip(points, errors, values):
            if error > 0.005:
                sheet.line([(x, py(value + error)), (x, py(value - error))], mix(color, BG, 0.55), 1.6)
                sheet.line([(x - 5, py(value + error)), (x + 5, py(value + error))], mix(color, BG, 0.55), 1.6)
                sheet.line([(x - 5, py(value - error)), (x + 5, py(value - error))], mix(color, BG, 0.55), 1.6)
        if DASH[mode]:
            sheet.dashed_path(points, color, width=4, dash=DASH[mode][0], gap=DASH[mode][1])
        else:
            sheet.line(points, color, 5.0 if mode == "custom" else 4)
    for mode in reversed(MODES):
        for n in node_counts:
            vals = [r["observed"]["avg_delay_success_seconds"] for r in runs if r["label"]["nodes"] == n and r["mode"] == mode]
            sheet.marker(px(n), py(statistics.mean(vals)), MARKERS[mode], COLORS[mode], radius=8.0)

    # --- lower: on-time completion rate ---
    ltop, lbottom = 842, 978
    llo, lhi = 94.5, 100.6

    def ly(v):
        return lbottom - (v - llo) / (lhi - llo) * (lbottom - ltop)

    for val in [95, 97.5, 100]:
        sheet.line([(left, ly(val)), (right, ly(val))], GRID, 1.3)
        sheet.text(left - 22, ly(val), f"{val:g}", fnt="msyh.ttc", size=22, fill=MUTED, anchor="rm")
    sheet.line([(left, lbottom), (right, lbottom)], AXIS, 1.8)
    for n in node_counts:
        sheet.text(px(n), lbottom + 15, str(n), fnt="msyh.ttc", size=24, fill=MUTED, anchor="ma")
    sheet.text((left + right) / 2, lbottom + 67, "节点数量（个）", fnt="msyh.ttc", size=28, fill=INK, anchor="ma")
    sheet.text(left, ltop - 42, "按时完成率（%）", fnt="msyhbd.ttc", size=24, fill=INK)
    for mode in MODES:
        vals = []
        for n in node_counts:
            v = [r["metrics"]["rate"] * 100 for r in runs if r["label"]["nodes"] == n and r["mode"] == mode]
            vals.append(statistics.mean(v))
        points = [(px(n), ly(v)) for n, v in zip(node_counts, vals)]
        if DASH[mode]:
            sheet.dashed_path(points, COLORS[mode], width=3.6, dash=DASH[mode][0], gap=DASH[mode][1])
        else:
            sheet.line(points, COLORS[mode], 4.3 if mode == "custom" else 3.6)
        for n, v in zip(node_counts, vals):
            sheet.marker(px(n), ly(v), MARKERS[mode], COLORS[mode], radius=6.2)
    footnote(sheet, "数据：results/raw/fig2_nodes.json  ·  上方为成功任务的到达→交付均值；下方同时给出按时完成率  ·  误差线为 ±1 标准差")
    return sheet.save(FIG / "图2_节点数与平均服务时延.png")


# ---------------------------------------------------------------------------
# 图 3：故障比例—完成率
# ---------------------------------------------------------------------------

def figure3():
    data = load("fig3_failures.json")
    runs = data["runs"]
    fractions = data["parameters"]["offline_fractions"]
    rows = []
    for fraction in fractions:
        for mode in MODES:
            subset = [r for r in runs if r["label"]["offline_fraction"] == fraction and r["mode"] == mode]
            vals = [r["metrics"]["rate"] * 100 for r in subset]
            rows.append({"offline_fraction_pct": round(fraction * 100, 3), "offline_nodes": round(fraction * 16),
                         "mode": mode, "seeds": len(subset), "mean_on_time_rate_pct": round(statistics.mean(vals), 3),
                         "sd_on_time_rate_pct": round(statistics.stdev(vals), 3) if len(vals) > 1 else 0})
    write_csv(DERIVED / "fig3_failures_summary.csv", list(rows[0]), rows)

    sheet = Sheet(1800, 1100)
    header(sheet, "EXPERIMENT 03  /  FAILURE RATIO", "节点掉线后，改派能把任务救回多少？",
           "16 个节点、300 项请求；t = 15 s 时让一部分节点下线且不再恢复，业务请求完全相同。", page="FIG. 03")
    legend(sheet, 260, right_note="5 个固定种子 · 均值 ± 1 标准差")
    chart_card(sheet)
    left, right, top, bottom = 176, 1668, 414, 900
    y_lo, y_hi = 70, 100
    x_lo, x_hi = 0, 75

    def px(frac):
        return left + (frac - x_lo) / (x_hi - x_lo) * (right - left)

    def py(v):
        return bottom - (v - y_lo) / (y_hi - y_lo) * (bottom - top)

    for val in [70, 75, 80, 85, 90, 95, 100]:
        sheet.line([(left, py(val)), (right, py(val))], GRID, 1.4)
        sheet.text(left - 22, py(val), str(val), fnt="msyh.ttc", size=25, fill=MUTED, anchor="rm")
    for frac in fractions:
        x = px(frac * 100)
        sheet.dashed((x, top), (x, bottom), "#EEE9DF", width=1.2, dash=4, gap=8, vertical=True)
        label = f"{frac*100:.1f}" if frac not in (0, 1) else f"{frac*100:.0f}"
        sheet.text(x, bottom + 21, label, fnt="msyh.ttc", size=24, fill=MUTED, anchor="ma")
    sheet.line([(left, bottom), (right, bottom)], AXIS, 1.8)
    sheet.text((left + right) / 2, bottom + 78, "故障节点比例（%）", fnt="msyh.ttc", size=29, fill=INK, anchor="ma")
    sheet.text(left, top - 52, "按时完成率（%）", fnt="msyhbd.ttc", size=27, fill=INK)

    for mode in MODES:
        values, errors = [], []
        for frac in fractions:
            vals = [r["metrics"]["rate"] * 100 for r in runs if r["label"]["offline_fraction"] == frac and r["mode"] == mode]
            m, sd = mean_std(vals)
            values.append(m)
            errors.append(sd)
        color = COLORS[mode]
        points = [(px(frac * 100), py(v)) for frac, v in zip(fractions, values)]
        for (x, _), err, value in zip(points, errors, values):
            if err > 0.01:
                sheet.line([(x, py(value + err)), (x, py(value - err))], mix(color, BG, 0.58), 1.6)
                sheet.line([(x - 5, py(value + err)), (x + 5, py(value + err))], mix(color, BG, 0.58), 1.6)
                sheet.line([(x - 5, py(value - err)), (x + 5, py(value - err))], mix(color, BG, 0.58), 1.6)
        if DASH[mode]:
            sheet.dashed_path(points, color, width=4.2 if mode == "custom" else 3.7, dash=DASH[mode][0], gap=DASH[mode][1])
        else:
            sheet.line(points, color, 5.0 if mode == "custom" else 4.1)
    for mode in reversed(MODES):
        for frac in fractions:
            vals = [r["metrics"]["rate"] * 100 for r in runs if r["label"]["offline_fraction"] == frac and r["mode"] == mode]
            sheet.marker(px(frac * 100), py(statistics.mean(vals)), MARKERS[mode], COLORS[mode], radius=7.6)

    # Small factual annotations at two measured points.
    sheet.rect((px(25) + 22, py(99.9) + 24, px(25) + 286, py(99.9) + 87), "#FFF7E8", radius=12, outline="#F0D9B1", width=1.2)
    sheet.text(px(25) + 39, py(99.9) + 36, "≤25% 下线：仍 >99%", fnt="msyhbd.ttc", size=22, fill="#946110")
    sheet.line([(px(25) + 30, py(99.9) + 26), (px(25) + 8, py(99.9) + 10)], "#C39043", 1.6)
    footnote(sheet, "数据：results/raw/fig3_failures.json  ·  改派协议对四种策略相同；策略差异反映选择节点的剩余容量与负载分布")
    return sheet.save(FIG / "图3_故障比例与按时完成率.png")


# ---------------------------------------------------------------------------
# 图 4：官方 H8 的单位成功成本与费用构成
# ---------------------------------------------------------------------------

def figure4():
    data = load("official_benchmark.json")
    selected = [r for r in data["runs"] if r["label"]["group"] == 8 and r["label"]["seed"] == 42]
    rows = []
    for mode in MODES:
        run = next(r for r in selected if r["mode"] == mode)
        shares = run["observed"]["per_success"]
        rows.append({"group": 8, "seed": 42, "mode": mode, "success": run["observed"]["success"],
                     "attempts": run["observed"]["attempts"],
                     "final_attempt_cost": round(shares["final_attempt_cost"], 6),
                     "retry_overhead": round(shares["retry_overhead"], 6),
                     "failed_task_overhead": round(shares["failed_task_overhead"], 6),
                     "unit_success_cost": round(shares["total_cost"], 6)})
    write_csv(DERIVED / "fig4_cost_summary.csv", list(rows[0]), rows)

    sheet = Sheet(1800, 1100)
    header(sheet, "EXPERIMENT 04  /  COST PER DELIVERY", "同样的完成量，成本差在什么地方？",
           "H8 混合业务：40 个节点、600 项请求、seed = 42；总派发费用 ÷ 按时成功数。", page="FIG. 04")
    # Component legend for stacked segments.
    lx, ly = 86, 266
    sheet.rect((lx, ly + 6, lx + 27, ly + 31), "#136F73", radius=5)
    sheet.text(lx + 39, ly + 2, "最终成功那次派发", size=24)
    lx += 39 + sheet.text_width("最终成功那次派发", size=24) + 44
    sheet.rect((lx, ly + 6, lx + 27, ly + 31), "#F1B545", radius=5)
    sheet.text(lx + 39, ly + 2, "重试附加费用", size=24)
    lx += 39 + sheet.text_width("重试附加费用", size=24) + 44
    sheet.rect((lx, ly + 6, lx + 27, ly + 31), "#D96055", radius=5)
    sheet.text(lx + 39, ly + 2, "失败任务的无效派发", size=24)
    sheet.text(1718, ly + 2, "堆叠高度 = 单位成功成本", fnt="msyh.ttc", size=23, fill=FAINT, anchor="ra")
    chart_card(sheet)
    left, right, top, bottom = 185, 1665, 430, 894
    y_max = 7.0
    y_lo = 0

    def py(v):
        return bottom - (v - y_lo) / (y_max - y_lo) * (bottom - top)

    for val in [0, 1, 2, 3, 4, 5, 6, 7]:
        sheet.line([(left, py(val)), (right, py(val))], GRID, 1.4)
        sheet.text(left - 22, py(val), str(val), fnt="msyh.ttc", size=25, fill=MUTED, anchor="rm")
    sheet.line([(left, bottom), (right, bottom)], AXIS, 1.8)
    sheet.text(left, top - 55, "每项按时成功任务的费用（仿真单位）", fnt="msyhbd.ttc", size=27, fill=INK)
    centers = [left + (i + 0.5) * (right - left) / len(MODES) for i in range(len(MODES))]
    bar_width = 188
    base_teal = "#146D73"
    retry_gold = "#F1B545"
    failed_coral = "#D96055"
    for i, (mode, row) in enumerate(zip(MODES, rows)):
        x = centers[i]
        base = row["final_attempt_cost"]
        retry = row["retry_overhead"]
        failed = row["failed_task_overhead"]
        total = row["unit_success_cost"]
        # soft column tint under each strategy
        sheet.rect((x - 160, top + 8, x + 160, bottom - 7), "#FBF8F1", radius=17)
        # Stacked rectangles are drawn bottom-up so every boundary is at its measured height.
        sheet.rect((x - bar_width / 2, py(base), x + bar_width / 2, bottom), base_teal, radius=0)
        if retry > 0.002:
            sheet.rect((x - bar_width / 2, py(base + retry), x + bar_width / 2, py(base)), retry_gold, radius=0)
        if failed > 0.002:
            sheet.rect((x - bar_width / 2, py(total), x + bar_width / 2, py(base + retry)), failed_coral, radius=0)
        # crisp silhouette: thin white separators only when both extra layers exist.
        if retry > 0.002 and failed > 0.002:
            sheet.line([(x - bar_width / 2, py(base + retry)), (x + bar_width / 2, py(base + retry))], CARD, 1.8)
        sheet.text(x, py(total) - 17, f"{total:.2f}", fnt="consolab.ttf", size=34, fill=INK, anchor="ms")
        sheet.text(x, bottom + 24, LABELS[mode].split(" · ")[0], fnt="consolab.ttf", size=26, fill=COLORS[mode], anchor="ma")
        sheet.text(x, bottom + 61, LABELS[mode].split(" · ")[1], fnt="msyh.ttc", size=23, fill=MUTED, anchor="ma")
        sheet.text(x, bottom + 100, f"{row['success']} 项按时 · {row['attempts']} 次派发", fnt="msyh.ttc", size=21, fill=FAINT, anchor="ma")
    footnote(sheet, "数据：results/raw/official_benchmark.json  ·  单位成本 = 全部派发费用 ÷ 按时成功数；三项费用占比之和为 100%")
    return sheet.save(FIG / "图4_单位成功成本及费用构成.png")


if __name__ == "__main__":
    for fn in (figure1, figure2, figure3, figure4):
        image = fn()
        print(fn.__name__, image.size, image.mode)
    print("figures written to", FIG)
