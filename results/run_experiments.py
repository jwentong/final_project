#!/usr/bin/env python3
"""Reproducible AgentSwitch experiments.

Run from the project root:
    python results/run_experiments.py

Outputs:
    results/data/*.csv          raw per-run rows and summaries
    results/parameters.json     fixed parameters, seeds and formulas
    results/fig1_...png         arrival rate vs on-time completion rate
    results/fig2_...png         node count vs mean service delay + success rate
    results/fig3_...png         offline node ratio vs completion rate
    results/fig4_...png         strategy vs unit success cost
    results/fig5_...png         P score across the eight scenario families
"""
import csv
import json
import math
import os
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

RESULTS = Path(__file__).resolve().parent
DATA = RESULTS / "data"
DATA.mkdir(parents=True, exist_ok=True)

MODES = ["random", "round_robin", "least_load", "custom"]
SEEDS = [42, 43, 44, 45, 46]
COLORS = {"random": "#f59e0b", "round_robin": "#a78bfa", "least_load": "#38bdf8", "custom": "#34d399"}
MARKERS = {"random": "o", "round_robin": "s", "least_load": "^", "custom": "D"}
LABELS = {"random": "random", "round_robin": "round_robin", "least_load": "least_load", "custom": "custom（本文）"}


class RecordingSwitch:
    """Calls the real student.Switch and records per-task finish times."""

    def __init__(self):
        self.switch = None
        self.arrivals = {}
        self.deadlines = {}
        self.finishes = []

    def __call__(self, event):
        kind = event["type"]
        if kind == "reset":
            self.switch = Switch()
            return []
        if kind == "snapshot":
            return self.switch.snapshot()
        if kind == "request":
            info = event["task"]
            self.arrivals[info["id"]] = event["time"]
            self.deadlines[info["id"]] = info["deadline"]
        actions = self.switch.step(event)
        for action in actions:
            if action[0] == "result":
                task_id = action[1]
                self.finishes.append((task_id, self.arrivals.get(task_id), event["time"]))
        return actions


def p_score(metrics):
    rate, latency, cost, fairness = metrics["rate"], metrics["latency"], metrics["cost"], metrics["fairness"]
    if not rate or cost is None:
        return 0.0
    return 0.40 * rate + 0.25 * (1.0 - latency) + rate * (0.20 * min(1.0, 4.0 / cost) + 0.15 * fairness)


def run_events(events, mode):
    recorder = RecordingSwitch()
    metrics = simulate(recorder, events, mode)
    delays = [finish - arrival for _, arrival, finish in recorder.finishes if arrival is not None]
    result = dict(metrics)
    result["P"] = p_score(metrics)
    result["success"] = len(recorder.finishes)
    result["total"] = len(recorder.arrivals)
    result["mean_service_delay"] = (sum(delays) / len(delays)) if delays else None
    return result


# --------------------------------------------------------------- generators
def agent(name, skills, capacity, delay, cost):
    return {"id": name, "skills": skills, "capacity": capacity, "delay": delay, "cost": cost}


def task(name, skill, deadline, deps=None, target=None):
    return {"id": name, "skill": skill, "deadline": deadline, "deps": deps or [], "target": target}


def register(a, time=0):
    return {"type": "register", "time": time, "agent": a}


def request(t, time):
    return {"type": "request", "time": time, "task": t}


def build_exp1(seed, target_rate, total=300):
    """Fixed business input; arrival times are scaled and deadlines shift with them."""
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2", "s3"]
    nodes = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
             for i in range(8)]
    base_time = 0.0
    requests = []
    for i in range(total):
        base_time += rng.expovariate(1.0)          # base rate = 1 req/s
        allowed = rng.randint(12, 45)
        requests.append((f"T{i}", rng.choice(skills), base_time / target_rate, allowed))
    events = [register(a, 0) for a in nodes]
    for tid, skill, arrival, allowed in requests:
        arrival = round(arrival, 3)
        events.append(request(task(tid, skill, round(arrival + allowed, 3)), arrival))
    return events


def build_exp2(seed, node_count, total=300, arrival_rate=2.5):
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2", "s3"]
    pool = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
            for i in range(32)]
    now = 0.0
    requests = []
    for i in range(total):
        now += rng.expovariate(arrival_rate)
        requests.append((f"T{i}", rng.choice(skills), round(now, 3), rng.randint(12, 60)))
    events = [register(a, 0) for a in pool[:node_count]]
    for tid, skill, arrival, allowed in requests:
        events.append(request(task(tid, skill, round(arrival + allowed, 3)), arrival))
    return events


def build_exp3(seed, offline_nodes, total=360, arrival_rate=6.0):
    """Fixed business input; k shuffled nodes fail permanently at 30% of the horizon."""
    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(6)]
    nodes = [agent(f"A{i}", [skills[i % 6]], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
             for i in range(24)]
    now = 0.0
    requests = []
    for i in range(total):
        now += rng.expovariate(arrival_rate)
        requests.append((f"T{i}", rng.choice(skills), round(now, 3), rng.randint(12, 45)))
    horizon = now
    fail_time = round(horizon * 0.30, 3)
    order = list(range(len(nodes)))
    rng.shuffle(order)
    events = [register(a, 0) for a in nodes]
    for tid, skill, arrival, allowed in requests:
        events.append(request(task(tid, skill, round(arrival + allowed, 3)), arrival))
    for index in order[:offline_nodes]:
        events.append({"type": "offline", "time": fail_time, "id": nodes[index]["id"]})
    return events, fail_time


# ------------------------------------------------------------------- workers
def job_exp1(args):
    rate, mode, seed = args
    events = build_exp1(seed, rate)
    metrics = run_events(events, mode)
    times = [e["time"] for e in events if e["type"] == "request"]
    actual_rate = (len(times) - 1) / (max(times) - min(times)) if len(times) > 1 else rate
    return {"seed": seed, "rate_target": rate, "rate_actual": round(actual_rate, 4), "mode": mode, **metrics}


def job_exp2(args):
    node_count, mode, seed = args
    events = build_exp2(seed, node_count)
    metrics = run_events(events, mode)
    return {"seed": seed, "nodes": node_count, "mode": mode, **metrics}


def job_exp3(args):
    offline_nodes, mode, seed = args
    events, fail_time = build_exp3(seed, offline_nodes)
    metrics = run_events(events, mode)
    return {"seed": seed, "offline_nodes": offline_nodes, "offline_ratio": round(offline_nodes / 24 * 100, 2),
            "fail_time": fail_time, "mode": mode, **metrics}


def job_exp4(args):
    group, mode, seed, size = args
    events = scenario(group, seed, size)
    metrics = run_events(events, mode)
    return {"group": group, "seed": seed, "mode": mode, **metrics}


def write_csv(path, rows, fields):
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def mean_std(values):
    vals = [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        return None, None
    return statistics.mean(vals), statistics.pstdev(vals) if len(vals) > 1 else 0.0


def group_rows(rows, key_fields, value_fields):
    grouped = {}
    for row in rows:
        key = tuple(row[k] for k in key_fields)
        grouped.setdefault(key, []).append(row)
    out = []
    for key, items in sorted(grouped.items(), key=lambda kv: kv[0]):
        entry = dict(zip(key_fields, key))
        for field in value_fields:
            mean, std = mean_std([item.get(field) for item in items])
            entry[field] = mean
            entry[field + "_std"] = std
        entry["n"] = len(items)
        out.append(entry)
    return out


# --------------------------------------------------------------- experiments
def experiment1(pool):
    rates = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0]
    jobs = [(rate, mode, seed) for rate in rates for mode in MODES for seed in SEEDS]
    rows = list(pool.map(job_exp1, jobs))
    fields = ["seed", "rate_target", "rate_actual", "mode", "rate", "latency", "cost", "fairness",
              "blocked", "throughput", "utilization", "P", "success", "total", "mean_service_delay"]
    write_csv(DATA / "exp1_arrival_rate.csv", rows, fields)
    summary = group_rows(rows, ["rate_target", "mode"], ["rate_actual", "rate", "latency", "cost", "fairness", "P"])
    write_csv(DATA / "exp1_summary.csv", summary,
              ["rate_target", "mode", "rate_actual", "rate_actual_std", "rate", "rate_std",
               "latency", "latency_std", "cost", "cost_std", "fairness", "fairness_std", "P", "P_std", "n"])
    return summary


def experiment2(pool):
    counts = [4, 6, 8, 12, 16, 24, 32]
    jobs = [(count, mode, seed) for count in counts for mode in MODES for seed in SEEDS]
    rows = list(pool.map(job_exp2, jobs))
    fields = ["seed", "nodes", "mode", "rate", "latency", "cost", "fairness", "blocked", "throughput",
              "utilization", "P", "success", "total", "mean_service_delay"]
    write_csv(DATA / "exp2_node_count.csv", rows, fields)
    summary = group_rows(rows, ["nodes", "mode"], ["mean_service_delay", "rate", "latency", "cost", "fairness", "P"])
    write_csv(DATA / "exp2_summary.csv", summary,
              ["nodes", "mode", "mean_service_delay", "mean_service_delay_std", "rate", "rate_std",
               "latency", "latency_std", "cost", "cost_std", "fairness", "fairness_std", "P", "P_std", "n"])
    return summary


def experiment3(pool):
    counts = [0, 2, 4, 6, 8, 10, 12]
    jobs = [(count, mode, seed) for count in counts for mode in MODES for seed in SEEDS]
    rows = list(pool.map(job_exp3, jobs))
    fields = ["seed", "offline_nodes", "offline_ratio", "fail_time", "mode", "rate", "latency",
              "cost", "fairness", "blocked", "throughput", "utilization", "P", "success", "total", "mean_service_delay"]
    write_csv(DATA / "exp3_offline_ratio.csv", rows, fields)
    summary = group_rows(rows, ["offline_nodes", "offline_ratio", "mode"], ["rate", "latency", "cost", "fairness", "P"])
    write_csv(DATA / "exp3_summary.csv", summary,
              ["offline_nodes", "offline_ratio", "mode", "rate", "rate_std", "latency", "latency_std",
               "cost", "cost_std", "fairness", "fairness_std", "P", "P_std", "n"])
    return summary


def experiment4(pool):
    jobs = [(group, mode, seed, None) for group in range(1, 9) for mode in MODES for seed in SEEDS]
    jobs += [(8, mode, 42, 600) for mode in MODES]
    rows = list(pool.map(job_exp4, jobs))
    # job_exp4 does not carry the size hint; attach it by order.
    for row, job in zip(rows, jobs):
        row["size"] = job[3] if job[3] is not None else "default"
    fields = ["group", "seed", "size", "mode", "rate", "latency", "cost", "fairness", "blocked",
              "throughput", "utilization", "P", "success", "total", "mean_service_delay"]
    write_csv(DATA / "exp4_strategy_cost.csv", rows, fields)
    h8 = [row for row in rows if row["group"] == 8 and row["seed"] == 42 and row["size"] == 600]
    default_rows = [row for row in rows if row["size"] == "default"]
    summary = group_rows(default_rows, ["group", "mode"], ["rate", "latency", "cost", "fairness", "P"])
    write_csv(DATA / "exp4_summary.csv", summary,
              ["group", "mode", "rate", "rate_std", "latency", "latency_std", "cost", "cost_std",
               "fairness", "fairness_std", "P", "P_std", "n"])
    return rows, h8, summary


# -------------------------------------------------------------------- charts
def setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 140
    plt.rcParams["savefig.dpi"] = 220
    plt.rcParams["axes.grid"] = True
    plt.rcParams["grid.alpha"] = 0.28
    plt.rcParams["axes.spines.top"] = False
    plt.rcParams["axes.spines.right"] = False
    return plt


def series(summary, x_key, mode, y_key):
    xs, ys, errs = [], [], []
    for row in summary:
        if row["mode"] == mode:
            xs.append(row[x_key])
            ys.append(row[y_key] if row[y_key] is not None else float("nan"))
            errs.append(row.get(y_key + "_std") or 0.0)
    return xs, ys, errs


def chart1(plt, summary):
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    for mode in MODES:
        xs, ys, errs = series(summary, "rate_target", mode, "rate")
        ax.errorbar(xs, [y * 100 for y in ys], yerr=[e * 100 for e in errs], label=LABELS[mode],
                    color=COLORS[mode], marker=MARKERS[mode], markersize=6, linewidth=2.1, capsize=3)
    ax.set_xlabel("到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("图1  到达率与按时完成率（8 节点、4 类能力、300 请求；5 个种子均值 ± 标准差）")
    ax.set_ylim(55, 102)
    ax.legend(loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(RESULTS / "fig1_completion_vs_arrival.png")
    plt.close(fig)


def chart2(plt, summary):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.6, 6.6), sharex=True)
    for mode in MODES:
        xs, ys, errs = series(summary, "nodes", mode, "mean_service_delay")
        ax1.errorbar(xs, ys, yerr=errs, label=LABELS[mode], color=COLORS[mode], marker=MARKERS[mode],
                     markersize=6, linewidth=2.1, capsize=3)
        xs2, ys2, errs2 = series(summary, "nodes", mode, "rate")
        ax2.errorbar(xs2, [y * 100 for y in ys2], yerr=[e * 100 for e in errs2], label=LABELS[mode],
                     color=COLORS[mode], marker=MARKERS[mode], markersize=6, linewidth=2.1, capsize=3)
    ax1.set_ylabel("平均服务时延（秒）")
    ax1.set_title("图2  节点数量对成功任务平均服务时延与按时完成率的影响（300 请求，到达率 2.5 请求/秒）")
    ax1.legend(loc="upper right", frameon=False, ncol=2)
    ax2.set_xlabel("节点数（个）")
    ax2.set_ylabel("按时完成率（%）")
    ax2.set_ylim(0, 105)
    ax2.set_xticks([4, 6, 8, 12, 16, 24, 32])
    fig.tight_layout()
    fig.savefig(RESULTS / "fig2_delay_vs_nodes.png")
    plt.close(fig)


def chart3(plt, summary):
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    for mode in MODES:
        xs, ys, errs = series(summary, "offline_ratio", mode, "rate")
        ax.errorbar(xs, [y * 100 for y in ys], yerr=[e * 100 for e in errs], label=LABELS[mode],
                    color=COLORS[mode], marker=MARKERS[mode], markersize=6, linewidth=2.1, capsize=3)
    ax.set_xlabel("故障节点比例（%）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("图3  故障节点比例与完成率（24 节点、360 请求；故障时刻为业务时长的 30%，故障后不再恢复）")
    ax.set_ylim(60, 102)
    ax.legend(loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(RESULTS / "fig3_completion_vs_offline.png")
    plt.close(fig)


def chart4(plt, h8_rows, summary):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.4))
    labels = [LABELS[m] for m in MODES]
    colors = [COLORS[m] for m in MODES]

    values = []
    for mode in MODES:
        row = next(r for r in h8_rows if r["mode"] == mode)
        values.append(row["cost"])
    heights = [v if v is not None else 0 for v in values]
    bars = ax1.bar(labels, heights, color=colors, width=0.62)
    for bar, value in zip(bars, values):
        if value is None:
            ax1.text(bar.get_x() + bar.get_width() / 2, 0.15, "无可用数据", ha="center", va="bottom", fontsize=9, color="#b91c1c")
        else:
            ax1.text(bar.get_x() + bar.get_width() / 2, value + 0.08, f"{value:.2f}", ha="center", va="bottom", fontsize=10)
    ax1.set_ylabel("单位成功任务成本（仿真单位）")
    ax1.set_title("H8 混合业务（40 节点、600 请求、seed=42）")
    ax1.set_ylim(0, max(heights + [1]) * 1.22)

    means, stds = [], []
    for mode in MODES:
        costs = [r["cost"] for r in summary if r["mode"] == mode and r["cost"] is not None]
        means.append(statistics.mean(costs) if costs else 0)
        stds.append(statistics.pstdev(costs) if len(costs) > 1 else 0)
    bars = ax2.bar(labels, means, yerr=stds, capsize=4, color=colors, width=0.62)
    for bar, value, err in zip(bars, means, stds):
        ax2.text(bar.get_x() + bar.get_width() / 2, value + err + 0.12, f"{value:.2f}", ha="center", va="bottom", fontsize=10)
    ax2.set_ylabel("单位成功任务成本（仿真单位）")
    ax2.set_title("H1–H8 八类场景平均（每类 5 个种子）")
    ax2.set_ylim(0, max(means + stds + [1]) * 1.22)

    fig.suptitle("图4  四种策略的单位成功任务成本（总派发费用 ÷ 按时成功数；无成功任务标为无可用数据）", y=1.02)
    fig.tight_layout()
    fig.savefig(RESULTS / "fig4_unit_cost_by_strategy.png", bbox_inches="tight")
    plt.close(fig)


def chart5(plt, summary):
    fig, ax = plt.subplots(figsize=(9.4, 4.6))
    groups = list(range(1, 9))
    width = 0.19
    for index, mode in enumerate(MODES):
        values = []
        for group in groups:
            row = next((r for r in summary if r["group"] == group and r["mode"] == mode), None)
            values.append(row["P"] if row else 0)
        xs = [g + (index - 1.5) * width for g in groups]
        ax.bar(xs, values, width=width, label=LABELS[mode], color=COLORS[mode])
    ax.set_xticks(groups)
    ax.set_xticklabels([f"H{g}" for g in groups])
    ax.set_xlabel("场景类别（H1 常规 … H8 混合）")
    ax.set_ylabel("综合得分 P")
    ax.set_title("图5  八类场景下四种策略的综合得分 P（每类 5 个种子均值）")
    ax.set_ylim(0, 1.0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), frameon=False, ncol=4)
    fig.tight_layout()
    fig.savefig(RESULTS / "fig5_P_by_scenario.png", bbox_inches="tight")
    plt.close(fig)


def main():
    workers = min(16, os.cpu_count() or 4)
    print(f"using {workers} worker processes")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        s1 = experiment1(pool)
        print("experiment 1 done")
        s2 = experiment2(pool)
        print("experiment 2 done")
        s3 = experiment3(pool)
        print("experiment 3 done")
        exp4_rows, h8_rows, s4 = experiment4(pool)
        print("experiment 4 done")

    plt = setup_matplotlib()
    chart1(plt, s1)
    chart2(plt, s2)
    chart3(plt, s3)
    chart4(plt, h8_rows, s4)
    chart5(plt, s4)

    parameters = {
        "strategies": MODES,
        "seeds": SEEDS,
        "score_formula": "P = 0.40 R + 0.25 (1 - L) + R * [0.20 min(1, 4/C) + 0.15 J]",
        "exp1": {"description": "arrival rate scaled from fixed base arrivals; allowed duration preserved",
                 "rates_req_per_s": [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0],
                 "nodes": 8, "skills": 4, "requests": 300, "allowed_seconds": [12, 45],
                 "base_interarrival": "Expovariate(1.0)"},
        "exp2": {"description": "fixed requests and fixed 32-node pool; first K nodes are used",
                 "node_counts": [4, 6, 8, 12, 16, 24, 32], "requests": 300,
                 "arrival_rate_req_per_s": 2.5, "skills": 4},
        "exp3": {"description": "fixed requests; first k shuffled nodes fail permanently at 30% of the horizon",
                 "offline_nodes": [0, 2, 4, 6, 8, 10, 12], "total_nodes": 24, "requests": 360,
                 "arrival_rate_req_per_s": 6.0, "skills": 6, "allowed_seconds": [12, 45],
                 "fail_time_ratio": 0.30},
        "exp4": {"description": "simulator.scenario groups H1-H8 with default sizes plus H8 seed 42 size 600",
                 "groups": list(range(1, 9))},
    }
    (RESULTS / "parameters.json").write_text(json.dumps(parameters, ensure_ascii=False, indent=2), encoding="utf-8")

    # key numbers for the README / report
    print("\n--- key numbers ---")
    for mode in MODES:
        row = next(r for r in h8_rows if r["mode"] == mode)
        print(f"H8 seed42 {mode:11s} rate={row['rate']:.4f} cost={row['cost']} P={row['P']:.4f}")
    for group in range(1, 9):
        vals = {mode: next(r for r in s4 if r["group"] == group and r["mode"] == mode)["P"] for mode in MODES}
        print(f"H{group} P: " + " ".join(f"{mode}={vals[mode]:.3f}" for mode in MODES))


if __name__ == "__main__":
    main()
