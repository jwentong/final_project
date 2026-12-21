"""Generate reproducible policy metrics and four standard-library SVG charts."""

import argparse
import csv
import html
import json
import random
import sys
from pathlib import Path
from statistics import mean

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from channel import Channel
from public_cases import agent
from public_cases import event as make_event
from simulator import scenario, simulate


POLICIES = ("random", "round_robin", "least_load", "custom")
CSV_FIELDS = (
    "chart",
    "x",
    "x_unit",
    "policy",
    "seed",
    "requests",
    "value",
    "completion_rate",
    "normalized_latency",
    "average_service_latency_seconds",
    "unit_success_cost",
    "fairness",
    "blocked",
    "throughput",
    "utilization",
)
COLORS = {
    "random": "#2864a5",
    "round_robin": "#e07b24",
    "least_load": "#3c9148",
    "custom": "#a33f8f",
}


def measured_run(channel, events, policy, seed, chart, x, x_unit):
    submitted = {}
    service_latencies = []

    def record(event):
        if event.get("type") == "request":
            task_id = event["task"]["id"]
            submitted.setdefault(task_id, event["time"])
        actions = channel(event)
        if event.get("type") == "done":
            task_id = event["id"]
            if ["result", task_id] in actions:
                service_latencies.append(event["time"] - submitted[task_id])
        return actions

    metrics = simulate(record, events, mode=policy)
    request_count = sum(event["type"] == "request" for event in events)
    row = {
        "chart": chart,
        "x": x,
        "x_unit": x_unit,
        "policy": policy,
        "seed": seed,
        "requests": request_count,
        "value": None,
        "completion_rate": metrics["rate"],
        "normalized_latency": metrics["latency"],
        "average_service_latency_seconds": (
            mean(service_latencies) if service_latencies else None
        ),
        "unit_success_cost": metrics["cost"],
        "fairness": metrics["fairness"],
        "blocked": metrics["blocked"],
        "throughput": metrics["throughput"],
        "utilization": metrics["utilization"],
    }
    if chart in ("arrival_rate", "failure_rate"):
        row["value"] = metrics["rate"]
    elif chart == "node_count_latency":
        row["value"] = row["average_service_latency_seconds"]
    elif chart == "policy_cost":
        row["value"] = metrics["cost"]
    return row


def scale_arrival_times(events, rate_multiplier):
    scaled = []
    for event in events:
        updated = dict(event)
        if event["type"] == "request":
            old_time = event["time"]
            new_time = old_time / rate_multiplier
            task = dict(event["task"])
            allowed = task["deadline"] - old_time
            task["deadline"] = new_time + allowed
            updated["time"] = new_time
            updated["task"] = task
        scaled.append(updated)
    return scaled


def node_count_events(base_events, requested_count, seed):
    initial_nodes = [
        event["agent"]
        for event in base_events
        if event["type"] == "register" and event["time"] == 0
    ]
    skills = sorted({skill for node in initial_nodes for skill in node["skills"]})
    nodes = list(initial_nodes)
    rng = random.Random(seed + 910)
    for index in range(len(nodes), requested_count):
        nodes.append(
            agent(
                "A{}".format(index),
                [skills[index % len(skills)]],
                rng.randint(1, 4),
                rng.randint(1, 12),
                rng.randint(1, 10),
            )
        )
    registrations = [
        {"type": "register", "time": 0, "agent": node} for node in nodes[:requested_count]
    ]
    requests = [event for event in base_events if event["type"] == "request"]
    return registrations + requests


def fault_events(base_events, proportion):
    initial_ids = {
        event["agent"]["id"]
        for event in base_events
        if event["type"] == "register" and event["time"] == 0
    }
    offline_ids = list(
        dict.fromkeys(
            event["id"] for event in base_events if event["type"] == "offline"
        )
    )
    node_count = len(initial_ids)
    selected_count = min(len(offline_ids), round(node_count * proportion))
    selected_ids = set(offline_ids[:selected_count])
    return [
        event
        for event in base_events
        if (
            event["type"] != "offline"
            or event["id"] in selected_ids
        )
        and (
            event["type"] != "register"
            or event["time"] == 0
            or event["agent"]["id"] in selected_ids
        )
    ]


def add_fault_candidates(base_events, seed):
    nodes = {
        event["agent"]["id"]: event["agent"]
        for event in base_events
        if event["type"] == "register" and event["time"] == 0
    }
    last_request_time = max(
        event["time"] for event in base_events if event["type"] == "request"
    )
    rng = random.Random(seed + 611)
    candidate_count = round(len(nodes) * 0.25)
    selected = rng.sample(sorted(nodes), candidate_count)
    fault_events_list = []
    for node_id in selected:
        down_time = rng.randint(1, max(1, last_request_time))
        fault_events_list.extend(
            [
                make_event("offline", down_time, id=node_id),
                make_event("register", down_time + 20, agent=nodes[node_id]),
            ]
        )
    return base_events + fault_events_list


def record_all(channels, rows, seed, chart, x, x_unit, events):
    for policy in POLICIES:
        rows.append(
            measured_run(
                channels[policy], events, policy, seed, chart, x, x_unit
            )
        )


def chart_series(rows, chart, value_key=None, scale=1):
    value_key = value_key or "value"
    result = {policy: [] for policy in POLICIES}
    for row in rows:
        if row["chart"] != chart:
            continue
        value = row[value_key]
        value = None if value in ("", None) else float(value) * scale
        result[row["policy"]].append((float(row["x"]), value))
    for points in result.values():
        points.sort()
    return result


def render_svg(path, title, x_label, y_label, series):
    width, height = 960, 600
    left, top, plot_width, plot_height = 88, 78, 620, 420
    values = [
        value
        for points in series.values()
        for _, value in points
        if value is not None
    ]
    xs = [x for points in series.values() for x, _ in points]
    if not xs:
        raise ValueError("图表没有任何实验点: {}".format(path))
    x_min, x_max = min(xs), max(xs)
    y_min = min(0.0, min(values)) if values else 0.0
    y_max = max(values) if values else 1.0
    if x_min == x_max:
        x_max = x_min + 1
    if y_min == y_max:
        y_max = y_min + 1
    y_padding = (y_max - y_min) * 0.08
    y_max += y_padding

    def px(x):
        return left + (x - x_min) / (x_max - x_min) * plot_width

    def py(y):
        return top + plot_height - (y - y_min) / (y_max - y_min) * plot_height

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'.format(
            width, height, width, height
        ),
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:"Microsoft YaHei",sans-serif;fill:#222}</style>',
        '<text x="{}" y="34" font-size="21" font-weight="bold">{}</text>'.format(
            width / 2, html.escape(title)
        ),
    ]
    for index in range(6):
        value = y_min + (y_max - y_min) * index / 5
        y = py(value)
        parts.append(
            '<line x1="{}" y1="{:.1f}" x2="{}" y2="{:.1f}" stroke="#ddd"/>'.format(
                left, y, left + plot_width, y
            )
        )
        parts.append(
            '<text x="{}" y="{:.1f}" text-anchor="end" font-size="12">{:.2f}</text>'.format(
                left - 10, y + 4, value
            )
        )
    tick_xs = sorted(set(xs))
    for x in tick_xs:
        pos = px(x)
        parts.append(
            '<line x1="{:.1f}" y1="{}" x2="{:.1f}" y2="{}" stroke="#eee"/>'.format(
                pos, top, pos, top + plot_height
            )
        )
        parts.append(
            '<text x="{:.1f}" y="{}" text-anchor="middle" font-size="12">{:g}</text>'.format(
                pos, top + plot_height + 22, x
            )
        )
    parts.extend(
        [
            '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#333"/>'.format(
                left, top, left, top + plot_height
            ),
            '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#333"/>'.format(
                left, top + plot_height, left + plot_width, top + plot_height
            ),
            '<text x="{}" y="{}" text-anchor="middle" font-size="14">{}</text>'.format(
                left + plot_width / 2,
                height - 34,
                html.escape(x_label),
            ),
            '<text x="22" y="{}" text-anchor="middle" font-size="14" transform="rotate(-90 22 {})">{}</text>'.format(
                top + plot_height / 2,
                top + plot_height / 2,
                html.escape(y_label),
            ),
        ]
    )
    legend_x = left + plot_width + 40
    for index, (policy, points) in enumerate(series.items()):
        color = COLORS[policy]
        legend_y = top + 20 + index * 30
        parts.append(
            '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="{}" stroke-width="3"/>'.format(
                legend_x, legend_y, legend_x + 24, legend_y, color
            )
        )
        parts.append(
            '<text x="{}" y="{}" font-size="13">{}</text>'.format(
                legend_x + 32, legend_y + 4, html.escape(policy)
            )
        )
        valid_points = [(x, y) for x, y in points if y is not None]
        missing_points = [(x, y) for x, y in points if y is None]
        if valid_points:
            coordinates = " ".join(
                "{:.1f},{:.1f}".format(px(x), py(y)) for x, y in points
                if y is not None
            )
            parts.append(
                '<polyline points="{}" fill="none" stroke="{}" stroke-width="2.5"/>'.format(
                    coordinates, color
                )
            )
            for x, y in valid_points:
                parts.append(
                    '<circle cx="{:.1f}" cy="{:.1f}" r="4" fill="{}"/>'.format(
                        px(x), py(y), color
                    )
                )
        for missing_index, (x, _) in enumerate(missing_points):
            parts.append(
                '<text x="{:.1f}" y="{:.1f}" text-anchor="middle" font-size="11" fill="{}">N/A</text>'.format(
                    px(x), top + plot_height - 8 - missing_index * 13, color
                )
            )
        if not points:
            parts.append(
                '<text x="{}" y="{}" font-size="12">无可用数据</text>'.format(
                    legend_x + 32, legend_y + 18
                )
            )
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def run(seed, output):
    output.mkdir(parents=True, exist_ok=True)
    channels = {policy: Channel() for policy in POLICIES}
    rows = []
    try:
        arrival_base = scenario(4, seed, size=400)
        for rate in (0.5, 1.0, 2.0, 4.0):
            events = scale_arrival_times(arrival_base, rate)
            record_all(
                channels,
                rows,
                seed,
                "arrival_rate",
                rate,
                "倍基准到达率",
                events,
            )

        node_base = scenario(1, seed, size=200)
        for node_count in (5, 10, 20, 30):
            events = node_count_events(node_base, node_count, seed)
            record_all(
                channels,
                rows,
                seed,
                "node_count_latency",
                node_count,
                "节点",
                events,
            )

        fault_base = add_fault_candidates(scenario(5, seed), seed)
        for proportion in (0.0, 0.1, 0.2, 0.25):
            events = fault_events(fault_base, proportion)
            record_all(
                channels,
                rows,
                seed,
                "failure_rate",
                proportion * 100,
                "%节点离线",
                events,
            )

        for group in range(1, 9):
            events = scenario(group, seed)
            record_all(
                channels,
                rows,
                seed,
                "policy_cost",
                group,
                "H场景编号",
                events,
            )
    finally:
        for channel in channels.values():
            channel.close()

    with (output / "metrics.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    metadata = {
        "seed": seed,
        "python": sys.version.split()[0],
        "policies": list(POLICIES),
        "rows": len(rows),
        "scenarios": {
            "arrival_rate": {
                "base_group": 4,
                "requests": 400,
                "rate_multipliers": [0.5, 1.0, 2.0, 4.0],
                "deadline_slack_preserved": True,
            },
            "node_count_latency": {
                "base_group": 1,
                "requests": 200,
                "node_counts": [5, 10, 20, 30],
            },
            "failure_rate": {
                "base_group": 5,
                "requests": 500,
                "offline_node_percentages": [0, 10, 20, 25],
            },
            "policy_cost": {"groups": list(range(1, 9))},
        },
        "source": "simulator.py + student.py via Channel",
    }
    (output / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    render_svg(
        output / "arrival_rate.svg",
        "到达率与按时完成率",
        "到达率（倍基准值）",
        "按时完成率（%）",
        chart_series(rows, "arrival_rate", scale=100),
    )
    render_svg(
        output / "node_count_latency.svg",
        "节点数量与成功任务平均时延",
        "在线节点数（个）",
        "平均服务时延（秒）",
        chart_series(rows, "node_count_latency"),
    )
    render_svg(
        output / "failure_rate.svg",
        "节点故障比例与按时完成率",
        "离线节点比例（%）",
        "按时完成率（%）",
        chart_series(rows, "failure_rate", scale=100),
    )
    render_svg(
        output / "policy_cost.svg",
        "不同场景下各策略单位成功成本",
        "仿真类别（H1–H8）",
        "成本单位/成功任务",
        chart_series(rows, "policy_cost"),
    )
    print("生成 {} 条测量记录，输出目录：{}".format(len(rows), output))
    print("图表：arrival_rate.svg, node_count_latency.svg, failure_rate.svg, policy_cost.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "results" / "generated",
    )
    args = parser.parse_args()
    output = args.output
    if not output.is_absolute():
        output = PROJECT_ROOT / output
    run(args.seed, output)


if __name__ == "__main__":
    main()
