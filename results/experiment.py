import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from channel import Channel
from public_cases import agent, register, request, task
from simulator import scenario, simulate


MODES = ("random", "round_robin", "least_load", "custom")


def run(events, mode, seed):
    channel = Channel()
    try:
        return simulate(channel, events, mode, False)
    finally:
        channel.close()


def scale_arrivals(events, factor):
    scaled = []
    for event in events:
        item = dict(event)
        if "time" in item:
            item["time"] = item["time"] * factor
        if item["type"] == "request":
            task_data = dict(item["task"])
            arrival = item["time"]
            original = event["task"]["deadline"] - event["time"]
            task_data["deadline"] = arrival + original
            item["task"] = task_data
        scaled.append(item)
    return scaled


def node_scenario(node_count, task_count=200, seed=42):
    import random
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2", "s3"]
    nodes = [agent(f"A{i}", [skills[i % len(skills)]],
                   rng.randint(1, 4), rng.randint(1, 10), rng.randint(1, 8))
             for i in range(node_count)]
    events = [register(node) for node in nodes]
    now = 0
    for i in range(task_count):
        now += int(rng.expovariate(2))
        skill = rng.choice(skills)
        events.append(request(task(f"N{i}", skill, now + rng.randint(12, 40)), now))
    return events


def fault_scenario(fault_count, seed=42):
    events = scenario(6, seed, 300)
    offline = [event for event in events if event["type"] == "offline"]
    kept = set(event["id"] for event in offline[:fault_count])
    return [event for event in events
            if event["type"] != "offline" or event["id"] in kept]


def line_chart(filename, title, xlabel, ylabel, series, x_values):
    width, height = 760, 430
    left, right, top, bottom = 70, 25, 35, 55
    plot_w, plot_h = width - left - right, height - top - bottom
    all_y = [value for values in series.values() for value in values]
    y_max = max(all_y) if all_y else 1
    y_max = max(y_max, 0.01)
    colors = {"random": "#d62728", "round_robin": "#1f77b4",
              "least_load": "#2ca02c", "custom": "#9467bd"}
    def sx(i):
        if len(x_values) == 1:
            return left + plot_w / 2
        return left + i * plot_w / (len(x_values) - 1)
    def sy(value):
        return top + plot_h - value / y_max * plot_h
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
             f'<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{width/2}" y="22" text-anchor="middle" font-size="16">{title}</text>']
    for i in range(6):
        y = top + i * plot_h / 5
        value = y_max * (5 - i) / 5
        parts.append(f'<line x1="{left}" y1="{y}" x2="{width-right}" y2="{y}" stroke="#ddd"/>')
        parts.append(f'<text x="{left-8}" y="{y+4}" text-anchor="end" font-size="11">{value:.2f}</text>')
    for i, x in enumerate(x_values):
        x_pos = sx(i)
        parts.append(f'<text x="{x_pos}" y="{height-bottom+25}" text-anchor="middle" font-size="11">{x}</text>')
    parts.append(f'<text x="{left+plot_w/2}" y="{height-10}" text-anchor="middle" font-size="12">{xlabel}</text>')
    parts.append(f'<text x="18" y="{top+plot_h/2}" text-anchor="middle" font-size="12" transform="rotate(-90 18 {top+plot_h/2})">{ylabel}</text>')
    for mode, values in series.items():
        points = " ".join(f"{sx(i):.1f},{sy(v):.1f}" for i, v in enumerate(values))
        parts.append(f'<polyline fill="none" stroke="{colors[mode]}" stroke-width="2" points="{points}"/>')
        for i, value in enumerate(values):
            parts.append(f'<circle cx="{sx(i):.1f}" cy="{sy(value):.1f}" r="3" fill="{colors[mode]}"/>')
        legend_y = top + list(series).index(mode) * 18
        parts.append(f'<line x1="{width-150}" y1="{legend_y}" x2="{width-125}" y2="{legend_y}" stroke="{colors[mode]}" stroke-width="3"/>')
        parts.append(f'<text x="{width-120}" y="{legend_y+4}" font-size="11">{mode}</text>')
    parts.append("</svg>")
    (Path(__file__).resolve().parent / filename).write_text("\n".join(parts), encoding="utf-8")


def main():
    base = Path(__file__).resolve().parent
    rows = []

    arrival_series = {mode: [] for mode in MODES}
    for factor in (0.5, 1.0, 1.5, 2.0):
        events = scale_arrivals(scenario(3, 42, 400), factor)
        for mode in MODES:
            metrics = run(events, mode, 42)
            arrival_series[mode].append(metrics["rate"])
            rows.append(["arrival", factor, mode, metrics])
    line_chart("arrival_rate.svg", "到达率与按时完成率", "时间缩放倍数", "按时完成率", arrival_series, [0.5, 1.0, 1.5, 2.0])

    node_series = {mode: [] for mode in MODES}
    for count in (5, 10, 20, 40):
        events = node_scenario(count)
        for mode in MODES:
            metrics = run(events, mode, 42)
            node_series[mode].append(metrics["latency"])
            rows.append(["nodes", count, mode, metrics])
    line_chart("node_latency.svg", "节点数量与平均归一化时延", "节点数量", "归一化平均时延", node_series, [5, 10, 20, 40])

    fault_series = {mode: [] for mode in MODES}
    for fault_count in (0, 2, 5, 10):
        events = fault_scenario(fault_count)
        for mode in MODES:
            metrics = run(events, mode, 42)
            fault_series[mode].append(metrics["rate"])
            rows.append(["fault", fault_count, mode, metrics])
    line_chart("fault_completion.svg", "故障比例与完成率", "离线节点数", "按时完成率", fault_series, [0, 2, 5, 10])

    cost_series = {mode: [] for mode in MODES}
    events = scenario(8, 42, 600)
    for mode in MODES:
        metrics = run(events, mode, 42)
        cost_series[mode].append(metrics["cost"] if metrics["cost"] is not None else 0)
        rows.append(["cost", 600, mode, metrics])
    line_chart("strategy_cost.svg", "各策略单位成功任务成本", "策略索引", "单位成功成本", cost_series, list(MODES))

    with (base / "raw_metrics.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["experiment", "x", "mode", "rate", "latency", "cost", "fairness", "blocked", "throughput", "utilization"])
        for experiment, x, mode, metrics in rows:
            writer.writerow([experiment, x, mode, metrics["rate"], metrics["latency"],
                             metrics["cost"], metrics["fairness"], metrics["blocked"],
                             metrics["throughput"], metrics["utilization"]])
    print("已生成 raw_metrics.csv 和四张 SVG 图")


if __name__ == "__main__":
    main()
