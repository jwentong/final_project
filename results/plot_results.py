"""根据 results/raw/ 的数据生成四张 PNG 图。

依赖 Pillow（仅绘图；核心代码 student.py 不依赖它）。
在项目根目录用带 Pillow 的 Python 运行：
    python -B results/plot_results.py
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"
FIG = ROOT / "figures"

MODES = ("random", "round_robin", "least_load", "custom")
COLORS = {
    "random": "#4E79A7",
    "round_robin": "#F28E2B",
    "least_load": "#59A14F",
    "custom": "#E15759",
}
FONT_CANDIDATES = {
    False: (
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ),
    True: (
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
}
_FONTS = {}


def load_font(size, bold=False):
    key = (size, bold)
    if key in _FONTS:
        return _FONTS[key]
    for candidate in FONT_CANDIDATES[bold]:
        path = Path(candidate)
        if path.exists():
            try:
                font = ImageFont.truetype(str(path), size=size)
                _FONTS[key] = font
                return font
            except OSError:
                continue
    font = ImageFont.load_default()
    _FONTS[key] = font
    return font


def read_rows(filename):
    with (RAW / filename).open(
        encoding="utf-8", newline=""
    ) as handle:
        return list(csv.DictReader(handle))


def load_metadata():
    path = RAW / "experiment_metadata.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def nice_ticks(lo, hi, target=5):
    if hi <= lo:
        return [lo], 1.0
    raw_step = (hi - lo) / max(1, target)
    magnitude = 10 ** math.floor(math.log10(raw_step))
    step = None
    for factor in (1, 2, 2.5, 5, 10):
        candidate = factor * magnitude
        if raw_step <= candidate:
            step = candidate
            break
    if step is None:
        step = 10 * magnitude
    start = math.ceil(lo / step - 1e-9) * step
    ticks = []
    value = start
    while value <= hi + step * 1e-9:
        ticks.append(round(value, 10))
        value += step
    if not ticks:
        ticks = [lo]
    return ticks, step


def format_number(value):
    if abs(value) < 1e-12:
        return "0"
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.1f}"


def map_x(value, rect, x_min, x_max, log_scale=False):
    left, _, width, _ = rect
    if log_scale:
        ratio = (
            (math.log10(value) - math.log10(x_min))
            / (math.log10(x_max) - math.log10(x_min))
        )
    else:
        ratio = (value - x_min) / (x_max - x_min)
    return left + ratio * width


def map_y(value, rect, y_lo, y_hi):
    _, top, _, height = rect
    return top + height - (value - y_lo) / (y_hi - y_lo) * height


def draw_legend(draw, series, x0, y0, font):
    x = x0
    for name, _ in series:
        color = COLORS[name]
        draw.line((x, y0, x + 44, y0), fill=color, width=4)
        draw.ellipse((x + 18, y0 - 6, x + 30, y0 + 6), fill=color)
        x += 52
        draw.text((x, y0), name, font=font, fill="#333333", anchor="lm")
        x += draw.textlength(name, font=font) + 38


def draw_axes(
    draw,
    rect,
    x_ticks,
    x_labels,
    y_ticks,
    y_lo,
    y_hi,
    x_log=False,
    show_x_labels=True,
    y_label="",
    x_label="",
    tick_font=None,
    label_font=None,
):
    left, top, width, height = rect
    bottom = top + height
    x_min, x_max = min(x_ticks), max(x_ticks)
    tick_font = tick_font or load_font(18)
    label_font = label_font or load_font(20)

    for value in y_ticks:
        y = map_y(value, rect, y_lo, y_hi)
        draw.line((left, y, left + width, y), fill="#E6E6E6", width=1)
        draw.text(
            (left - 16, y),
            format_number(value),
            font=tick_font,
            fill="#555555",
            anchor="rm",
        )
    for value, label in zip(x_ticks, x_labels):
        x = map_x(value, rect, x_min, x_max, x_log)
        draw.line((x, top, x, bottom), fill="#F0F0F0", width=1)
        if show_x_labels:
            draw.text(
                (x, bottom + 14),
                label,
                font=tick_font,
                fill="#555555",
                anchor="mt",
            )
    draw.line((left, top, left, bottom), fill="#444444", width=2)
    draw.line((left, bottom, left + width, bottom), fill="#444444", width=2)
    if y_label:
        draw.text(
            (left, top - 38),
            y_label,
            font=label_font,
            fill="#333333",
            anchor="lt",
        )
    if x_label:
        draw.text(
            (left + width / 2, bottom + 62),
            x_label,
            font=label_font,
            fill="#333333",
            anchor="mt",
        )


def draw_series(draw, series, rect, x_min, x_max, y_lo, y_hi, x_log=False):
    for name, data in series:
        color = COLORS[name]
        points = []
        for x_value, y_value in data:
            if y_value is None:
                continue
            points.append(
                (
                    map_x(x_value, rect, x_min, x_max, x_log),
                    map_y(y_value, rect, y_lo, y_hi),
                )
            )
        if len(points) >= 2:
            draw.line(points, fill=color, width=4, joint="curve")
        for px, py in points:
            radius = 6
            draw.ellipse(
                (px - radius, py - radius, px + radius, py + radius),
                fill=color,
                outline="white",
                width=2,
            )


def draw_header(draw, title, subtitle, series, footer, width, height):
    draw.text(
        (60, 32),
        title,
        font=load_font(34, bold=True),
        fill="#1F2933",
        anchor="lt",
    )
    draw.text(
        (60, 88),
        subtitle,
        font=load_font(20),
        fill="#555555",
        anchor="lt",
    )
    if series:
        draw_legend(draw, series, 60, 142, load_font(19))
    if footer:
        draw.text(
            (width - 50, height - 30),
            footer,
            font=load_font(15),
            fill="#888888",
            anchor="rm",
        )


def line_chart(
    filename,
    title,
    subtitle,
    x_label,
    y_label,
    series,
    x_labels,
    y_lo,
    y_hi,
    footer,
    x_log=False,
    height=900,
    x_tick_formatter=None,
):
    width = 1400
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    rect = (120, 225, 1230, height - 385)
    draw_header(draw, title, subtitle, series, footer, width, height)
    x_ticks = sorted(
        {
            x
            for _, data in series
            for x, _ in data
            if x is not None
        }
    )
    labels = (
        [x_tick_formatter(x) for x in x_ticks]
        if x_tick_formatter
        else [format_number(x) for x in x_ticks]
    )
    y_ticks, _ = nice_ticks(y_lo, y_hi)
    draw_axes(
        draw,
        rect,
        x_ticks,
        labels,
        y_ticks,
        y_lo,
        y_hi,
        x_log=x_log,
        y_label=y_label,
        x_label=x_label,
        tick_font=load_font(18),
        label_font=load_font(20),
    )
    draw_series(
        draw,
        series,
        rect,
        min(x_ticks),
        max(x_ticks),
        y_lo,
        y_hi,
        x_log=x_log,
    )
    FIG.mkdir(parents=True, exist_ok=True)
    image.save(FIG / filename, format="PNG")
    return FIG / filename


def two_panel_chart(
    filename,
    title,
    subtitle,
    x_label,
    x_labels,
    panels,
    footer,
):
    width = 1400
    height = 1180
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    x_ticks = sorted(
        {
            x
            for panel in panels
            for _, data in panel["series"]
            for x, _ in data
            if x is not None
        }
    )
    draw_header(
        draw, title, subtitle, panels[0]["series"], footer, width, height
    )
    rects = [(120, 225, 1230, 340), (120, 650, 1230, 340)]
    labels = [format_number(x) for x in x_ticks]
    if x_labels is not None:
        labels = x_labels
    for index, (panel, rect) in enumerate(zip(panels, rects)):
        y_lo = panel["y_lo"]
        y_hi = panel["y_hi"]
        y_ticks, _ = nice_ticks(y_lo, y_hi)
        draw_axes(
            draw,
            rect,
            x_ticks,
            labels,
            y_ticks,
            y_lo,
            y_hi,
            show_x_labels=index == len(panels) - 1,
            y_label=panel["y_label"],
            x_label=x_label if index == len(panels) - 1 else "",
            tick_font=load_font(18),
            label_font=load_font(20),
        )
        draw_series(
            draw,
            panel["series"],
            rect,
            min(x_ticks),
            max(x_ticks),
            y_lo,
            y_hi,
        )
    FIG.mkdir(parents=True, exist_ok=True)
    image.save(FIG / filename, format="PNG")
    return FIG / filename


def bar_chart(
    filename,
    title,
    subtitle,
    categories,
    values,
    y_label,
    footer,
):
    width = 1400
    height = 900
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    rect = (120, 225, 1230, 515)
    draw_header(draw, title, subtitle, None, footer, width, height)
    non_null = [value for value in values if value is not None]
    y_hi = max(non_null) * 1.25 if non_null else 1.0
    y_lo = 0
    y_ticks, _ = nice_ticks(y_lo, y_hi)
    left, top, width_px, height_px = rect
    bottom = top + height_px
    tick_font = load_font(18)
    label_font = load_font(20)
    for value in y_ticks:
        y = map_y(value, rect, y_lo, y_hi)
        draw.line(
            (left, y, left + width_px, y), fill="#E6E6E6", width=1
        )
        draw.text(
            (left - 16, y),
            format_number(value),
            font=tick_font,
            fill="#555555",
            anchor="rm",
        )
    slot = width_px / len(categories)
    bar_width = slot * 0.52
    for index, (category, value) in enumerate(zip(categories, values)):
        center = left + slot * (index + 0.5)
        if value is None:
            draw.text(
                (center, bottom - 24),
                "无可用数据",
                font=load_font(17),
                fill="#B00020",
                anchor="mb",
            )
            draw.text(
                (center, bottom + 14),
                category,
                font=tick_font,
                fill="#555555",
                anchor="mt",
            )
            continue
        y_top = map_y(value, rect, y_lo, y_hi)
        box = (
            center - bar_width / 2,
            y_top,
            center + bar_width / 2,
            bottom,
        )
        draw.rectangle(box, fill=COLORS[category])
        draw.text(
            (center, y_top - 12),
            f"{value:.2f}",
            font=load_font(20),
            fill="#333333",
            anchor="mb",
        )
        draw.text(
            (center, bottom + 14),
            category,
            font=tick_font,
            fill="#555555",
            anchor="mt",
        )
    draw.line((left, top, left, bottom), fill="#444444", width=2)
    draw.line((left, bottom, left + width_px, bottom), fill="#444444", width=2)
    draw.text(
        (left, top - 38),
        y_label,
        font=label_font,
        fill="#333333",
        anchor="lt",
    )
    draw.text(
        (left + width_px / 2, bottom + 62),
        "策略",
        font=label_font,
        fill="#333333",
        anchor="mt",
    )
    FIG.mkdir(parents=True, exist_ok=True)
    image.save(FIG / filename, format="PNG")
    return FIG / filename


def load_series(filename, x_key, value_key, scale=1.0):
    rows = read_rows(filename)
    series = []
    for mode in MODES:
        data = [
            (
                float(row[x_key]),
                float(row[value_key]) * scale
                if row[value_key] != ""
                else None,
            )
            for row in rows
            if row["strategy"] == mode
        ]
        data.sort()
        series.append((mode, data))
    return series


def make_footer(metadata):
    commit = metadata.get("student_code_commit", "unknown")
    generated = str(metadata.get("generated_at", ""))[:10]
    return f"student.py @ {commit} · 数据生成 {generated}"


def main():
    metadata = load_metadata()
    footer = make_footer(metadata)

    arrival = load_series(
        "arrival_rate.csv",
        "arrival_rate_req_per_s",
        "completion_rate",
        scale=100.0,
    )
    arrival_values = [
        y for _, data in arrival for _, y in data if y is not None
    ]
    arrival_lo = max(
        0, int(math.floor((min(arrival_values) - 5) / 10.0) * 10)
    )
    line_chart(
        "fig1_arrival_rate.png",
        "图1  到达率对按时完成率的影响",
        "group 1 · 10 节点 · 400 请求 · seed 42 · 对数横轴，保持任务允许时长",
        "到达率（请求/秒，对数刻度）",
        "按时完成率（%）",
        arrival,
        None,
        arrival_lo,
        100,
        footer,
        x_log=True,
        x_tick_formatter=lambda x: f"{x:.1f}",
    )

    node_latency = load_series(
        "node_count.csv", "node_count", "avg_service_latency_s"
    )
    node_success = load_series(
        "node_count.csv", "node_count", "completion_rate", scale=100.0
    )
    latency_values = [
        y for _, data in node_latency for _, y in data if y is not None
    ]
    latency_hi = math.ceil(max(latency_values) * 1.15 / 5) * 5
    two_panel_chart(
        "fig2_node_count.png",
        "图2  节点数对平均服务时延和成功率的影响",
        "group 5 · 500 请求 · seed 42 · 时延仅统计按时成功任务",
        "节点数（个）",
        None,
        [
            {
                "y_label": "（a）平均服务时延（秒）",
                "series": node_latency,
                "y_lo": 0,
                "y_hi": latency_hi,
            },
            {
                "y_label": "（b）按时完成率（%）",
                "series": node_success,
                "y_lo": 0,
                "y_hi": 100,
            },
        ],
        footer,
    )

    failure = load_series(
        "failure_ratio.csv",
        "failure_pct",
        "completion_rate",
        scale=100.0,
    )
    failure_values = [
        y for _, data in failure for _, y in data if y is not None
    ]
    failure_lo = max(
        0, int(math.floor((min(failure_values) - 5) / 10.0) * 10)
    )
    line_chart(
        "fig3_failure_ratio.png",
        "图3  故障节点比例对完成率的影响",
        "group 5 · 500 请求 · seed 42 · t=10s 固定离线、不恢复",
        "故障节点比例（%）",
        "按时完成率（%）",
        failure,
        None,
        failure_lo,
        100,
        footer,
        x_tick_formatter=lambda x: f"{x:.0f}%",
    )

    cost_rows = read_rows("strategy_cost.csv")
    cost = {
        row["strategy"]: (
            float(row["unit_cost"]) if row["unit_cost"] != "" else None
        )
        for row in cost_rows
    }
    bar_chart(
        "fig4_strategy_cost.png",
        "图4  不同策略的单位成功任务成本",
        "group 8 混合场景 · 600 请求 · seed 42",
        list(MODES),
        [cost.get(mode) for mode in MODES],
        "单位成功任务成本（总派发费用 / 按时成功数）",
        footer,
    )

    for filename in (
        "fig1_arrival_rate.png",
        "fig2_node_count.png",
        "fig3_failure_ratio.png",
        "fig4_strategy_cost.png",
    ):
        print(FIG / filename)


if __name__ == "__main__":
    main()
