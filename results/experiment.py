# -*- coding: utf-8 -*-
"""AgentSwitch 对照实验脚本：生成原始数据与四张图。

运行（在项目根目录）:
    python results/experiment.py
输出:
    results/data/*.csv
    results/figures/*.png
    results/data/params.json
"""

import csv
import json
import os
import random
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from student import Switch  # noqa: E402
from simulator import simulate, scenario  # noqa: E402
from public_cases import agent, register, request, task  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

DATA = os.path.join(ROOT, "results", "data")
FIGS = os.path.join(ROOT, "results", "figures")
os.makedirs(DATA, exist_ok=True)
os.makedirs(FIGS, exist_ok=True)

STRATEGIES = ("random", "round_robin", "least_load", "custom")
COLORS = {"random": "#1f77b4", "round_robin": "#ff7f0e",
          "least_load": "#2ca02c", "custom": "#d62728"}
MARKERS = {"random": "o", "round_robin": "s", "least_load": "^", "custom": "D"}


class Recorder:
    """调用同一个 Switch，同时记录任务到达与成功交付的时刻。"""

    def __init__(self):
        self.sw = Switch()
        self.arrivals = {}
        self.deliveries = {}

    def __call__(self, ev):
        if ev["type"] == "reset":
            self.sw = Switch()
            self.arrivals = {}
            self.deliveries = {}
            return []
        if ev["type"] == "request":
            t = ev["task"]
            if t["id"] not in self.arrivals:
                self.arrivals[t["id"]] = ev["time"]
        actions = self.sw.step(ev)
        for a in actions:
            if a and a[0] == "result":
                self.deliveries[a[1]] = ev["time"]
        return actions


def score(m):
    R, L, C, J = m["rate"], m["latency"], m["cost"], m["fairness"]
    if C is None:
        return 0.0
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)


def run_one(events, mode):
    rec = Recorder()
    m = simulate(rec, events, mode)
    delays = [rec.deliveries[t] - rec.arrivals[t] for t in rec.deliveries]
    avg_delay = sum(delays) / len(delays) if delays else None
    m["avg_delay"] = avg_delay
    m["delivered"] = len(delays)
    m["P"] = score(m)
    return m


def write_csv(name, rows):
    path = os.path.join(DATA, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return path


def make_nodes(rng, count, skills_n):
    return [agent("A%d" % i, ["s%d" % (i % skills_n)], rng.randint(1, 4),
                  rng.randint(1, 12), rng.randint(1, 10)) for i in range(count)]


def make_tasks(rng, total, skills_n, arrival_rate, skill_weights=None):
    """泊松到达，返回 (arrival, skill, window) 列表。"""
    t = 0.0
    items = []
    skills = ["s%d" % i for i in range(skills_n)]
    for i in range(total):
        t += rng.expovariate(arrival_rate)
        if skill_weights:
            skill = rng.choices(skills, weights=skill_weights)[0]
        else:
            skill = rng.choice(skills)
        items.append((round(t, 3), skill, rng.randint(12, 60)))
    return items


# ---------------------------------------------------------------------------
# 实验 1：到达率 vs 按时完成率（缩放到达时间，截止时间同步平移）
# ---------------------------------------------------------------------------
def exp1():
    total = 300
    seeds = (42, 1)
    rates = [1, 2, 4, 8, 15, 25, 40, 60, 90]
    rng0 = random.Random(2024)
    nodes = make_nodes(rng0, 20, 5)
    base = make_tasks(rng0, total, 5, 1.0)  # 基准到达率 1 请求/秒
    rows = []
    for rate in rates:
        scale = 1.0 / rate
        events = [register(a) for a in nodes]
        for i, (t, skill, window) in enumerate(base):
            a = round(t * scale, 3)
            events.append(request(task("T%d" % i, skill, round(a + window, 3)), a))
        events.sort(key=lambda e: (e["time"], 0 if e["type"] == "register" else 1))
        for idx, seed in enumerate(seeds):
            evs = [dict(e) for e in events]
            # 节点参数对每个种子保持一致，只重新打乱请求顺序不影响实验点
            for mode in STRATEGIES:
                m = run_one(evs, mode)
                rows.append({"arrival_rate": rate, "strategy": mode, "seed": seed,
                             "on_time_rate": round(m["rate"] * 100, 2),
                             "avg_delay": round(m["avg_delay"], 3) if m["avg_delay"] is not None else "",
                             "cost_per_success": round(m["cost"], 3) if m["cost"] is not None else "",
                             "P": round(m["P"], 4)})
    write_csv("exp1_arrival_rate.csv", rows)

    fig, ax = plt.subplots(figsize=(8, 5))
    for mode in STRATEGIES:
        xs = rates
        ys = []
        for rate in rates:
            vals = [r["on_time_rate"] for r in rows if r["arrival_rate"] == rate and r["strategy"] == mode]
            ys.append(sum(vals) / len(vals))
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode], label=mode)
    ax.set_xlabel("到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("不同到达率下的按时完成率（20 节点、300 请求、2 个种子平均）")
    ax.set_ylim(0, 105)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "exp1_arrival_rate.png"), dpi=160)
    plt.close(fig)
    return rows


# ---------------------------------------------------------------------------
# 实验 2：节点数 vs 平均服务时延（同时报告成功率）
# ---------------------------------------------------------------------------
def exp2():
    total = 300
    seeds = (42, 1)
    counts = [10, 20, 30, 40, 60]
    rng0 = random.Random(7)
    all_nodes = make_nodes(rng0, max(counts), 5)
    base = make_tasks(rng0, total, 5, 2.0)
    events_base = []
    for i, (t, skill, window) in enumerate(base):
        events_base.append(request(task("T%d" % i, skill, round(t + window, 3)), t))
    rows = []
    for count in counts:
        nodes = all_nodes[:count]
        events = [register(a) for a in nodes] + events_base
        for seed in seeds:
            for mode in STRATEGIES:
                m = run_one(events, mode)
                rows.append({"nodes": count, "strategy": mode, "seed": seed,
                             "success_rate": round(m["rate"] * 100, 2),
                             "avg_service_delay": round(m["avg_delay"], 3) if m["avg_delay"] is not None else "",
                             "P": round(m["P"], 4)})
    write_csv("exp2_node_count.csv", rows)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for mode in STRATEGIES:
        xs = counts
        ys_delay = []
        ys_rate = []
        for c in counts:
            vals = [r["avg_service_delay"] for r in rows if r["nodes"] == c and r["strategy"] == mode
                    and r["avg_service_delay"] != ""]
            ys_delay.append(sum(vals) / len(vals) if vals else 0)
            rates_ = [r["success_rate"] for r in rows if r["nodes"] == c and r["strategy"] == mode]
            ys_rate.append(sum(rates_) / len(rates_))
        axes[0].plot(xs, ys_delay, marker=MARKERS[mode], color=COLORS[mode], label=mode)
        axes[1].plot(xs, ys_rate, marker=MARKERS[mode], color=COLORS[mode], label=mode)
    axes[0].set_xlabel("节点数（个）")
    axes[0].set_ylabel("成功任务平均服务时延（秒）")
    axes[0].set_title("节点数对平均服务时延的影响")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    axes[1].set_xlabel("节点数（个）")
    axes[1].set_ylabel("按时完成率（%）")
    axes[1].set_title("节点数对按时完成率的影响")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "exp2_node_count.png"), dpi=160)
    plt.close(fig)
    return rows


# ---------------------------------------------------------------------------
# 实验 3：故障节点比例 vs 完成率（固定业务请求，记录故障时刻）
# ---------------------------------------------------------------------------
def exp3():
    total = 300
    seeds = (42, 1)
    fractions = [0, 0.2, 0.4, 0.6, 0.8]
    rng0 = random.Random(99)
    nodes = make_nodes(rng0, 20, 5)
    base = make_tasks(rng0, total, 5, 4.0)
    fail_time = 10.0
    rows = []
    off_info = {}
    for frac in fractions:
        k = int(round(frac * len(nodes)))
        chosen = [a["id"] for a in nodes[:k]]
        off_info[str(frac)] = {"fail_time": fail_time, "offline_nodes": chosen}
        events = [register(a) for a in nodes]
        for i, (t, skill, window) in enumerate(base):
            events.append(request(task("T%d" % i, skill, round(t + window, 3)), t))
        for nid in chosen:
            events.append({"type": "offline", "time": fail_time, "id": nid})
        events.sort(key=lambda e: (e["time"], {"register": 0, "offline": 1, "request": 2}.get(e["type"], 3)))
        for seed in seeds:
            for mode in STRATEGIES:
                m = run_one(events, mode)
                rows.append({"failure_fraction": frac, "strategy": mode, "seed": seed,
                             "offline_count": k, "offline_time": fail_time,
                             "completion_rate": round(m["rate"] * 100, 2),
                             "P": round(m["P"], 4)})
    write_csv("exp3_failures.csv", rows)
    with open(os.path.join(DATA, "exp3_offline_nodes.json"), "w", encoding="utf-8") as f:
        json.dump(off_info, f, ensure_ascii=False, indent=2)

    fig, ax = plt.subplots(figsize=(8, 5))
    for mode in STRATEGIES:
        xs = [f * 100 for f in fractions]
        ys = []
        for frac in fractions:
            vals = [r["completion_rate"] for r in rows if r["failure_fraction"] == frac and r["strategy"] == mode]
            ys.append(sum(vals) / len(vals))
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode], label=mode)
    ax.set_xlabel("故障节点比例（%）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("故障节点比例对按时完成率的影响（20 节点、300 请求、到达率 4、故障时刻 10 秒）")
    ax.set_ylim(0, 105)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "exp3_failures.png"), dpi=160)
    plt.close(fig)
    return rows


# ---------------------------------------------------------------------------
# 实验 4：四种策略的单位成功任务成本（固定同一业务输入）
# ---------------------------------------------------------------------------
def exp4():
    events = scenario(8, 42)
    rows = []
    for mode in STRATEGIES:
        m = run_one(events, mode)
        rows.append({"strategy": mode, "seed": 42, "group": 8,
                     "requests": 600, "nodes": 40,
                     "on_time_rate": round(m["rate"] * 100, 2),
                     "total_cost": round(m["cost"] * m["rate"] * 600, 3) if m["cost"] is not None else "",
                     "cost_per_success": round(m["cost"], 3) if m["cost"] is not None else "",
                     "P": round(m["P"], 4)})
    write_csv("exp4_cost.csv", rows)

    fig, ax = plt.subplots(figsize=(7, 5))
    names = [r["strategy"] for r in rows]
    vals = [r["cost_per_success"] for r in rows]
    bars = ax.bar(names, [v if v != "" else 0 for v in vals],
                  color=[COLORS[n] for n in names])
    for bar, v in zip(bars, vals):
        label = "%.3f" % v if v != "" else "无可用数据"
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.05, label,
                ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("路由策略")
    ax.set_ylabel("单位成功任务成本（仿真单位）")
    ax.set_title("同一业务输入（H8 混合业务、40 节点、600 请求、种子 42）下的单位成功任务成本")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "exp4_cost.png"), dpi=160)
    plt.close(fig)
    return rows


def main():
    p = {"exp1": {"nodes": 20, "skills": 5, "requests": 300, "seeds": [42, 1]},
         "exp2": {"requests": 300, "seeds": [42, 1], "node_counts": [10, 20, 30, 40, 60]},
         "exp3": {"nodes": 20, "requests": 300, "seeds": [42, 1], "fail_time": 10.0,
                  "arrival_rate": 4.0, "failure_fractions": [0, 0.2, 0.4, 0.6, 0.8]},
         "exp4": {"scenario_group": 8, "seed": 42, "requests": 600, "nodes": 40}}
    with open(os.path.join(DATA, "params.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
    r1 = exp1()
    r2 = exp2()
    r3 = exp3()
    r4 = exp4()
    print("exp1 rows", len(r1), "exp2 rows", len(r2), "exp3 rows", len(r3), "exp4 rows", len(r4))
    for r in r4:
        print(r)


if __name__ == "__main__":
    main()
