"""AgentSwitch 对照实验：四张图、原始数据和参数记录。仅用标准库生成 SVG。"""
import csv
import html
import json
import os
import random
import sys
from pathlib import Path

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from channel import Channel
from public_cases import agent, event, register, request, task
from simulator import simulate

OUT = Path(__file__).resolve().parent
SEED = 42
MODES = ["random", "round_robin", "least_load", "custom"]
COLORS = {
    "random": "#d62728",
    "round_robin": "#1f77b4",
    "least_load": "#2ca02c",
    "custom": "#9467bd",
}


def build_events(node_count, n_requests, arrival_scale=1.0, faults=0.0,
                 seed=SEED, recovery=20):
    """生成可控事件序列；arrival_scale 缩放到达时间但保留允许时长。"""
    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(max(2, node_count // 5 + 3))]
    nodes = [
        agent(f"A{i}", [skills[i % len(skills)]],
              rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
        for i in range(node_count)
    ]
    events = [register(a) for a in nodes]
    arrivals = []
    time = 0
    for i in range(n_requests):
        time += max(1, int(rng.expovariate(node_count / 40)))
        arrival = time * arrival_scale
        deadline = arrival + rng.randint(12, 60)
        events.append(request(task(f"T{i}", rng.choice(skills), deadline), arrival))
        arrivals.append(arrival)

    max_arrival = max(arrivals) if arrivals else 1
    if faults:
        chosen = rng.sample(nodes, int(node_count * faults))
        when = max_arrival / 2
        for a in chosen:
            events.append(event("offline", when, id=a["id"]))
            events.append(register(a, when + recovery))
    return events, max_arrival


def measure(events, mode):
    """运行仿真并额外计算成功任务的真实交付时延。"""
    records = []
    ch = Channel()
    try:
        def recorder(e):
            actions = ch(e)
            records.append((e, actions))
            return actions

        metrics = simulate(recorder, events, mode, False)
    finally:
        ch.close()

    arrivals = {e["task"]["id"]: e["time"] for e in events if e["type"] == "request"}
    deadlines = {e["task"]["id"]: e["task"]["deadline"]
                 for e in events if e["type"] == "request"}
    delays = []
    for e, actions in records:
        for action in actions:
            if isinstance(action, list) and action and action[0] == "result":
                tid = action[1]
                delays.append(e["time"] - arrivals[tid])
    metrics["raw_latency"] = sum(delays) / len(delays) if delays else None
    metrics["successes"] = len(delays)
    metrics["total"] = len(arrivals)
    metrics["allowed"] = sum(deadlines.values()) / len(deadlines) if deadlines else 0
    return metrics


def run_grid(cases):
    """cases: [(x, events), ...]，返回 mode -> [(x, metrics), ...]。"""
    result = {m: [] for m in MODES}
    for x, events in cases:
        for mode in MODES:
            result[mode].append((x, measure(events, mode)))
    return result


def svg_chart(title, xlabel, ylabel, series, path, ymax=None, fmt="{:.2f}"):
    """series: [(label, [(x, y), ...]), ...]。"""
    w, h = 760, 460
    left, right, top, bottom = 86, 190, 58, 68
    all_xy = [(x, y) for _, pts in series for x, y in pts if y is not None]
    xs = [p[0] for p in all_xy]
    ys = [p[1] for p in all_xy]
    xmin, xmax = (min(xs), max(xs)) if xs else (0, 1)
    if xmin == xmax:
        xmax = xmin + 1
    ymin = 0
    ymax = ymax if ymax is not None else (max(ys) if ys else 1) * 1.15
    if ymax <= ymin:
        ymax = ymin + 1

    def px(x):
        return left + (x - xmin) / (xmax - xmin) * (w - left - right)

    def py(y):
        return h - bottom - (y - ymin) / (ymax - ymin) * (h - top - bottom)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{w/2}" y="30" text-anchor="middle" font-size="19" '
        f'font-family="Arial,Microsoft YaHei" fill="#222">{html.escape(title)}</text>',
    ]

    for i in range(6):
        y = ymin + (ymax - ymin) * i / 5
        yy = py(y)
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{w-right}" y2="{yy:.1f}" '
                     f'stroke="#e8e8e8"/>')
        parts.append(f'<text x="{left-10}" y="{yy+4:.1f}" text-anchor="end" '
                     f'font-size="12" font-family="Arial" fill="#555">{fmt.format(y)}</text>')

    for x, _ in (series[0][1] if series else []):
        xx = px(x)
        parts.append(f'<text x="{xx:.1f}" y="{h-bottom+24}" text-anchor="middle" '
                     f'font-size="12" font-family="Arial" fill="#555">{x:g}</text>')

    parts.append(f'<line x1="{left}" y1="{h-bottom}" x2="{w-right}" y2="{h-bottom}" stroke="#333"/>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{h-bottom}" stroke="#333"/>')
    parts.append(f'<text x="{w/2}" y="{h-18}" text-anchor="middle" font-size="14" '
                 f'font-family="Arial,Microsoft YaHei" fill="#333">{html.escape(xlabel)}</text>')
    parts.append(f'<text x="22" y="{h/2}" transform="rotate(-90 22 {h/2})" '
                 f'text-anchor="middle" font-size="14" '
                 f'font-family="Arial,Microsoft YaHei" fill="#333">{html.escape(ylabel)}</text>')

    for idx, (label, pts) in enumerate(series):
        color = COLORS.get(label, "#333333")
        valid = [(x, y) for x, y in pts if y is not None]
        if valid:
            points = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in valid)
            parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" '
                         f'stroke-width="2.5"/>')
        for x, y in pts:
            if y is None:
                parts.append(f'<text x="{px(x):.1f}" y="{py(0):.1f}" text-anchor="middle" '
                             f'font-size="11" fill="#888">无可用数据</text>')
                continue
            parts.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="4" '
                         f'fill="{color}"/>')
        ly = top + 12 + idx * 26
        parts.append(f'<line x1="{w-right+18}" y1="{ly-5}" x2="{w-right+48}" y2="{ly-5}" '
                     f'stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{w-right+56}" y="{ly}" font-size="13" '
                     f'font-family="Arial,Microsoft YaHei" fill="#333">{html.escape(label)}</text>')

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def save_raw(rows):
    with (OUT / "raw_data.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["experiment", "x", "strategy", "value", "successes", "total", "note"])
        writer.writerows(rows)


def main():
    print("开始对照实验，固定随机种子", SEED)
    raw = []

    # 图 1：到达率与按时完成率（scale 越小，到达率越高）
    arrival_cases = []
    for scale in [1.0, 0.25, 0.1, 0.05, 0.02, 0.01]:
        events, max_arrival = build_events(10, 120, arrival_scale=scale)
        arrival_cases.append((120 / max_arrival, events))
    grid = run_grid(arrival_cases)
    series = []
    for mode in MODES:
        pts = []
        for x, m in grid[mode]:
            pts.append((x, m["rate"] * 100))
            raw.append(["arrival_rate", f"{x:.3f}", mode, f"{m['rate']*100:.2f}",
                        m["successes"], m["total"], "按时完成率(%)"])
        series.append((mode, pts))
    svg_chart("图1 到达率与按时完成率", "到达率（请求/秒）", "按时完成率（%）",
              series, OUT / "arrival_rate.svg", ymax=100, fmt="{:.0f}")

    # 图 2：节点数量与平均服务时延（秒）
    node_cases = [(n, build_events(n, 120)[0]) for n in [5, 10, 20, 30]]
    grid = run_grid(node_cases)
    series = []
    for mode in MODES:
        pts = []
        for x, m in grid[mode]:
            pts.append((x, m["raw_latency"]))
            raw.append(["node_count", x, mode,
                        "" if m["raw_latency"] is None else f"{m['raw_latency']:.3f}",
                        m["successes"], m["total"],
                        f"平均服务时延(秒), 成功率={m['rate']:.3f}"])
        series.append((mode, pts))
    svg_chart("图2 节点数量与平均服务时延", "节点数量（个）", "平均服务时延（秒）",
              series, OUT / "node_count.svg", fmt="{:.1f}")

    # 图 3：故障比例与完成率（压缩到达 + 延长恢复时间）
    fault_cases = [
        (f, build_events(20, 300, arrival_scale=0.2, faults=f, recovery=120)[0])
        for f in [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    ]
    grid = run_grid(fault_cases)
    series = []
    for mode in MODES:
        pts = []
        for x, m in grid[mode]:
            pts.append((x * 100, m["rate"] * 100))
            raw.append(["fault_ratio", f"{x*100:.0f}", mode, f"{m['rate']*100:.2f}",
                        m["successes"], m["total"], "完成率(%)"])
        series.append((mode, pts))
    svg_chart("图3 故障节点比例与完成率", "故障节点比例（%）", "完成率（%）",
              series, OUT / "fault_ratio.svg", ymax=100, fmt="{:.0f}")

    # 图 4：策略与单位成功成本
    events = build_events(40, 600, seed=SEED)[0]
    cost_series = []
    for mode in MODES:
        m = measure(events, mode)
        cost = m["cost"]
        cost_series.append((mode, [(MODES.index(mode), cost)]))
        raw.append(["strategy_cost", mode, mode,
                    "" if cost is None else f"{cost:.3f}",
                    m["successes"], m["total"],
                    "无可用数据" if cost is None else "单位成功成本(仿真单位)"])
    svg_chart("图4 各策略单位成功成本", "策略", "单位成功成本（仿真单位）",
              cost_series, OUT / "strategy_cost.svg", fmt="{:.2f}")

    # X 轴策略名替换
    p = OUT / "strategy_cost.svg"
    text = p.read_text(encoding="utf-8")
    for value, label in enumerate(MODES):
        old = f'text-anchor="middle" font-size="12" font-family="Arial" fill="#555">{value}</text>'
        new = f'text-anchor="middle" font-size="12" font-family="Arial" fill="#555">{label}</text>'
        text = text.replace(old, new)
    p.write_text(text, encoding="utf-8")

    save_raw(raw)
    (OUT / "params.json").write_text(json.dumps({
        "seed": SEED,
        "modes": MODES,
        "arrival_requests": 120,
        "node_requests": 120,
        "fault_requests": 300,
        "cost_requests": 600,
        "arrival_scales": [1.0, 0.25, 0.1, 0.05, 0.02, 0.01],
        "fault_ratios": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
        "fault_recovery_seconds": 120,
        "chart_format": "SVG（可用浏览器打开）",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("完成：arrival_rate.svg / node_count.svg / fault_ratio.svg / strategy_cost.svg")
    print("数据：raw_data.csv，参数：params.json")


if __name__ == "__main__":
    main()
