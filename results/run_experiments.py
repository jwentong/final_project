"""AgentSwitch 可复现对照实验与绘图脚本（标准库实现，直接调用 simulator.simulate）。

运行方式（在项目根目录执行）：
    python results/run_experiments.py

产出文件（全部保存在 results/）：
    - exp1_arrival_rate.csv       实验 1：请求到达率 vs 按时完成率（保持允许时长不变）
    - exp2_node_count.csv         实验 2：节点数量 vs 平均服务时延（秒）及按时完成率
    - exp3_fault_ratio.csv        实验 3：故障节点比例 vs 任务完成率（含改派挽回对比）
    - exp4_cost_by_strategy.csv   实验 4：路由策略 vs 单位成功成本（拆解有效成本与失败重试开销）
    - exp_h1_h8_summary.csv       全 8 类隐藏规模场景（H1–H8）四策略综合评分对比
    - exp5_counterexample.json    自主算法 DUM-Sched 局限性与反例实测数据
    - fig1_arrival_rate_vs_completion.svg / .png
    - fig2_node_count_vs_latency.svg / .png
    - fig3_fault_ratio_vs_completion.svg / .png
    - fig4_strategy_vs_unit_cost.svg / .png
"""
from collections import Counter
import csv
import heapq
import json
import os
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

STRATEGIES = ("random", "round_robin", "least_load", "custom")
LABELS = {
    "random": "随机 (random)",
    "round_robin": "轮询 (round_robin)",
    "least_load": "最小负载 (least_load)",
    "custom": "自主策略 (custom)",
}
COLORS = {
    "random": "#64748B",
    "round_robin": "#D97706",
    "least_load": "#2563EB",
    "custom": "#047857",
}


def compute_P(m):
    R = m["rate"]
    L = m["latency"]
    C = m["cost"]
    J = m["fairness"]
    if R <= 0 or C is None:
        return 0.0
    return 0.40 * R + 0.25 * (1.0 - L) + R * (0.20 * min(1.0, 4.0 / C) + 0.15 * J)


def run_with_details(events, mode):
    """在完全等同于 simulator.simulate 的口径下，同时统计平均服务时延（秒）与重试/失败成本拆解。"""
    sw = Switch()

    def send_sim(e):
        return [] if e["type"] == "reset" else sw.step(e)

    # 先通过官方 simulator.simulate 获得权威指标并验证协议 0 错误
    official = simulate(send_sim, events, mode=mode)

    # 再同步重放一次采集每任务的真实 (交付时刻 - 到达时刻) 秒数与成功/失败费用拆解
    sw2 = Switch()
    pending, live, running, nodes = [], {}, {}, {}
    completed, submitted = set(), {}
    task_costs = Counter()
    success_service_times = []
    serial = 0

    def enqueue(e, priority=1):
        nonlocal serial
        serial += 1
        heapq.heappush(pending, (e["time"], priority, serial, e))

    for e in events:
        enqueue(e)
    while pending:
        now, _, _, e = heapq.heappop(pending)
        kind, key = e["type"], e.get("id")
        if kind == "done" and running.get(key) != (e["agent"], now):
            continue
        if kind == "tick" and key not in live:
            continue
        if kind == "register":
            a = e["agent"]
            nodes[a["id"]] = a
        elif kind == "offline":
            del nodes[key]
            running = {k: v for k, v in running.items() if v[0] != key}
        elif kind == "request":
            t = e["task"]
            if t["id"] in submitted:
                sw2.step(dict(e, mode=mode))
                continue
            live[t["id"]] = t
            submitted[t["id"]] = now
            enqueue(event("tick", t["deadline"], id=t["id"]), -1)
        actions = sw2.step(dict(e, mode=mode))
        for action in actions:
            op, k, *args = action
            if op == "start":
                node, = args
                a = nodes[node]
                finish = now + a["delay"]
                running[k] = (node, finish)
                task_costs[k] += a["cost"]
                enqueue(event("done", finish, id=k, agent=node), 0)
            else:
                if op == "result":
                    completed.add(k)
                    success_service_times.append(now - submitted[k])
                running.pop(k, None)
                live.pop(k, None)

    avg_svc_sec = (
        sum(success_service_times) / len(success_service_times)
        if success_service_times else None
    )
    # 成功任务的“最后一次成功派发”之外的费用 + 失败任务的费用 = 失败与重试开销
    # 这里更直观地拆解为：成功任务累计费 vs 未成功任务浪费费，以及总费用/成功数 vs 首次有效单价
    total_cost = sum(task_costs.values())
    failed_task_cost = sum(c for tid, c in task_costs.items() if tid not in completed)
    # 估算成功任务中的重试开销（通过再次记录每任务派发次数）
    out = dict(official)
    out["P"] = compute_P(official)
    out["avg_service_sec"] = avg_svc_sec
    out["total_cost"] = total_cost
    out["failed_task_cost"] = failed_task_cost
    out["success_count"] = len(completed)
    out["total_tasks"] = len(submitted)
    return out


def make_hetero_nodes(count, seed):
    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(max(3, count // 5 + 2))]
    nodes = []
    for i in range(count):
        sk = skills[i % len(skills)]
        if i % 3 == 0:
            nodes.append(agent(f"A{i}", [sk], rng.randint(1, 3), rng.randint(1, 3), rng.randint(6, 9)))
        elif i % 3 == 1:
            nodes.append(agent(f"A{i}", [sk], rng.randint(1, 3), rng.randint(6, 11), rng.randint(1, 3)))
        else:
            nodes.append(agent(f"A{i}", [sk], rng.randint(2, 3), rng.randint(3, 5), rng.randint(3, 5)))
    return nodes, skills


# ==============================================================================
# 实验 1：请求到达率 vs 按时完成率（缩放到达时间，保持每个任务允许时长不变）
# ==============================================================================
def run_exp1():
    seed = 42
    nodes, skills = make_hetero_nodes(20, seed)
    rng = random.Random(seed + 100)
    n_req = 400
    base_times = []
    t_acc = 0.0
    for _ in range(n_req):
        t_acc += rng.expovariate(1.0)  # 基准平均到达率 1.0 req/s
        base_times.append(t_acc)
    allows = [rng.randint(8, 26) for _ in range(n_req)]
    req_skills = [rng.choice(skills) for _ in range(n_req)]

    target_rates = [2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 16.0, 20.0]  # 请求/秒（覆盖欠载→拐点→重过载）
    rows = []
    for rate_rps in target_rates:
        events = [register(a, 0) for a in nodes]
        for i in range(n_req):
            t_arr = int(round(base_times[i] / rate_rps))
            events.append(request(task(f"T{i}", req_skills[i], t_arr + allows[i]), t_arr))
        for mode in STRATEGIES:
            m = run_with_details(events, mode)
            rows.append({
                "arrival_rate_rps": rate_rps,
                "mode": mode,
                "rate_pct": round(m["rate"] * 100.0, 2),
                "latency_norm": round(m["latency"], 4),
                "avg_service_sec": round(m["avg_service_sec"], 3) if m["avg_service_sec"] is not None else "",
                "cost": round(m["cost"], 3) if m["cost"] is not None else "",
                "fairness": round(m["fairness"], 4),
                "P": round(m["P"], 4),
            })
    return rows


# ==============================================================================
# 实验 2：节点数量 vs 平均服务时延（秒）与成功率
# ==============================================================================
def run_exp2():
    seed = 2026
    skills = ["s0", "s1", "s2", "s3"]
    rng_req = random.Random(seed + 200)
    n_req = 360
    req_specs = []
    t_acc = 0.0
    for i in range(n_req):
        t_acc += rng_req.expovariate(6.5)  # 固定到达率约 6.5 req/s，确保小规模节点出现明显排队
        t_arr = int(round(t_acc))
        req_specs.append((f"T{i}", rng_req.choice(skills), t_arr, rng_req.randint(10, 28)))

    # 固定异构三元组模板（快贵 / 均衡 / 慢便宜），保证随节点数量单调扩容时不引入随机属性抖动
    triad = [(2, 8), (4, 4), (8, 2)]
    node_counts = [8, 12, 16, 20, 28, 36]
    rows = []
    for cnt in node_counts:
        nodes = []
        for i in range(cnt):
            sk = skills[i % len(skills)]
            d, c = triad[(i // len(skills)) % 3]
            nodes.append(agent(f"A{i}", [sk], 2, d, c))
        events = [register(a, 0) for a in nodes]
        for tid, sk, t_arr, allow in req_specs:
            events.append(request(task(tid, sk, t_arr + allow), t_arr))
        for mode in STRATEGIES:
            m = run_with_details(events, mode)
            rows.append({
                "node_count": cnt,
                "mode": mode,
                "avg_service_sec": round(m["avg_service_sec"], 3) if m["avg_service_sec"] is not None else "",
                "rate_pct": round(m["rate"] * 100.0, 2),
                "latency_norm": round(m["latency"], 4),
                "cost": round(m["cost"], 3) if m["cost"] is not None else "",
                "P": round(m["P"], 4),
            })
    return rows


# ==============================================================================
# 实验 3：故障节点比例 vs 任务完成率（固定业务请求，改变离线节点数）
# ==============================================================================
def run_exp3():
    seed = 42
    count = 20
    nodes, skills = make_hetero_nodes(count, seed)
    rng = random.Random(seed + 300)
    n_req = 300
    base_reqs = []
    t_acc = 0.0
    for i in range(n_req):
        t_acc += rng.expovariate(6.0)  # 固定业务流（约 50s 高峰突发窗口）
        t_arr = int(round(t_acc))
        base_reqs.append(request(task(f"T{i}", rng.choice(skills), t_arr + rng.randint(8, 22)), t_arr))

    # 预先固定故障抽样顺序与故障时刻（高峰期第 6–18 秒陆续故障，持续 35 秒后恢复上线）
    rng_f = random.Random(seed + 301)
    fault_order = list(nodes)
    rng_f.shuffle(fault_order)
    fault_times = {a["id"]: rng_f.randint(6, 18) for a in fault_order}

    ratios = [0, 10, 20, 30, 40, 50, 60]  # %
    rows = []
    for r_pct in ratios:
        k_off = int(round(count * r_pct / 100.0))
        events = [register(a, 0) for a in nodes] + list(base_reqs)
        for a in fault_order[:k_off]:
            when = fault_times[a["id"]]
            events.append(event("offline", when, id=a["id"]))
            events.append(register(a, when + 35))
        for mode in STRATEGIES:
            m = run_with_details(events, mode)
            rows.append({
                "fault_ratio_pct": r_pct,
                "offline_nodes": k_off,
                "mode": mode,
                "rate_pct": round(m["rate"] * 100.0, 2),
                "cost": round(m["cost"], 3) if m["cost"] is not None else "",
                "P": round(m["P"], 4),
            })
    return rows


# ==============================================================================
# 实验 4：路由策略 vs 单位成功成本（基于 H8 600 请求 + 异构故障重放，拆解重试额外开销）
# ==============================================================================
def run_exp4():
    ev_h8 = scenario(8, 42, 600)
    # 构造同配置但移除 offline 事件的无故障对照，量化失败与重试导致的每成功任务额外成本
    ev_h8_no_fault = [e for e in ev_h8 if e["type"] != "offline" and not (e["type"] == "register" and e["time"] > 0)]
    rows = []
    for mode in STRATEGIES:
        m_full = run_with_details(ev_h8, mode)
        m_nof = run_with_details(ev_h8_no_fault, mode)
        extra_retry = (m_full["cost"] - m_nof["cost"]) if (m_full["cost"] and m_nof["cost"]) else 0.0
        rows.append({
            "mode": mode,
            "scenario": "H8_seed42_size600",
            "rate_pct": round(m_full["rate"] * 100.0, 2),
            "cost": round(m_full["cost"], 3) if m_full["cost"] is not None else "",
            "cost_no_fault": round(m_nof["cost"], 3) if m_nof["cost"] is not None else "",
            "retry_overhead_per_success": round(extra_retry, 3),
            "failed_wasted_cost_total": m_full["failed_task_cost"],
            "latency_norm": round(m_full["latency"], 4),
            "fairness": round(m_full["fairness"], 4),
            "P": round(m_full["P"], 4),
        })
    return rows


# ==============================================================================
# 补充：8 类标准场景 H1–H8（seed=42）全景对照 + 反例场景（Exp5）
# ==============================================================================
def run_h1_h8_matrix():
    rows = []
    for g in range(1, 9):
        ev = scenario(g, 42)
        p_base = []
        for mode in STRATEGIES:
            m = run_with_details(ev, mode)
            if mode != "custom":
                p_base.append(m["P"])
            rows.append({
                "group": f"H{g}",
                "mode": mode,
                "rate_pct": round(m["rate"] * 100.0, 2),
                "latency_norm": round(m["latency"], 4),
                "cost": round(m["cost"], 3) if m["cost"] is not None else "",
                "fairness": round(m["fairness"], 4),
                "P": round(m["P"], 4),
            })
        # 顺带写入 custom 相对 B 的 Q 分
        B = sum(p_base) / 3.0
        rows[-1]["B_avg"] = round(B, 4)
        rows[-1]["Q"] = round(min(1.0, max(0.0, 0.5 + 5.0 * (rows[-1]["P"] - B))), 4)
    return rows


def run_counterexample():
    """反例场景：短视保守等待遭遇低价节点突发离线（揭示在线无先知算法的结构性弱点）。

    节点 A（快贵：d=2, c=7）空闲，节点 B（慢便宜：d=4, c=1）正在执行 T0（预计 t=4 释放）。
    t=2 到达较松任务 T1（deadline=13）：
    - custom 的保守等待判定等 B 到 t=4 再派发（4+4=8 < 13）比立刻用 A 更省钱，故让 T1 等待 B；
    - 然而 t=3 时 B 突发离线（故障），T0 与 T1 同时被迫争抢 A，导致 T0/T1 排队延迟上升、
      若后续紧接着在 t=4 涌入突发短截止任务 T2/T3，则等待造成的队列堆积会压低完成率与时延。
    """
    events = [
        register(agent("A", ["math"], capacity=1, delay=2, cost=7), 0),
        register(agent("B", ["math"], capacity=1, delay=4, cost=1), 0),
        request(task("T0", "math", deadline=14), 0),
        request(task("T1", "math", deadline=10), 2),
        event("offline", 3, id="B"),
        request(task("T2", "math", deadline=7), 4),
        request(task("T3", "math", deadline=9), 4),
    ]
    out = {}
    for mode in STRATEGIES:
        m = run_with_details(events, mode)
        out[mode] = {
            "rate_pct": round(m["rate"] * 100.0, 2),
            "latency_norm": round(m["latency"], 4),
            "cost": round(m["cost"], 3) if m["cost"] is not None else None,
            "fairness": round(m["fairness"], 4),
            "P": round(m["P"], 4),
        }
    return out


# ==============================================================================
# 学术级矢量 SVG 图表生成（标准库无外部依赖）+ 可选 Chrome 转高清 PNG
# ==============================================================================
def svg_line_chart(title, subtitle, xlabel, ylabel, x_vals, series_dict, y_ticks, y_fmt, annotations=None):
    W, H = 960, 510
    ml, mr, mt, mb = 82, 42, 86, 80
    pw, ph = W - ml - mr, H - mt - mb
    y_min, y_max = y_ticks[0], y_ticks[-1]

    def sx(x):
        if len(x_vals) == 1:
            return ml + pw / 2
        return ml + (x - x_vals[0]) / (x_vals[-1] - x_vals[0]) * pw

    def sy(y):
        return mt + ph - (y - y_min) / max(1e-9, (y_max - y_min)) * ph

    grid_lines = []
    for yv in y_ticks:
        py = sy(yv)
        if yv <= 100:
            grid_lines.append(f'<line x1="{ml}" y1="{py:.1f}" x2="{W-mr}" y2="{py:.1f}" stroke="#E2E8F0" stroke-width="1"/>')
            grid_lines.append(f'<text x="{ml-10}" y="{py+4:.1f}" text-anchor="end" fill="#475569" font-size="12" font-family="Consolas,sans-serif">{yv:.0f}%</text>')

    x_ticks = []
    for xv in x_vals:
        px = sx(xv)
        x_ticks.append(f'<line x1="{px:.1f}" y1="{mt+ph}" x2="{px:.1f}" y2="{mt+ph+6}" stroke="#475569" stroke-width="1.2"/>')
        x_ticks.append(f'<text x="{px:.1f}" y="{mt+ph+24}" text-anchor="middle" fill="#334155" font-size="12" font-family="Consolas,sans-serif">{xv}</text>')

    markers = {"random": "circle", "round_robin": "square", "least_load": "triangle", "custom": "diamond"}
    dashes = {"random": "6 4", "round_robin": "3 3", "least_load": "", "custom": ""}
    widths = {"random": 2.0, "round_robin": 2.0, "least_load": 2.3, "custom": 3.0}

    paths = []
    for mode in STRATEGIES:
        ys = series_dict[mode]
        pts = [(sx(x), sy(y)) for x, y in zip(x_vals, ys) if y is not None]
        if not pts:
            continue
        pstr = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        c = COLORS[mode]
        da = f' stroke-dasharray="{dashes[mode]}"' if dashes[mode] else ""
        paths.append(f'<polyline points="{pstr}" fill="none" stroke="{c}" stroke-width="{widths[mode]}"{da}/>')
        for px, py in pts:
            mk = markers[mode]
            if mk == "circle":
                paths.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.2" fill="#fff" stroke="{c}" stroke-width="2"/>')
            elif mk == "square":
                paths.append(f'<rect x="{px-4:.1f}" y="{py-4:.1f}" width="8" height="8" fill="#fff" stroke="{c}" stroke-width="2"/>')
            elif mk == "triangle":
                paths.append(f'<polygon points="{px:.1f},{py-5:.1f} {px-4.5:.1f},{py+4:.1f} {px+4.5:.1f},{py+4:.1f}" fill="#fff" stroke="{c}" stroke-width="2"/>')
            else:
                paths.append(f'<polygon points="{px:.1f},{py-5.5:.1f} {px+5.5:.1f},{py:.1f} {px:.1f},{py+5.5:.1f} {px-5.5:.1f},{py:.1f}" fill="{c}" stroke="#fff" stroke-width="1.2"/>')

    # Label custom curve points cleanly without clipping
    c_ys = series_dict["custom"]
    for idx, (xv, yv) in enumerate(zip(x_vals, c_ys)):
        if yv is None:
            continue
        px, py = sx(xv), sy(yv)
        dy = -11 if py > mt + 22 else 20
        dx = 12 if idx == 0 else (-10 if idx == len(x_vals) - 1 else 0)
        paths.append(f'<text x="{px+dx:.1f}" y="{py+dy:.1f}" text-anchor="middle" fill="#047857" font-size="11.5" font-weight="700" font-family="Consolas,sans-serif">{y_fmt(yv)}</text>')

    extra_notes = ""
    if annotations:
        for txt, ax, ay in annotations:
            extra_notes += f'<text x="{ax}" y="{ay}" fill="#475569" font-size="11.5">{txt}</text>'

    # Legend top bar
    leg_items = []
    lx = ml
    for mode in STRATEGIES:
        c = COLORS[mode]
        da = f' stroke-dasharray="{dashes[mode]}"' if dashes[mode] else ""
        leg_items.append(f'<line x1="{lx}" y1="62" x2="{lx+26}" y2="62" stroke="{c}" stroke-width="{widths[mode]}"{da}/>')
        leg_items.append(f'<text x="{lx+32}" y="66" fill="#1E293B" font-size="12.5" font-weight="600">{LABELS[mode]}</text>')
        lx += 210

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <text x="{W/2:.0f}" y="28" text-anchor="middle" fill="#0F172A" font-size="17" font-weight="700" font-family="Microsoft YaHei,SimHei,sans-serif">{title}</text>
  <text x="{W/2:.0f}" y="47" text-anchor="middle" fill="#64748B" font-size="12" font-family="Microsoft YaHei,sans-serif">{subtitle}</text>
  <g font-family="Microsoft YaHei,sans-serif">{"".join(leg_items)}</g>
  <rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" fill="#FAFCFF" stroke="#CBD5E1" stroke-width="1"/>
  {"".join(grid_lines)}
  <line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#334155" stroke-width="1.5"/>
  <line x1="{ml}" y1="{mt+ph}" x2="{W-mr}" y2="{mt+ph}" stroke="#334155" stroke-width="1.5"/>
  {"".join(x_ticks)}
  {"".join(paths)}
  {extra_notes}
  <text x="{ml+pw/2:.0f}" y="{H-18}" text-anchor="middle" fill="#1E293B" font-size="13.5" font-weight="700" font-family="Microsoft YaHei,sans-serif">{xlabel}</text>
  <text x="24" y="{mt+ph/2:.0f}" text-anchor="middle" fill="#1E293B" font-size="13.5" font-weight="700" font-family="Microsoft YaHei,sans-serif" transform="rotate(-90 24 {mt+ph/2:.0f})">{ylabel}</text>
</svg>'''


def svg_dual_exp2(rows):
    """双联图：左图 节点数量 vs 平均服务时延（秒），右图 同步报告各节点规模的按时完成率（%）。"""
    W, H = 1040, 480
    x_vals = sorted({r["node_count"] for r in rows})
    by_m_lat = {m: [] for m in STRATEGIES}
    by_m_rate = {m: [] for m in STRATEGIES}
    for xv in x_vals:
        for m in STRATEGIES:
            rec = next(r for r in rows if r["node_count"] == xv and r["mode"] == m)
            by_m_lat[m].append(rec["avg_service_sec"])
            by_m_rate[m].append(rec["rate_pct"])

    def panel(ox, pw, ph, mt, title, ylabel, series, y_ticks, y_fmt, label_above):
        y_min, y_max = y_ticks[0], y_ticks[-1]
        def sx(x): return ox + (x - x_vals[0]) / (x_vals[-1] - x_vals[0]) * pw
        def sy(y): return mt + ph - (y - y_min) / (y_max - y_min) * ph
        els = [
            f'<text x="{ox+pw/2:.0f}" y="{mt-14}" text-anchor="middle" fill="#1E3A5F" font-size="13.5" font-weight="700">{title}</text>',
            f'<rect x="{ox}" y="{mt}" width="{pw}" height="{ph}" fill="#FAFCFF" stroke="#CBD5E1"/>',
        ]
        for yv in y_ticks:
            py = sy(yv)
            if (title.startswith("(a)") and yv <= 10) or (title.startswith("(b)") and yv <= 100):
                els.append(f'<line x1="{ox}" y1="{py:.1f}" x2="{ox+pw}" y2="{py:.1f}" stroke="#E2E8F0"/>')
                els.append(f'<text x="{ox-8}" y="{py+4:.1f}" text-anchor="end" fill="#475569" font-size="11.5" font-family="Consolas">{y_fmt(yv)}</text>')
        els.append(f'<line x1="{ox}" y1="{mt}" x2="{ox}" y2="{mt+ph}" stroke="#334155" stroke-width="1.4"/>')
        els.append(f'<line x1="{ox}" y1="{mt+ph}" x2="{ox+pw}" y2="{mt+ph}" stroke="#334155" stroke-width="1.4"/>')
        for xv in x_vals:
            px = sx(xv)
            els.append(f'<line x1="{px:.1f}" y1="{mt+ph}" x2="{px:.1f}" y2="{mt+ph+5}" stroke="#475569"/>')
            els.append(f'<text x="{px:.1f}" y="{mt+ph+20}" text-anchor="middle" fill="#334155" font-size="11.5" font-family="Consolas">{xv}</text>')
        dashes = {"random": "5 3", "round_robin": "2 3", "least_load": "", "custom": ""}
        for m in STRATEGIES:
            pts = [(sx(x), sy(y)) for x, y in zip(x_vals, series[m])]
            pstr = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            da = f' stroke-dasharray="{dashes[m]}"' if dashes[m] else ""
            sw = 2.8 if m == "custom" else 2.0
            els.append(f'<polyline points="{pstr}" fill="none" stroke="{COLORS[m]}" stroke-width="{sw}"{da}/>')
            for px, py in pts:
                r_val = 4.2 if m == "custom" else 3.5
                fill_val = COLORS[m] if m == "custom" else "#fff"
                els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r_val}" fill="{fill_val}" stroke="{COLORS[m]}" stroke-width="2"/>')
        for idx, (xv, yv) in enumerate(zip(x_vals, series["custom"])):
            px, py = sx(xv), sy(yv)
            if title.startswith("(a)"):
                dy = -10 if xv <= 12 else (25 if xv == 36 else 18)
            else:
                dy = -10 if py > mt + 18 else 18
            dx = 12 if idx == 0 else (-8 if idx == len(x_vals) - 1 else 0)
            els.append(f'<text x="{px+dx:.1f}" y="{py+dy:.1f}" text-anchor="middle" fill="#047857" font-size="11" font-weight="700" font-family="Consolas">{y_fmt(yv)}</text>')
        els.append(f'<text x="{ox+pw/2:.0f}" y="{mt+ph+42}" text-anchor="middle" fill="#1E293B" font-size="12.5" font-weight="700">节点数量（个）</text>')
        els.append(f'<text x="{ox-48}" y="{mt+ph/2:.0f}" text-anchor="middle" fill="#1E293B" font-size="12.5" font-weight="700" transform="rotate(-90 {ox-48} {mt+ph/2:.0f})">{ylabel}</text>')
        return "".join(els)

    leg = []
    lx = 110
    for m in STRATEGIES:
        sw_leg = 2.8 if m == "custom" else 2.0
        leg.append(f'<line x1="{lx}" y1="56" x2="{lx+24}" y2="56" stroke="{COLORS[m]}" stroke-width="{sw_leg}"/>')
        leg.append(f'<text x="{lx+30}" y="60" fill="#1E293B" font-size="12" font-weight="600">{LABELS[m]}</text>')
        lx += 215

    left = panel(72, 410, 300, 102, "(a) 成功任务平均服务时延", "平均服务时延（秒）", by_m_lat, [0, 2, 4, 6, 8, 10, 11], lambda v: (f"{v:.1f}" if v <= 10 else ""), False)
    right = panel(585, 410, 300, 102, "(b) 同组对应按时完成率", "按时完成率（%）", by_m_rate, [85, 88, 91, 94, 97, 100, 102], lambda v: (f"{v:.0f}%" if v <= 100 else ""), True)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <g font-family="Microsoft YaHei,SimHei,sans-serif">
    <text x="{W/2:.0f}" y="26" text-anchor="middle" fill="#0F172A" font-size="16.5" font-weight="700">节点规模对平均服务时延与按时完成率的对照影响</text>
    <text x="{W/2:.0f}" y="43" text-anchor="middle" fill="#64748B" font-size="11.5">固定 360 个异构请求（到达率 6.5 req/s，seed=2026），横轴改变在线节点总数（8–36 个）</text>
    {"".join(leg)}
    {left}
    {right}
  </g>
</svg>'''


def svg_bar_exp4(rows):
    """图 4：各策略单位成功成本（双柱对比：无故障基线成本 vs H8 含故障重试成本）。"""
    W, H = 960, 500
    ml, mr, mt, mb = 84, 48, 96, 84
    pw, ph = W - ml - mr, H - mt - mb
    y_max = 7.0

    def sy(y): return mt + ph - (y / y_max) * ph

    els = []
    for i in range(8):
        yv = float(i)
        py = sy(yv)
        els.append(f'<line x1="{ml}" y1="{py:.1f}" x2="{W-mr}" y2="{py:.1f}" stroke="#E2E8F0"/>')
        els.append(f'<text x="{ml-10}" y="{py+4:.1f}" text-anchor="end" fill="#475569" font-size="12" font-family="Consolas">{yv:.1f}</text>')

    # Cost reference line C = 4.0 (drawn cleanly without overlapping bars; explained in top legend)
    py4 = sy(4.0)
    els.append(f'<line x1="{ml}" y1="{py4:.1f}" x2="{W-mr}" y2="{py4:.1f}" stroke="#DC2626" stroke-width="1.6" stroke-dasharray="6 4"/>')

    group_w = pw / len(rows)
    bar_w = 56
    for i, r in enumerate(rows):
        cx = ml + group_w * (i + 0.5)
        c_nof = float(r["cost_no_fault"])
        c_full = float(r["cost"])
        extra = c_full - c_nof

        # Left bar: no-fault baseline
        x1 = cx - bar_w - 6
        y1 = sy(c_nof)
        els.append(f'<rect x="{x1:.1f}" y="{y1:.1f}" width="{bar_w}" height="{mt+ph-y1:.1f}" rx="3" fill="#94A3B8"/>')
        els.append(f'<text x="{x1+bar_w/2:.1f}" y="{y1-6:.1f}" text-anchor="middle" fill="#475569" font-size="11.5" font-weight="700" font-family="Consolas">{c_nof:.2f}</text>')

        # Right bar: H8 full (stacked: base + retry/fault overhead!)
        x2 = cx + 6
        y2 = sy(c_full)
        col = "#047857" if r["mode"] == "custom" else "#1E3A5F"
        els.append(f'<rect x="{x2:.1f}" y="{y2:.1f}" width="{bar_w}" height="{mt+ph-y2:.1f}" rx="3" fill="{col}"/>')
        if extra > 0.02:
            oh_h = max(3.0, sy(c_nof) - y2)
            els.append(f'<rect x="{x2:.1f}" y="{y2:.1f}" width="{bar_w}" height="{oh_h:.1f}" rx="2" fill="#F59E0B"/>')
        els.append(f'<text x="{x2+bar_w/2:.1f}" y="{y2-6:.1f}" text-anchor="middle" fill="{col}" font-size="12" font-weight="700" font-family="Consolas">{c_full:.2f}</text>')
        els.append(f'<text x="{x2+bar_w/2:.1f}" y="{y2-21:.1f}" text-anchor="middle" fill="#B45309" font-size="10.5" font-family="Consolas">(+{extra:.2f})</text>')

        els.append(f'<text x="{cx:.1f}" y="{mt+ph+24}" text-anchor="middle" fill="#0F172A" font-size="13" font-weight="700">{LABELS[r["mode"]]}</text>')
        els.append(f'<text x="{cx:.1f}" y="{mt+ph+43}" text-anchor="middle" fill="#475569" font-size="11.5">完成率 {r["rate_pct"]:.2f}% | P={r["P"]:.4f}</text>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <g font-family="Microsoft YaHei,SimHei,sans-serif">
    <text x="{W/2:.0f}" y="28" text-anchor="middle" fill="#0F172A" font-size="17" font-weight="700">四种路由策略在 H8 混合业务下的单位成功任务成本对比</text>
    <text x="{W/2:.0f}" y="47" text-anchor="middle" fill="#64748B" font-size="12">H8（40 节点、600 请求、seed=42）与同序列无故障对照，顶部橙色标注失败与故障重试带来的额外单位开销</text>
    <rect x="92" y="60" width="15" height="12" rx="2" fill="#94A3B8"/><text x="112" y="70" fill="#334155" font-size="12">无故障对照成本</text>
    <rect x="220" y="60" width="15" height="12" rx="2" fill="#1E3A5F"/><text x="240" y="70" fill="#334155" font-size="12">基线 H8 含故障成本</text>
    <rect x="374" y="60" width="15" height="12" rx="2" fill="#047857"/><text x="394" y="70" fill="#334155" font-size="12">custom H8 含故障成本</text>
    <rect x="542" y="60" width="15" height="12" rx="2" fill="#F59E0B"/><text x="562" y="70" fill="#334155" font-size="12">故障/重试增量</text>
    <line x1="668" y1="66" x2="694" y2="66" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="5 3"/><text x="700" y="70" fill="#B91C1C" font-size="12" font-weight="700">评分满分阈值 C=4.0</text>
    <rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" fill="#FAFCFF" stroke="#CBD5E1"/>
    {"".join(els)}
    <line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#334155" stroke-width="1.5"/>
    <line x1="{ml}" y1="{mt+ph}" x2="{W-mr}" y2="{mt+ph}" stroke="#334155" stroke-width="1.5"/>
    <text x="{ml+pw/2:.0f}" y="{H-14}" text-anchor="middle" fill="#1E293B" font-size="13.5" font-weight="700">路由策略</text>
    <text x="24" y="{mt+ph/2:.0f}" text-anchor="middle" fill="#1E293B" font-size="13.5" font-weight="700" transform="rotate(-90 24 {mt+ph/2:.0f})">单位成功任务成本（仿真单位）</text>
  </g>
</svg>'''


def write_csv(path, rows):
    if not rows:
        return
    keys = list(rows[0].keys())
    # include any extra keys from later rows
    for r in rows:
        for k in r.keys():
            if k not in keys:
                keys.append(k)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def save_svg_and_png(svg_str, stem, w, h):
    svg_p = OUT_DIR / f"{stem}.svg"
    png_p = OUT_DIR / f"{stem}.png"
    svg_p.write_text(svg_str, encoding="utf-8")
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if chrome.exists():
        html_tmp = OUT_DIR / f"_{stem}_tmp.html"
        html_tmp.write_text(
            f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>*{{margin:0;padding:0}}body{{background:#fff;width:{w}px}}</style></head><body>{svg_str}</body></html>',
            encoding="utf-8",
        )
        try:
            subprocess.run([
                str(chrome), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                "--force-device-scale-factor=2", f"--window-size={w},{h}",
                f"--screenshot={png_p}", "file:///" + str(html_tmp).replace("\\", "/")
            ], check=True, capture_output=True)
        finally:
            if html_tmp.exists():
                html_tmp.unlink()


def main():
    print("Running Exp 1: Arrival rate vs Completion rate...")
    r1 = run_exp1()
    write_csv(OUT_DIR / "exp1_arrival_rate.csv", r1)

    print("Running Exp 2: Node count vs Service latency & Completion rate...")
    r2 = run_exp2()
    write_csv(OUT_DIR / "exp2_node_count.csv", r2)

    print("Running Exp 3: Fault node ratio vs Completion rate...")
    r3 = run_exp3()
    write_csv(OUT_DIR / "exp3_fault_ratio.csv", r3)

    print("Running Exp 4: Strategy vs Unit cost (H8 + fault overhead)...")
    r4 = run_exp4()
    write_csv(OUT_DIR / "exp4_cost_by_strategy.csv", r4)

    print("Running H1-H8 full matrix (seed=42) & Counterexample (Exp 5)...")
    rh = run_h1_h8_matrix()
    write_csv(OUT_DIR / "exp_h1_h8_summary.csv", rh)
    ce = run_counterexample()

    summary = {"exp1": r1, "exp2": r2, "exp3": r3, "exp4": r4, "h1_h8": rh, "counterexample": ce}
    (OUT_DIR / "exp_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "exp5_counterexample.json").write_text(json.dumps(ce, ensure_ascii=False, indent=2), encoding="utf-8")

    # Render 4 figures
    x1 = sorted({r["arrival_rate_rps"] for r in r1})
    s1 = {m: [next(r["rate_pct"] for r in r1 if r["arrival_rate_rps"] == x and r["mode"] == m) for x in x1] for m in STRATEGIES}
    svg1 = svg_line_chart(
        "请求到达率对四种路由策略按时完成率的影响",
        "20 个异构节点、400 个请求（seed=42），按比例缩放到达时刻并保持每任务允许时长不变",
        "请求到达率（请求 / 秒）", "按时完成率（%）", x1, s1, [40, 50, 60, 70, 80, 90, 100, 106],
        lambda v: f"{v:.1f}%"
    )
    save_svg_and_png(svg1, "fig1_arrival_rate_vs_completion", 960, 510)

    svg2 = svg_dual_exp2(r2)
    save_svg_and_png(svg2, "fig2_node_count_vs_latency", 1040, 480)

    x3 = sorted({r["fault_ratio_pct"] for r in r3})
    s3 = {m: [next(r["rate_pct"] for r in r3 if r["fault_ratio_pct"] == x and r["mode"] == m) for x in x3] for m in STRATEGIES}
    svg3 = svg_line_chart(
        "故障节点比例对四种路由策略任务完成率的影响",
        "20 个异构节点、固定 300 个高峰突发请求（6.0 req/s，seed=42），故障节点持续离线 35 秒后恢复",
        "故障节点比例（%）", "任务完成率（%）", x3, s3, [40, 50, 60, 70, 80, 90, 100, 106],
        lambda v: f"{v:.1f}%"
    )
    save_svg_and_png(svg3, "fig3_fault_ratio_vs_completion", 960, 510)

    svg4 = svg_bar_exp4(r4)
    save_svg_and_png(svg4, "fig4_strategy_vs_unit_cost", 960, 500)

    print("\n=== KEY RESULTS SUMMARY ===")
    print("Exp4 (H8 seed=42 size=600):")
    for r in r4:
        print(f"  {r['mode']:12s}: rate={r['rate_pct']:6.2f}%  cost={r['cost']:.2f} (no_fault={r['cost_no_fault']:.2f}, +{r['retry_overhead_per_success']:.2f})  J={r['fairness']:.3f}  P={r['P']:.4f}")
    print("Counterexample (Exp5):")
    for m, d in ce.items():
        print(f"  {m:12s}: rate={d['rate_pct']:6.2f}%  lat={d['latency_norm']:.4f}  cost={d['cost']}  P={d['P']:.4f}")
    print("All experiments & 4 charts generated successfully!")


if __name__ == "__main__":
    main()
