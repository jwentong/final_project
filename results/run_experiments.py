"""复现 AgentSwitch 四个对照实验，生成原始数据与图表。

运行：python results/run_experiments.py   （在项目根目录）
输出：results/data/*.json 与 results/fig*.png
"""
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from simulator import simulate, scenario
from student import Switch
from public_cases import agent, task, event, register, request

MODES = ["static", "random", "round_robin", "least_load", "custom"]
COLORS = {"static": "#4c72b0", "random": "#dd8452", "round_robin": "#55a868",
          "least_load": "#c44e52", "custom": "#8172b3"}
DATA = Path(__file__).resolve().parent / "data"
DATA.mkdir(parents=True, exist_ok=True)


def run(events, mode):
    """运行一次仿真并统计成功任务的交付时刻。"""
    state = {"sw": None}
    arrivals = {}
    delivered = {}

    def send(e):
        if e["type"] == "reset":
            state["sw"] = Switch()
            return []
        acts = state["sw"].step(e)
        now = e.get("time")
        if e["type"] == "request":
            arrivals.setdefault(e["task"]["id"], now)
        for a in acts:
            if a[0] == "result":
                delivered[a[1]] = now
        return acts

    m = simulate(send, events, mode)
    service = [delivered[k] - arrivals[k] for k in delivered]
    m = dict(m)
    m["avg_service_s"] = statistics.mean(service) if service else None
    m["success"] = len(delivered)
    m["requests"] = len(arrivals)
    return m


def build_requests(rng, n, skills, arrivals, allowed=(12, 60)):
    tasks = []
    for i, t in enumerate(arrivals):
        allowed_i = rng.randint(*allowed)
        tasks.append((f"T{i}", rng.choice(skills), t, t + allowed_i))
    return tasks


def save(name, payload):
    (DATA / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------- 实验一：到达率 vs 按时完成率 ----------------
def exp1():
    rates = [0.25, 0.5, 1, 2, 4, 8]
    seeds = [1, 2, 3]
    rows = []
    for seed in seeds:
        rng = random.Random(seed)
        count = 10
        skills = [f"s{i}" for i in range(count // 5 + 3)]
        nodes = [agent(f"A{i}", [skills[i % len(skills)]], rng.randint(1, 4),
                       rng.randint(1, 12), rng.randint(1, 10)) for i in range(count)]
        # 固定业务输入：基准到达时间与允许时长
        base_times = []
        t = 0.0
        for _ in range(200):
            t += rng.expovariate(1.0)
            base_times.append(t)
        specs = build_requests(rng, 200, skills, base_times)
        for rate in rates:
            events = [register(a, 0) for a in nodes]
            for tid, skill, bt, deadline in specs:
                arrival = bt / rate
                allowed = deadline - bt
                events.append(request(task(tid, skill, arrival + allowed), arrival))
            for mode in MODES:
                m = run(events, mode)
                rows.append({"arrival_rate": rate, "seed": seed, "mode": mode, **m})
    save("exp1_arrival_rate.json", {"params": {"rates": rates, "seeds": seeds, "requests": 200,
                                              "nodes": 10, "allowed_s": [12, 60]}, "rows": rows})
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for mode in MODES:
        xs = [r for r in rates]
        ys = []
        for rate in xs:
            vals = [r["rate"] * 100 for r in rows if r["mode"] == mode and r["arrival_rate"] == rate]
            ys.append(statistics.mean(vals))
        ax.plot(xs, ys, marker="o", label=mode, color=COLORS[mode], linestyle="--" if mode == "custom" else "-")
    ax.set_xscale("log")
    ax.set_xticks(rates)
    ax.set_xticklabels([str(r) for r in rates])
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xlabel("Arrival rate (requests/s)")
    ax.set_ylabel("On-time completion rate (%)")
    ax.set_title("Figure 1: Arrival rate vs on-time completion rate")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(ROOT / "results" / "fig1_arrival_rate_vs_completion.png", dpi=160)
    plt.close(fig)


# ---------------- 实验二：节点数 vs 平均服务时延 ----------------
def exp2():
    node_counts = [4, 8, 16, 32]
    seeds = [1, 2, 3]
    rows = []
    for seed in seeds:
        rng = random.Random(seed)
        skills = [f"s{i}" for i in range(4)]
        all_nodes = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4),
                           rng.randint(1, 12), rng.randint(1, 10)) for i in range(32)]
        requests = []
        t = 0.0
        for i in range(300):
            t += rng.expovariate(2.0)
            requests.append((f"T{i}", rng.choice(skills), t, t + rng.randint(12, 60)))
        for count in node_counts:
            nodes = all_nodes[:count]
            events = [register(a, 0) for a in nodes]
            events += [request(task(tid, skill, deadline), arrival) for tid, skill, arrival, deadline in requests]
            for mode in MODES:
                m = run(events, mode)
                rows.append({"nodes": count, "seed": seed, "mode": mode, **m})
    save("exp2_node_count.json", {"params": {"node_counts": node_counts, "seeds": seeds, "requests": 300,
                                             "arrival_rate": 2.0, "allowed_s": [12, 60]}, "rows": rows})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for mode in MODES:
        ys = [statistics.mean(r["avg_service_s"] for r in rows
                              if r["mode"] == mode and r["nodes"] == c and r["avg_service_s"] is not None)
              for c in node_counts]
        axes[0].plot(node_counts, ys, marker="o", label=mode, color=COLORS[mode],
                     linestyle="--" if mode == "custom" else "-")
        sr = [statistics.mean(r["rate"] * 100 for r in rows if r["mode"] == mode and r["nodes"] == c)
              for c in node_counts]
        axes[1].plot(node_counts, sr, marker="o", label=mode, color=COLORS[mode],
                     linestyle="--" if mode == "custom" else "-")
    axes[0].set_xlabel("Number of nodes")
    axes[0].set_ylabel("Mean service delay of successful tasks (s)")
    axes[0].set_title("(a) Service delay")
    axes[1].set_xlabel("Number of nodes")
    axes[1].set_ylabel("Success rate (%)")
    axes[1].set_title("(b) Success rate")
    for ax in axes:
        ax.grid(alpha=0.25)
    axes[0].legend(fontsize=7)
    fig.suptitle("Figure 2: Node count vs mean service delay and success rate")
    fig.tight_layout()
    fig.savefig(ROOT / "results" / "fig2_nodes_vs_latency.png", dpi=160)
    plt.close(fig)


# ---------------- 实验三：故障节点比例 vs 完成率 ----------------
def exp3():
    ratios = [0, 5, 10, 25, 50]
    seeds = [1, 2, 3]
    fault_time = 10.0
    rows = []
    for seed in seeds:
        rng = random.Random(seed)
        skills = [f"s{i}" for i in range(4)]
        nodes = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4),
                       rng.randint(1, 12), rng.randint(1, 10)) for i in range(20)]
        requests = []
        t = 0.0
        for i in range(300):
            t += rng.expovariate(2.0)
            requests.append((f"T{i}", rng.choice(skills), t, t + rng.randint(12, 60)))
        order = list(range(20))
        random.Random(seed + 100).shuffle(order)
        for ratio in ratios:
            k = round(ratio / 100 * 20)
            events = [register(a, 0) for a in nodes]
            events += [event("offline", fault_time, id=nodes[i]["id"]) for i in order[:k]]
            events += [request(task(tid, skill, deadline), arrival) for tid, skill, arrival, deadline in requests]
            for mode in MODES:
                m = run(events, mode)
                rows.append({"failure_ratio_pct": ratio, "seed": seed, "mode": mode,
                             "fault_time_s": fault_time, **m})
    save("exp3_failure_ratio.json", {"params": {"ratios_pct": ratios, "seeds": seeds, "nodes": 20,
                                                "requests": 300, "arrival_rate": 2.0,
                                                "fault_time_s": fault_time}, "rows": rows})
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for mode in MODES:
        ys = [statistics.mean(r["rate"] * 100 for r in rows
                              if r["mode"] == mode and r["failure_ratio_pct"] == ratio) for ratio in ratios]
        ax.plot(ratios, ys, marker="o", label=mode, color=COLORS[mode],
                linestyle="--" if mode == "custom" else "-")
    ax.set_xlabel("Failed node ratio (%)")
    ax.set_ylabel("On-time completion rate (%)")
    ax.set_title("Figure 3: Failed node ratio vs completion rate (fault at 10 s)")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(ROOT / "results" / "fig3_failure_ratio_vs_completion.png", dpi=160)
    plt.close(fig)


# ---------------- 实验四：策略 vs 单位成功成本 ----------------
def exp4():
    seeds = [1, 2, 3]
    rows = []
    for g in range(1, 9):
        for seed in seeds:
            events = scenario(g, seed)
            for mode in MODES:
                m = run(events, mode)
                rows.append({"group": g, "seed": seed, "mode": mode, **m})
    save("exp4_strategy_cost.json", {"params": {"groups": list(range(1, 9)), "seeds": seeds}, "rows": rows})
    fig, ax = plt.subplots(figsize=(9, 4.8))
    means = []
    for mode in MODES:
        vals = [r["cost"] for r in rows if r["mode"] == mode and r["cost"] is not None]
        means.append(statistics.mean(vals) if vals else None)
    xs = range(len(MODES))
    bars = [m if m is not None else 0 for m in means]
    ax.bar(xs, bars, color=[COLORS[m] for m in MODES])
    for i, m in enumerate(means):
        ax.text(i, (m or 0) + 0.05, "N/A" if m is None else f"{m:.2f}", ha="center", fontsize=9)
    ax.set_xticks(list(xs))
    ax.set_xticklabels(MODES)
    ax.set_ylabel("Cost per on-time success")
    ax.set_title("Figure 4: Unit success cost by strategy (mean over 8 groups x 3 seeds)")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(ROOT / "results" / "fig4_strategy_cost.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    exp1()
    exp2()
    exp3()
    exp4()
    print("done")
