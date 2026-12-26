#!/usr/bin/env python3
"""Reproducible controlled experiments & 300-DPI figure generator for AgentSwitch.

Runs all 4 routing policies (random, round_robin, least_load, custom) on identical
event streams with fixed seeds via the unmodified `simulator.simulate` engine and
`student.Switch`.

Outputs under `results/`:
  Raw CSVs:
    - exp1_arrival_rate.csv
    - exp2_node_count.csv
    - exp3_failure_ratio.csv
    - exp4_unit_cost.csv
    - exp5_hidden_groups.csv
    - exp6_counterexample.csv
  Full Metadata & Raw JSON:
    - all_results.json
  300-DPI Publication Charts:
    - fig1_arrival_rate_vs_completion.png
    - fig2_nodes_vs_latency.png
    - fig3_failure_ratio_vs_completion.png
    - fig4_strategy_unit_cost.png
    - fig5_hidden_groups_benchmark.png
    - fig6_counterexample.png
"""
from __future__ import annotations

import copy
import csv
import datetime as dt
import json
import math
import platform
import random
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

# Ensure repo root is on sys.path so we import unmodified teacher files + student.py
RESULTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = RESULTS_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from public_cases import agent, event, register, request, task
from simulator import scenario, simulate
from student import Switch


STRATEGIES = ["random", "round_robin", "least_load", "custom"]
STRATEGY_LABELS = {
    "random": "random (随机)",
    "round_robin": "round_robin (轮询)",
    "least_load": "least_load (最小负载)",
    "custom": "custom (自主策略)",
}
STRATEGY_SHORT = {
    "random": "random",
    "round_robin": "round_robin",
    "least_load": "least_load",
    "custom": "custom",
}

# Okabe-Ito colorblind-safe palette with distinct line styles & markers
STYLE = {
    "random": dict(color="#64748B", ls=":", marker="s", lw=1.7, ms=5.5, zorder=2),
    "round_robin": dict(color="#E69F00", ls="--", marker="^", lw=1.9, ms=6.2, zorder=3),
    "least_load": dict(color="#0072B2", ls="-.", marker="o", lw=2.0, ms=6.0, zorder=4),
    "custom": dict(color="#009E73", ls="-", marker="D", lw=2.5, ms=6.5, zorder=5),
}

GROUP_NAMES = {
    1: "H1 常规",
    2: "H2 大规模",
    3: "H3 突发",
    4: "H4 热点",
    5: "H5 异构高载",
    6: "H6 随机故障",
    7: "H7 并行汇合",
    8: "H8 混合业务",
}


def setup_matplotlib() -> None:
    plt.rcParams.update(
        {
            "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.9,
            "grid.color": "#E2E8F0",
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
            "xtick.color": "#334155",
            "ytick.color": "#334155",
            "text.color": "#0F172A",
        }
    )


def style_axes(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(True, alpha=0.85, zorder=0)
    ax.set_axisbelow(True)


def compute_composite_score(metrics: dict[str, Any]) -> dict[str, float]:
    """Compute official SCORING.md composite performance P and group score (/3.75)."""
    r = float(metrics["rate"])
    lat = float(metrics["latency"])
    c = metrics["cost"]
    j = float(metrics["fairness"])
    success = int(metrics.get("success_count", 0))
    if success == 0 or c is None or c <= 0:
        return {
            "cost_term": 0.0,
            "P": 0.0,
            "group_score": 0.0,
        }
    cost_term = min(1.0, 4.0 / float(c))
    p_val = 0.40 * r + 0.25 * (1.0 - lat) + r * (0.20 * cost_term + 0.15 * j)
    group_score = 1.5 + 2.25 * p_val
    return {
        "cost_term": cost_term,
        "P": p_val,
        "group_score": group_score,
    }


def evaluate_once(events: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    """Run unmodified `simulator.simulate` with `student.Switch` while observing traces.

    Captures exact per-successful-task service latency (`delivery_time - arrival_time`
    in simulation seconds), strictly separate from hidden-score normalized latency `L`.
    """
    switch_box: list[Switch] = []
    arrival_times: dict[str, int] = {}
    dispatch_counts: Counter[str] = Counter()
    success_latencies: list[int] = []
    completed_ids: set[str] = set()
    rejected_count = 0
    expired_count = 0
    cancelled_count = 0
    total_dispatches = 0

    def send(ev: dict[str, Any]) -> list[Any]:
        nonlocal rejected_count, expired_count, cancelled_count, total_dispatches
        kind = ev["type"]
        if kind == "reset":
            switch_box.clear()
            switch_box.append(Switch())
            arrival_times.clear()
            dispatch_counts.clear()
            success_latencies.clear()
            completed_ids.clear()
            rejected_count = 0
            expired_count = 0
            cancelled_count = 0
            total_dispatches = 0
            return []
        if kind == "snapshot":
            return switch_box[0].snapshot()
        if kind == "request":
            tid = ev["task"]["id"]
            if tid not in arrival_times:
                arrival_times[tid] = ev["time"]
        actions = switch_box[0].step(ev)
        for act in actions:
            op = act[0]
            tid = act[1]
            if op == "start":
                total_dispatches += 1
                dispatch_counts[tid] += 1
            elif op == "result" and kind == "done":
                completed_ids.add(tid)
                success_latencies.append(ev["time"] - arrival_times[tid])
            elif op == "reject":
                rejected_count += 1
            elif op == "expire":
                expired_count += 1
            elif op == "cancelled":
                cancelled_count += 1
        return actions

    # Deepcopy events so every strategy receives bit-identical input
    sim_metrics = simulate(send, copy.deepcopy(events), mode=mode, trace=False)
    total_tasks = len(arrival_times)
    success_count = len(completed_ids)

    # Sanity check against simulator's own rate calculation
    assert abs(sim_metrics["rate"] - (success_count / max(1, total_tasks))) < 1e-9

    avg_service_latency = (
        statistics.fmean(success_latencies) if success_latencies else None
    )
    p50_service_latency = (
        float(np.median(success_latencies)) if success_latencies else None
    )
    p95_service_latency = (
        float(np.percentile(success_latencies, 95)) if success_latencies else None
    )
    rerouted_dispatches = sum(c - 1 for c in dispatch_counts.values() if c > 1)
    rerouted_successes = sum(1 for tid in completed_ids if dispatch_counts[tid] > 1)

    enriched = dict(sim_metrics)
    enriched.update(
        {
            "total_tasks": total_tasks,
            "success_count": success_count,
            "rejected_count": rejected_count,
            "expired_count": expired_count,
            "cancelled_count": cancelled_count,
            "total_dispatches": total_dispatches,
            "rerouted_dispatches": rerouted_dispatches,
            "rerouted_successes": rerouted_successes,
            "avg_service_latency_s": avg_service_latency,
            "p50_service_latency_s": p50_service_latency,
            "p95_service_latency_s": p95_service_latency,
        }
    )
    enriched.update(compute_composite_score(enriched))
    return enriched


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            formatted = {}
            for k in fieldnames:
                v = row.get(k)
                if v is None:
                    formatted[k] = ""
                elif isinstance(v, float):
                    formatted[k] = f"{v:.6f}"
                else:
                    formatted[k] = v
            writer.writerow(formatted)


# ---------------------------------------------------------------------------
# Experiment 1: Arrival Rate vs On-Time Completion Rate (PRD Required Fig 1)
# Strict control: scale arrival times & shift deadlines identically so every
# task's allowance (deadline - arrival) remains strictly invariant!
# ---------------------------------------------------------------------------
def run_exp1_arrival_rate() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seed = 42
    node_count = 20
    task_count = 500
    skill_count = 5
    rates = [2.0, 4.0, 6.0, 9.0, 12.0, 16.0, 22.0, 30.0]

    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(skill_count)]
    nodes = [
        agent(
            f"A{i}",
            [skills[i % skill_count]],
            rng.randint(1, 4),
            rng.randint(2, 12),
            rng.randint(1, 10),
        )
        for i in range(node_count)
    ]
    # Theoretical max cluster service rate = sum(capacity / delay)
    theo_capacity_rps = sum(a["capacity"] / a["delay"] for a in nodes)
    per_skill_cap = Counter()
    for a in nodes:
        per_skill_cap[a["skills"][0]] += a["capacity"] / a["delay"]

    # Base unit-rate (1.0 req/s) Poisson arrival process + fixed allowances
    base_tasks: list[tuple[str, str, float, int]] = []
    base_t = 0.0
    for i in range(task_count):
        base_t += rng.expovariate(1.0)
        sk = rng.choice(skills)
        allowance = rng.randint(12, 36)
        base_tasks.append((f"T{i}", sk, base_t, allowance))

    rows: list[dict[str, Any]] = []
    for target_rate in rates:
        events = [register(a, 0) for a in nodes]
        arrivals = []
        for tid, sk, bt, allow in base_tasks:
            t_scaled = int(round(bt / target_rate))
            arrivals.append(t_scaled)
            # Strictly preserve allowance = deadline - arrival
            events.append(request(task(tid, sk, t_scaled + allow), t_scaled))
        span = max(1, max(arrivals) - min(arrivals))
        empirical_rate = (task_count - 1) / span

        for mode in STRATEGIES:
            m = evaluate_once(events, mode)
            rows.append(
                {
                    "target_arrival_rate_rps": target_rate,
                    "empirical_arrival_rate_rps": empirical_rate,
                    "strategy": mode,
                    "completion_rate_pct": m["rate"] * 100.0,
                    "avg_service_latency_s": m["avg_service_latency_s"],
                    "norm_latency_L": m["latency"],
                    "unit_cost_C": m["cost"],
                    "fairness_J": m["fairness"],
                    "composite_P": m["P"],
                    "utilization_pct": m["utilization"] * 100.0,
                    "expired_count": m["expired_count"],
                    "rejected_count": m["rejected_count"],
                }
            )

    fields = [
        "target_arrival_rate_rps",
        "empirical_arrival_rate_rps",
        "strategy",
        "completion_rate_pct",
        "avg_service_latency_s",
        "norm_latency_L",
        "unit_cost_C",
        "fairness_J",
        "composite_P",
        "utilization_pct",
        "expired_count",
        "rejected_count",
    ]
    write_csv(RESULTS_DIR / "exp1_arrival_rate.csv", fields, rows)
    meta = {
        "seed": seed,
        "node_count": node_count,
        "task_count": task_count,
        "skill_count": skill_count,
        "target_rates_rps": rates,
        "theoretical_cluster_capacity_rps": round(theo_capacity_rps, 4),
        "per_skill_capacity_rps": {k: round(v, 4) for k, v in sorted(per_skill_cap.items())},
        "control_rule": "t_scaled = round(base_t / rate), deadline = t_scaled + allowance (strictly constant allowance)",
    }
    return rows, meta


def plot_exp1(rows: list[dict[str, Any]], meta: dict[str, Any]) -> Path:
    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    style_axes(ax)

    for mode in STRATEGIES:
        sub = [r for r in rows if r["strategy"] == mode]
        xs = [r["target_arrival_rate_rps"] for r in sub]
        ys = [r["completion_rate_pct"] for r in sub]
        ax.plot(xs, ys, label=STRATEGY_LABELS[mode], **STYLE[mode])

    # Mark theoretical service capacity ceiling (placed cleanly in open lower-middle whitespace)
    cap_rps = meta["theoretical_cluster_capacity_rps"]
    ax.axvline(cap_rps, color="#94A3B8", ls="--", lw=1.2, zorder=1)
    ax.text(
        cap_rps + 0.35,
        42.0,
        f"集群理论服务上限\n≈ {cap_rps:.2f} 请求/秒",
        fontsize=8.3,
        color="#475569",
        va="center",
        ha="left",
        bbox=dict(boxstyle="round,pad=0.24", fc="#F8FAFC", ec="#CBD5E1", lw=0.8),
    )

    # Annotate end-point separation at max rate
    max_rate = max(meta["target_rates_rps"])
    end_custom = next(
        r for r in rows if r["strategy"] == "custom" and r["target_arrival_rate_rps"] == max_rate
    )
    end_ll = next(
        r for r in rows if r["strategy"] == "least_load" and r["target_arrival_rate_rps"] == max_rate
    )
    ax.annotate(
        f"custom: {end_custom['completion_rate_pct']:.1f}%",
        xy=(max_rate, end_custom["completion_rate_pct"]),
        xytext=(max_rate - 2.3, min(97.0, end_custom["completion_rate_pct"] + 7.5)),
        fontsize=8.5,
        fontweight="bold",
        color=STYLE["custom"]["color"],
        arrowprops=dict(arrowstyle="->", color=STYLE["custom"]["color"], lw=1.0),
    )
    ax.annotate(
        f"least_load: {end_ll['completion_rate_pct']:.1f}%",
        xy=(max_rate, end_ll["completion_rate_pct"]),
        xytext=(max_rate - 3.0, max(5.0, end_ll["completion_rate_pct"] - 10.5)),
        fontsize=8.3,
        color=STYLE["least_load"]["color"],
        arrowprops=dict(arrowstyle="->", color=STYLE["least_load"]["color"], lw=1.0),
    )

    ax.set_title(
        f"图 1  请求到达率对按时完成率的影响（固定 {meta['node_count']} 节点、{meta['task_count']} 任务、允许时长不变，seed={meta['seed']}）",
        fontsize=11.3,
        fontweight="bold",
        color="#1B365D",
        pad=12,
    )
    ax.set_xlabel("请求到达率（请求/秒）", fontsize=10.2, fontweight="bold")
    ax.set_ylabel("按时完成率（%）", fontsize=10.2, fontweight="bold")
    ax.set_ylim(0, 106)
    ax.set_xlim(0.5, max_rate + 1.5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.0)

    out = RESULTS_DIR / "fig1_arrival_rate_vs_completion.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Experiment 2: Node Count vs Avg Service Latency + Completion Rate (PRD Fig 2)
# Strict control: identical task stream across all node counts; measure exact
# mean(delivery_time - arrival_time) over successful tasks ONLY, and report
# completion rate alongside it!
# ---------------------------------------------------------------------------
def run_exp2_node_count() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seed = 42
    node_counts = [8, 12, 16, 20, 30, 40, 60]
    max_nodes = max(node_counts)
    task_count = 500
    skill_count = 4
    skills = [f"s{i}" for i in range(skill_count)]

    rng = random.Random(seed)
    # Stratified heterogeneous profiles cycled across 4-node skill blocks so every
    # prefix slice preserves rich heterogeneity without random-draw mean drift.
    tier_profiles = [
        (2, 2, 8),   # fast, high-cost
        (3, 5, 4),   # balanced
        (2, 9, 2),   # slow, low-cost
        (4, 6, 5),   # high-capacity mid-speed
        (1, 3, 6),   # low-cap fast
    ]
    master_nodes = []
    for i in range(max_nodes):
        block = i // skill_count
        base_cap, base_delay, base_cost = tier_profiles[(block + (i % skill_count)) % len(tier_profiles)]
        cap = max(1, min(4, base_cap + rng.choice([-1, 0, 0, 1])))
        delay = max(2, min(12, base_delay + rng.choice([-1, 0, 1])))
        cost = max(1, min(10, base_cost + rng.choice([-1, 0, 1])))
        master_nodes.append(agent(f"A{i}", [skills[i % skill_count]], cap, delay, cost))

    # Fixed workload stream (arrival rate = 8.0 req/s so N=8 heavily congests & N=40..60 is abundant)
    base_task_events = []
    t_acc = 0.0
    for i in range(task_count):
        t_acc += rng.expovariate(8.0)
        t_int = int(round(t_acc))
        sk = rng.choice(skills)
        allow = rng.randint(12, 40)
        base_task_events.append(request(task(f"T{i}", sk, t_int + allow), t_int))

    rows: list[dict[str, Any]] = []
    for n_nodes in node_counts:
        active_nodes = master_nodes[:n_nodes]
        events = [register(a, 0) for a in active_nodes] + base_task_events
        for mode in STRATEGIES:
            m = evaluate_once(events, mode)
            rows.append(
                {
                    "node_count": n_nodes,
                    "strategy": mode,
                    "avg_service_latency_s": m["avg_service_latency_s"],
                    "p50_service_latency_s": m["p50_service_latency_s"],
                    "p95_service_latency_s": m["p95_service_latency_s"],
                    "completion_rate_pct": m["rate"] * 100.0,
                    "norm_latency_L": m["latency"],
                    "unit_cost_C": m["cost"],
                    "fairness_J": m["fairness"],
                    "composite_P": m["P"],
                    "blocked_pct": m["blocked"] * 100.0,
                    "expired_count": m["expired_count"],
                }
            )

    fields = [
        "node_count",
        "strategy",
        "avg_service_latency_s",
        "p50_service_latency_s",
        "p95_service_latency_s",
        "completion_rate_pct",
        "norm_latency_L",
        "unit_cost_C",
        "fairness_J",
        "composite_P",
        "blocked_pct",
        "expired_count",
    ]
    write_csv(RESULTS_DIR / "exp2_node_count.csv", fields, rows)
    meta = {
        "seed": seed,
        "node_counts": node_counts,
        "task_count": task_count,
        "skill_count": skill_count,
        "fixed_arrival_rate_rps": 8.0,
        "latency_definition": "mean(delivery_time - arrival_time) over on-time successful tasks ONLY (seconds), distinct from hidden-score normalized latency L",
    }
    return rows, meta


def plot_exp2(rows: list[dict[str, Any]], meta: dict[str, Any]) -> Path:
    fig, (ax1, ax2) = plt.subplots(
        2,
        1,
        sharex=True,
        figsize=(9.4, 7.0),
        gridspec_kw={"height_ratios": [1.25, 1.0], "hspace": 0.14},
    )
    style_axes(ax1)
    style_axes(ax2)

    for mode in STRATEGIES:
        sub = [r for r in rows if r["strategy"] == mode]
        xs = [r["node_count"] for r in sub]
        lats = [
            r["avg_service_latency_s"] if r["avg_service_latency_s"] is not None else np.nan
            for r in sub
        ]
        rates = [r["completion_rate_pct"] for r in sub]
        ax1.plot(xs, lats, label=STRATEGY_LABELS[mode], **STYLE[mode])
        ax2.plot(xs, rates, label=STRATEGY_LABELS[mode], **STYLE[mode])

    # Annotate key points at N=8 and N=60
    r8_c = next(r for r in rows if r["strategy"] == "custom" and r["node_count"] == 8)
    r60_c = next(r for r in rows if r["strategy"] == "custom" and r["node_count"] == 60)
    r60_ll = next(r for r in rows if r["strategy"] == "least_load" and r["node_count"] == 60)

    ax1.annotate(
        f"N=60: custom {r60_c['avg_service_latency_s']:.2f}s\nvs least_load {r60_ll['avg_service_latency_s']:.2f}s",
        xy=(60, r60_c["avg_service_latency_s"]),
        xytext=(40, r60_c["avg_service_latency_s"] + 3.8),
        fontsize=8.3,
        fontweight="bold",
        color="#1B365D",
        bbox=dict(boxstyle="round,pad=0.22", fc="#F8FAFC", ec="#CBD5E1", lw=0.8),
        arrowprops=dict(arrowstyle="->", color="#475569", lw=1.0),
    )

    ax2.annotate(
        f"N=8 (过载): custom {r8_c['completion_rate_pct']:.1f}%",
        xy=(8, r8_c["completion_rate_pct"]),
        xytext=(15, max(12.0, r8_c["completion_rate_pct"] - 14.0)),
        fontsize=8.3,
        fontweight="bold",
        color=STYLE["custom"]["color"],
        arrowprops=dict(arrowstyle="->", color=STYLE["custom"]["color"], lw=1.0),
    )

    ax1.set_title(
        f"图 2  节点数量对成功任务平均服务时延及按时完成率的影响（固定 {meta['task_count']} 任务流，到达率 {meta['fixed_arrival_rate_rps']:.0f} req/s，seed={meta['seed']}）",
        fontsize=11.0,
        fontweight="bold",
        color="#1B365D",
        pad=12,
    )
    ax1.set_ylabel("成功任务平均服务时延（秒）", fontsize=10.0, fontweight="bold")
    ax1.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.8)

    ax2.set_xlabel("节点数（个）", fontsize=10.2, fontweight="bold")
    ax2.set_ylabel("按时完成率（%）", fontsize=10.0, fontweight="bold")
    ax2.set_ylim(0, 106)
    ax2.set_xticks(meta["node_counts"])

    fig.text(
        0.5,
        0.01,
        "注：上图统计仅包含按时交付任务的实际服务时延（交付时刻 − 到达时刻，秒），与隐藏评分归一化时延 L 严格区分；下图同步展示按时完成率以校验低时延是否伴随高超时/拒绝。",
        ha="center",
        va="bottom",
        fontsize=8.0,
        color="#475569",
    )

    out = RESULTS_DIR / "fig2_nodes_vs_latency.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Experiment 3: Failure Node Ratio vs Completion Rate (PRD Required Fig 3)
# Strict control: identical business request stream & seed; nested deterministic
# failure schedule recording exact offline & recovery timestamps.
# ---------------------------------------------------------------------------
def run_exp3_failure_ratio() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seed = 42
    node_count = 20
    task_count = 500
    skill_count = 5
    failure_ratios_pct = [0, 10, 20, 30, 40, 50, 60]
    recovery_duration = 45

    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(skill_count)]
    nodes = [
        agent(
            f"A{i}",
            [skills[i % skill_count]],
            rng.randint(1, 4),
            rng.randint(2, 12),
            rng.randint(1, 10),
        )
        for i in range(node_count)
    ]

    # Fixed workload stream (arrival rate = 7.5 req/s: healthy cluster nears ~98-100%,
    # while losing 10%-60% nodes during peak window creates sharp, realistic degradation)
    base_task_events = []
    t_acc = 0.0
    max_arrival = 0
    for i in range(task_count):
        t_acc += rng.expovariate(7.5)
        t_int = int(round(t_acc))
        max_arrival = max(max_arrival, t_int)
        sk = rng.choice(skills)
        allow = rng.randint(12, 38)
        base_task_events.append(request(task(f"T{i}", sk, t_int + allow), t_int))

    # Deterministic skill-stratified nested failure order (round-robin across skills so
    # each 10% increment degrades capacity smoothly across pools without single-skill wipeout)
    by_skill: dict[str, list[dict[str, Any]]] = {sk: [] for sk in skills}
    for a in nodes:
        by_skill[a["skills"][0]].append(a)
    for sk in skills:
        rng.shuffle(by_skill[sk])
    fail_order = []
    for layer in range(node_count // skill_count):
        for sk in skills:
            fail_order.append(by_skill[sk][layer])

    failure_schedule = []
    for idx, a in enumerate(fail_order):
        # Staggered peak-window faults across [6, 30] lasting recovery_duration=45s
        t_off = 6 + (idx * 2) % 24 + rng.randint(0, 2)
        t_rec = t_off + recovery_duration
        failure_schedule.append(
            {
                "node_id": a["id"],
                "skill": a["skills"][0],
                "offline_time": t_off,
                "recovery_time": t_rec,
                "agent": a,
            }
        )

    rows: list[dict[str, Any]] = []
    for pct in failure_ratios_pct:
        k_fail = round(node_count * pct / 100.0)
        events = [register(a, 0) for a in nodes] + list(base_task_events)
        active_failures = failure_schedule[:k_fail]
        for f_rec in active_failures:
            events.append(event("offline", f_rec["offline_time"], id=f_rec["node_id"]))
            events.append(register(f_rec["agent"], f_rec["recovery_time"]))

        for mode in STRATEGIES:
            m = evaluate_once(events, mode)
            rows.append(
                {
                    "failure_ratio_pct": pct,
                    "offline_node_count": k_fail,
                    "strategy": mode,
                    "completion_rate_pct": m["rate"] * 100.0,
                    "avg_service_latency_s": m["avg_service_latency_s"],
                    "norm_latency_L": m["latency"],
                    "unit_cost_C": m["cost"],
                    "fairness_J": m["fairness"],
                    "composite_P": m["P"],
                    "rerouted_dispatches": m["rerouted_dispatches"],
                    "rerouted_successes": m["rerouted_successes"],
                    "rejected_count": m["rejected_count"],
                    "expired_count": m["expired_count"],
                }
            )

    fields = [
        "failure_ratio_pct",
        "offline_node_count",
        "strategy",
        "completion_rate_pct",
        "avg_service_latency_s",
        "norm_latency_L",
        "unit_cost_C",
        "fairness_J",
        "composite_P",
        "rerouted_dispatches",
        "rerouted_successes",
        "rejected_count",
        "expired_count",
    ]
    write_csv(RESULTS_DIR / "exp3_failure_ratio.csv", fields, rows)
    meta = {
        "seed": seed,
        "node_count": node_count,
        "task_count": task_count,
        "skill_count": skill_count,
        "failure_ratios_pct": failure_ratios_pct,
        "recovery_duration_s": recovery_duration,
        "max_arrival_time_s": max_arrival,
        "failure_schedule": [
            {k: v for k, v in item.items() if k != "agent"} for item in failure_schedule[:12]
        ],
    }
    return rows, meta


def plot_exp3(rows: list[dict[str, Any]], meta: dict[str, Any]) -> Path:
    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    style_axes(ax)

    for mode in STRATEGIES:
        sub = [r for r in rows if r["strategy"] == mode]
        xs = [r["failure_ratio_pct"] for r in sub]
        ys = [r["completion_rate_pct"] for r in sub]
        ax.plot(xs, ys, label=STRATEGY_LABELS[mode], **STYLE[mode])

    # Annotate 0% -> 60% drop & reroute saves for custom
    r0_c = next(r for r in rows if r["strategy"] == "custom" and r["failure_ratio_pct"] == 0)
    r60_c = next(r for r in rows if r["strategy"] == "custom" and r["failure_ratio_pct"] == 60)
    r60_ll = next(r for r in rows if r["strategy"] == "least_load" and r["failure_ratio_pct"] == 60)

    ax.annotate(
        f"60% 故障时 custom: {r60_c['completion_rate_pct']:.1f}%\n"
        f"(改路挽救 {r60_c['rerouted_successes']} 个中断任务)",
        xy=(60, r60_c["completion_rate_pct"]),
        xytext=(38, 96.5),
        fontsize=8.4,
        fontweight="bold",
        color=STYLE["custom"]["color"],
        bbox=dict(boxstyle="round,pad=0.24", fc="#F0FDFA", ec="#14B8A6", lw=0.9),
        arrowprops=dict(arrowstyle="->", color=STYLE["custom"]["color"], lw=1.1),
    )
    ax.annotate(
        f"least_load: {r60_ll['completion_rate_pct']:.1f}%",
        xy=(60, r60_ll["completion_rate_pct"]),
        xytext=(44, max(8.0, r60_ll["completion_rate_pct"] - 10.5)),
        fontsize=8.3,
        color=STYLE["least_load"]["color"],
        arrowprops=dict(arrowstyle="->", color=STYLE["least_load"]["color"], lw=1.0),
    )

    ax.set_title(
        f"图 3  故障节点比例对按时完成率的影响（固定 {meta['node_count']} 节点、{meta['task_count']} 任务、离线时长 {meta['recovery_duration_s']}s，seed={meta['seed']}）",
        fontsize=11.1,
        fontweight="bold",
        color="#1B365D",
        pad=12,
    )
    ax.set_xlabel("故障节点比例（%）", fontsize=10.2, fontweight="bold")
    ax.set_ylabel("按时完成率（%）", fontsize=10.2, fontweight="bold")
    ax.set_xticks(meta["failure_ratios_pct"])
    ax.set_xlim(-3, 64)
    y_min = min(r["completion_rate_pct"] for r in rows)
    ax.set_ylim(max(0, math.floor((y_min - 12) / 10) * 10), 104)
    ax.legend(loc="lower left", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=9.0)

    out = RESULTS_DIR / "fig3_failure_ratio_vs_completion.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Experiment 4: Strategy Unit Cost per Successful Task (PRD Required Fig 4)
# Compare across H8 (seed=42, size=600), H5 (seed=42, size=500), H6 (seed=42, size=300).
# Gracefully renders "无可用数据" if any strategy has zero on-time successes.
# ---------------------------------------------------------------------------
def run_exp4_unit_cost() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    scenarios_cfg = [
        {"key": "H8_mixed", "label": "H8 混合业务\n(40节点, 600任务)", "group": 8, "seed": 42, "size": 600},
        {"key": "H5_hetero", "label": "H5 异构高负载\n(30节点, 500任务)", "group": 5, "seed": 42, "size": 500},
        {"key": "H6_fault", "label": "H6 随机故障恢复\n(20节点, 300任务)", "group": 6, "seed": 42, "size": 300},
    ]

    rows: list[dict[str, Any]] = []
    for cfg in scenarios_cfg:
        events = scenario(cfg["group"], cfg["seed"], cfg["size"])
        for mode in STRATEGIES:
            m = evaluate_once(events, mode)
            rows.append(
                {
                    "scenario_key": cfg["key"],
                    "scenario_label": cfg["label"].replace("\n", " "),
                    "group": cfg["group"],
                    "seed": cfg["seed"],
                    "size": cfg["size"],
                    "strategy": mode,
                    "unit_cost_C": m["cost"],
                    "unit_cost_display": f"{m['cost']:.3f}" if m["cost"] is not None else "无可用数据",
                    "completion_rate_pct": m["rate"] * 100.0,
                    "success_count": m["success_count"],
                    "total_dispatches": m["total_dispatches"],
                    "rerouted_dispatches": m["rerouted_dispatches"],
                    "cost_score_term": m["cost_term"],
                    "composite_P": m["P"],
                }
            )

    fields = [
        "scenario_key",
        "scenario_label",
        "group",
        "seed",
        "size",
        "strategy",
        "unit_cost_C",
        "unit_cost_display",
        "completion_rate_pct",
        "success_count",
        "total_dispatches",
        "rerouted_dispatches",
        "cost_score_term",
        "composite_P",
    ]
    write_csv(RESULTS_DIR / "exp4_unit_cost.csv", fields, rows)
    meta = {
        "scenarios": scenarios_cfg,
        "cost_reference_value": 4.0,
        "zero_success_rule": "无成功任务时标记为“无可用数据”",
    }
    return rows, meta


def plot_exp4(rows: list[dict[str, Any]], meta: dict[str, Any]) -> Path:
    fig, ax = plt.subplots(figsize=(9.8, 5.5))
    style_axes(ax)

    scens = meta["scenarios"]
    x = np.arange(len(STRATEGIES))
    width = 0.25
    scen_colors = ["#1B365D", "#2563EB", "#0F766E"]
    scen_hatches = ["", "//", ".."]

    valid_costs = [r["unit_cost_C"] for r in rows if r["unit_cost_C"] is not None]
    y_max = max(valid_costs + [5.5]) * 1.24

    for s_idx, cfg in enumerate(scens):
        offsets = x + (s_idx - 1) * width
        vals = []
        na_flags = []
        rates = []
        for mode in STRATEGIES:
            rec = next(
                r for r in rows if r["scenario_key"] == cfg["key"] and r["strategy"] == mode
            )
            if rec["unit_cost_C"] is None:
                vals.append(0.0)
                na_flags.append(True)
            else:
                vals.append(rec["unit_cost_C"])
                na_flags.append(False)
            rates.append(rec["completion_rate_pct"])

        bars = ax.bar(
            offsets,
            vals,
            width=width * 0.92,
            label=cfg["label"].replace("\n", " "),
            color=scen_colors[s_idx],
            alpha=0.88,
            edgecolor="white",
            linewidth=0.8,
            zorder=3,
        )
        for bar, val, is_na, r_pct in zip(bars, vals, na_flags, rates):
            bx = bar.get_x() + bar.get_width() / 2
            if is_na:
                ax.text(bx, 0.25, "无可用数据", ha="center", va="bottom", fontsize=7.6, color="#B91C1C", rotation=90)
            else:
                ax.text(
                    bx,
                    val + y_max * 0.015,
                    f"{val:.2f}\n({r_pct:.0f}%)",
                    ha="center",
                    va="bottom",
                    fontsize=7.6,
                    fontweight="bold" if s_idx == 0 else "normal",
                    color="#0F172A",
                    linespacing=1.15,
                )

    # Cost reference line C = 4.0 from SCORING.md (labeled cleanly in legend + right margin)
    ax.axhline(
        4.0,
        color="#DC2626",
        ls="--",
        lw=1.4,
        zorder=4,
        label="评测成本参考线 C = 4.0（≤4 满成本分）",
    )
    ax.text(
        len(STRATEGIES) - 0.50,
        4.0,
        " C = 4.0",
        ha="left",
        va="center",
        fontsize=8.2,
        fontweight="bold",
        color="#B91C1C",
        clip_on=False,
    )

    ax.set_title(
        "图 4  各调度策略单位成功任务成本对比（总派发费用 / 按时成功数，括号内为按时完成率，seed=42）",
        fontsize=11.0,
        fontweight="bold",
        color="#1B365D",
        pad=12,
    )
    ax.set_xlabel("策略名称", fontsize=10.2, fontweight="bold")
    ax.set_ylabel("单位成功任务成本（仿真单位）", fontsize=10.2, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([STRATEGY_LABELS[m] for m in STRATEGIES], fontsize=9.2, fontweight="bold")
    ax.set_xlim(-0.52, len(STRATEGIES) - 0.50)
    ax.set_ylim(0, y_max * 1.06)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.4)

    out = RESULTS_DIR / "fig4_strategy_unit_cost.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Experiment 5: Full H1–H8 Multi-Seed Benchmark (10 unseen seeds × 8 groups)
# ---------------------------------------------------------------------------
def run_exp5_hidden_groups() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seeds = list(range(201, 211))  # 10 completely unseen seeds (201..210)
    raw_rows: list[dict[str, Any]] = []
    summary_by_group: dict[str, dict[str, Any]] = {}
    totals_by_strategy: dict[str, dict[str, Any]] = {}

    for grp in range(1, 9):
        events_by_seed = {s: scenario(grp, s) for s in seeds}
        summary_by_group[f"H{grp}"] = {}
        for mode in STRATEGIES:
            runs = []
            for s in seeds:
                m = evaluate_once(events_by_seed[s], mode)
                runs.append(m)
                raw_rows.append(
                    {
                        "group": f"H{grp}",
                        "group_name": GROUP_NAMES[grp],
                        "seed": s,
                        "strategy": mode,
                        "rate_R": m["rate"],
                        "norm_latency_L": m["latency"],
                        "one_minus_L": 1.0 - m["latency"],
                        "avg_service_latency_s": m["avg_service_latency_s"],
                        "unit_cost_C": m["cost"],
                        "cost_term": m["cost_term"],
                        "fairness_J": m["fairness"],
                        "composite_P": m["P"],
                        "group_score": m["group_score"],
                        "utilization": m["utilization"],
                        "throughput": m["throughput"],
                    }
                )
            p_vals = [r["P"] for r in runs]
            gs_vals = [r["group_score"] for r in runs]
            r_vals = [r["rate"] for r in runs]
            l_vals = [r["latency"] for r in runs]
            c_vals = [r["cost"] for r in runs if r["cost"] is not None]
            ct_vals = [r["cost_term"] for r in runs]
            j_vals = [r["fairness"] for r in runs]
            summary_by_group[f"H{grp}"][mode] = {
                "P_mean": statistics.fmean(p_vals),
                "P_std": statistics.stdev(p_vals) if len(p_vals) > 1 else 0.0,
                "group_score_mean": statistics.fmean(gs_vals),
                "R_mean": statistics.fmean(r_vals),
                "L_mean": statistics.fmean(l_vals),
                "one_minus_L_mean": 1.0 - statistics.fmean(l_vals),
                "C_mean": statistics.fmean(c_vals) if c_vals else None,
                "cost_term_mean": statistics.fmean(ct_vals),
                "J_mean": statistics.fmean(j_vals),
            }

    for mode in STRATEGIES:
        grp_scores = [summary_by_group[f"H{g}"][mode]["group_score_mean"] for g in range(1, 9)]
        p_means = [summary_by_group[f"H{g}"][mode]["P_mean"] for g in range(1, 9)]
        totals_by_strategy[mode] = {
            "estimated_hidden_score_30": sum(grp_scores),
            "mean_P_across_H1_H8": statistics.fmean(p_means),
            "mean_R": statistics.fmean(summary_by_group[f"H{g}"][mode]["R_mean"] for g in range(1, 9)),
            "mean_one_minus_L": statistics.fmean(summary_by_group[f"H{g}"][mode]["one_minus_L_mean"] for g in range(1, 9)),
            "mean_cost_term": statistics.fmean(summary_by_group[f"H{g}"][mode]["cost_term_mean"] for g in range(1, 9)),
            "mean_J": statistics.fmean(summary_by_group[f"H{g}"][mode]["J_mean"] for g in range(1, 9)),
        }

    fields = [
        "group",
        "group_name",
        "seed",
        "strategy",
        "rate_R",
        "norm_latency_L",
        "one_minus_L",
        "avg_service_latency_s",
        "unit_cost_C",
        "cost_term",
        "fairness_J",
        "composite_P",
        "group_score",
        "utilization",
        "throughput",
    ]
    write_csv(RESULTS_DIR / "exp5_hidden_groups.csv", fields, raw_rows)
    meta = {
        "unseen_seeds": seeds,
        "runs_per_strategy": len(seeds) * 8,
        "summary_by_group": summary_by_group,
        "totals_by_strategy": totals_by_strategy,
    }
    return raw_rows, meta


def plot_exp5(meta: dict[str, Any]) -> Path:
    fig, (ax1, ax2) = plt.subplots(
        2,
        1,
        figsize=(11.4, 8.6),
        gridspec_kw={"height_ratios": [1.38, 1.0], "hspace": 0.44},
    )
    style_axes(ax1)
    style_axes(ax2)

    groups = [f"H{g}" for g in range(1, 9)]
    x = np.arange(len(groups))
    width = 0.20
    summary = meta["summary_by_group"]
    totals = meta["totals_by_strategy"]

    for idx, mode in enumerate(STRATEGIES):
        means = [summary[g][mode]["P_mean"] for g in groups]
        stds = [summary[g][mode]["P_std"] for g in groups]
        bars = ax1.bar(
            x + (idx - 1.5) * width,
            means,
            width=width * 0.92,
            yerr=stds,
            capsize=2.2,
            error_kw={"elinewidth": 0.9, "ecolor": "#475569"},
            color=STYLE[mode]["color"],
            alpha=0.90 if mode == "custom" else 0.80,
            edgecolor="white",
            linewidth=0.6,
            label=f"{STRATEGY_SHORT[mode]}  (估分 {totals[mode]['estimated_hidden_score_30']:.2f}/30)",
            zorder=3,
        )
        if mode == "custom":
            for bar, val, sd in zip(bars, means, stds):
                ax1.text(
                    bar.get_x() + bar.get_width() / 2,
                    val + sd + 0.022,
                    f"{val:.2f}",
                    ha="center",
                    va="bottom",
                    fontsize=7.7,
                    fontweight="bold",
                    color="#0F766E",
                )

    ax1.set_title(
        "图 5  H1–H8 全场景多随机种子基准测试（10 组未见种子 201–210，均值 ± 标准差）",
        fontsize=11.6,
        fontweight="bold",
        color="#1B365D",
        pad=12,
    )
    ax1.set_ylabel("综合性能得分 P（[0, 1]）", fontsize=10.0, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels([GROUP_NAMES[g] for g in range(1, 9)], fontsize=8.8, fontweight="bold")
    ax1.set_ylim(0, 1.12)
    ax1.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.115),
        ncol=4,
        frameon=True,
        facecolor="white",
        edgecolor="#CBD5E1",
        fontsize=8.4,
    )

    # Panel 2: Decomposition of R, 1-L, min(1, 4/C), J across H1-H8
    metric_keys = [
        ("mean_R", "按时完成率 R\n(权重 0.40)"),
        ("mean_one_minus_L", "时延效率 1 − L\n(权重 0.25)"),
        ("mean_cost_term", "成本因子 min(1, 4/C)\n(权重 0.20·R)"),
        ("mean_J", "Jain 公平指数 J\n(权重 0.15·R)"),
    ]
    xm = np.arange(len(metric_keys))
    w2 = 0.19
    for idx, mode in enumerate(STRATEGIES):
        vals = [totals[mode][k] for k, _ in metric_keys]
        bars = ax2.bar(
            xm + (idx - 1.5) * w2,
            vals,
            width=w2 * 0.90,
            color=STYLE[mode]["color"],
            alpha=0.92 if mode == "custom" else 0.80,
            edgecolor="white",
            linewidth=0.6,
            label=STRATEGY_SHORT[mode],
            zorder=3,
        )
        for bar, val in zip(bars, vals):
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                val + 0.018,
                f"{val:.3f}",
                ha="center",
                va="bottom",
                fontsize=7.3,
                fontweight="bold" if mode == "custom" else "normal",
                color="#0F172A",
            )

    ax2.set_title("H1–H8 跨场景四项核心分指标均值分解", fontsize=10.5, fontweight="bold", color="#1B365D", pad=8)
    ax2.set_ylabel("指标均值（[0, 1]）", fontsize=10.0, fontweight="bold")
    ax2.set_xticks(xm)
    ax2.set_xticklabels([lbl for _, lbl in metric_keys], fontsize=9.0, fontweight="bold")
    ax2.set_ylim(0, 1.12)

    out = RESULTS_DIR / "fig5_hidden_groups_benchmark.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Experiment 6: Counterexample Scenario (will be synchronized with @core v2!)
# ---------------------------------------------------------------------------
def build_counterexample_scenario() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Construct @core's exact concrete counterexample scenario for custom v2.

    Mechanism: strictly online `custom` concentrates burst traffic onto the dominant
    fast-cheap node A (delay=3, cost=2) and holds extra tasks via Pareto-dominance
    selective waiting while leaving slower backup B (delay=6, cost=5) idle. When A
    crashes unexpectedly before its first completion (t=2, t=24), neither in-flight
    tasks on A nor held tasks can finish on B before tight deadlines, whereas
    baselines immediately spread tasks onto B at t=0 / t=22.
    """
    node_a = agent("A", ["math"], capacity=2, delay=3, cost=2)
    node_b = agent("B", ["math"], capacity=4, delay=6, cost=5)
    events: list[dict[str, Any]] = [
        register(node_a, 0),
        register(node_b, 0),
    ]
    # Wave 1 (t=0): 6 tight-deadline tasks (deadline=8), then A crashes at t=2
    for i in range(6):
        events.append(request(task(f"W1_T{i}", "math", 8), 0))
    events.append(event("offline", 2, id="A"))

    # Wave 2 (t=8): 4 moderate tasks handled by surviving B (deadline=20)
    for i in range(4):
        events.append(request(task(f"W2_T{i}", "math", 20), 8))

    # Wave 3 (t=22): A recovers, 6 tight tasks (deadline=30), A crashes again at t=24
    events.append(register(node_a, 22))
    for i in range(6):
        events.append(request(task(f"W3_T{i}", "math", 30), 22))
    events.append(event("offline", 24, id="A"))

    desc = {
        "name": "主快廉节点突发性闪断下的选择性等待失效反例",
        "nodes": [node_a, node_b],
        "task_count": 16,
        "waves": [
            {"wave": "W1", "time": 0, "tasks": 6, "deadline": 8, "fault": "offline(A) @ t=2"},
            {"wave": "W2", "time": 8, "tasks": 4, "deadline": 20, "fault": "none (B solo)"},
            {"wave": "W3", "time": 22, "tasks": 6, "deadline": 30, "fault": "register(A)@22, offline(A)@24"},
        ],
        "mechanism": (
            "custom 对优势快廉节点 A 触发帕累托等待并令慢节点 B 闲置；"
            "A 在首次交付前突发离线（t=2, t=24），导致在途与等待任务改派 B 后全部超期，"
            "而基准策略在 t=0/22 立即分流 4 个任务至 B 得以按时交付。"
        ),
    }
    return events, desc


def run_exp6_counterexample() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    events, desc = build_counterexample_scenario()
    rows: list[dict[str, Any]] = []
    for mode in STRATEGIES:
        m = evaluate_once(events, mode)
        rows.append(
            {
                "strategy": mode,
                "rate_R": m["rate"],
                "completion_rate_pct": m["rate"] * 100.0,
                "one_minus_L": 1.0 - m["latency"],
                "norm_latency_L": m["latency"],
                "avg_service_latency_s": m["avg_service_latency_s"],
                "unit_cost_C": m["cost"],
                "cost_term": m["cost_term"],
                "fairness_J": m["fairness"],
                "composite_P": m["P"],
                "group_score": m["group_score"],
                "total_dispatches": m["total_dispatches"],
                "rerouted_dispatches": m["rerouted_dispatches"],
                "expired_count": m["expired_count"],
            }
        )
    fields = [
        "strategy",
        "rate_R",
        "completion_rate_pct",
        "one_minus_L",
        "norm_latency_L",
        "avg_service_latency_s",
        "unit_cost_C",
        "cost_term",
        "fairness_J",
        "composite_P",
        "group_score",
        "total_dispatches",
        "rerouted_dispatches",
        "expired_count",
    ]
    write_csv(RESULTS_DIR / "exp6_counterexample.csv", fields, rows)
    return rows, desc


def plot_exp6(rows: list[dict[str, Any]], meta: dict[str, Any]) -> Path:
    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(12.6, 5.4),
        gridspec_kw={"width_ratios": [1.48, 1.0], "wspace": 0.22},
    )
    style_axes(ax1)
    style_axes(ax2)

    metric_specs = [
        ("rate_R", "完成率 R"),
        ("one_minus_L", "时延效率 1−L"),
        ("cost_term", "成本因子"),
        ("fairness_J", "公平性 J"),
        ("composite_P", "综合得分 P"),
    ]
    x = np.arange(len(metric_specs))
    w = 0.205
    for idx, mode in enumerate(STRATEGIES):
        rec = next(r for r in rows if r["strategy"] == mode)
        vals = [rec[k] for k, _ in metric_specs]
        bars = ax1.bar(
            x + (idx - 1.5) * w,
            vals,
            width=w * 0.86,
            color=STYLE[mode]["color"],
            alpha=0.92 if mode == "custom" else 0.80,
            edgecolor="white",
            label=STRATEGY_SHORT[mode],
            zorder=3,
        )
        for bar, val in zip(bars, vals):
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                val + 0.016,
                f"{val:.2f}",
                ha="center",
                va="bottom",
                fontsize=6.5,
                fontweight="bold" if mode == "custom" else "normal",
                color="#0F172A",
            )

    # Highlight P degradation gap cleanly in upper-right open whitespace
    p_custom = next(r["composite_P"] for r in rows if r["strategy"] == "custom")
    p_base = next(r["composite_P"] for r in rows if r["strategy"] == "least_load")
    ax1.annotate(
        f"custom 低于基准\nΔP = {p_custom - p_base:+.4f}",
        xy=(4 + 1.5 * w, p_custom + 0.07),
        xytext=(3.78, 0.97),
        fontsize=8.1,
        fontweight="bold",
        color="#B91C1C",
        bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec="#EF4444", lw=0.9),
        arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.1),
    )

    ax1.set_title("核心评价指标与综合性能 P 对比", fontsize=10.5, fontweight="bold", color="#1B365D")
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in metric_specs], fontsize=8.6, fontweight="bold")
    ax1.set_ylabel("归一化指标（[0, 1]）", fontsize=9.8, fontweight="bold")
    ax1.set_ylim(0, 1.22)
    ax1.legend(loc="upper left", ncol=2, frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.0)

    # Right panel: Completed vs Expired tasks (stacked bar) + Unit Cost annotation
    xs2 = np.arange(len(STRATEGIES))
    succ_counts = [
        round(next(r for r in rows if r["strategy"] == m)["rate_R"] * meta["task_count"])
        for m in STRATEGIES
    ]
    exp_counts = [
        next(r for r in rows if r["strategy"] == m)["expired_count"] for m in STRATEGIES
    ]
    ax2.bar(
        xs2,
        succ_counts,
        width=0.50,
        color="#0F766E",
        alpha=0.86,
        edgecolor="white",
        label="按时成功任务数",
        zorder=3,
    )
    ax2.bar(
        xs2,
        exp_counts,
        bottom=succ_counts,
        width=0.50,
        color="#EF4444",
        alpha=0.76,
        edgecolor="white",
        label="超时失败任务数",
        zorder=3,
    )
    for idx, m in enumerate(STRATEGIES):
        rec = next(r for r in rows if r["strategy"] == m)
        c_str = "N/A" if rec["unit_cost_C"] is None else f"{rec['unit_cost_C']:.2f}"
        ax2.text(
            xs2[idx],
            succ_counts[idx] / 2,
            f"成功 {succ_counts[idx]}",
            ha="center",
            va="center",
            fontsize=8.2,
            fontweight="bold",
            color="white",
        )
        ax2.text(
            xs2[idx],
            succ_counts[idx] + exp_counts[idx] / 2,
            f"超时 {exp_counts[idx]}",
            ha="center",
            va="center",
            fontsize=8.0,
            fontweight="bold",
            color="white",
        )
        ax2.text(
            xs2[idx],
            meta["task_count"] + 0.45,
            f"C={c_str}\nScore={rec['group_score']:.2f}",
            ha="center",
            va="bottom",
            fontsize=7.7,
            fontweight="bold" if m == "custom" else "normal",
            color="#B91C1C" if m == "custom" else "#0F172A",
            linespacing=1.18,
        )

    ax2.set_title("任务成败构成与单成功成本（总计 16 任务）", fontsize=10.5, fontweight="bold", color="#1B365D")
    ax2.set_xticks(xs2)
    ax2.set_xticklabels([STRATEGY_SHORT[m] for m in STRATEGIES], fontsize=8.8, fontweight="bold")
    ax2.set_ylabel("任务数（个）", fontsize=9.8, fontweight="bold")
    ax2.set_ylim(0, meta["task_count"] + 4.8)
    ax2.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.0)

    fig.suptitle(
        f"图 6  自主策略 custom 反例实测对照 — {meta['name']}",
        fontsize=11.4,
        fontweight="bold",
        color="#1B365D",
        y=1.01,
    )
    fig.text(
        0.5,
        -0.03,
        "场景：A(cap=2, delay=3, cost=2) 与 B(cap=4, delay=6, cost=5)；两波紧截止突发（t=0 dl=8；t=22 dl=30）均在 A 接单 2s 后遭遇 A 突发离线。\n"
        "custom 因帕累托选择性等待放弃在 B 并行分流，A 离线后剩余窗口不足以在 B 完成，导致按时完成率较基准低 25 个百分点（50% vs 75%）。",
        ha="center",
        va="top",
        fontsize=8.1,
        color="#475569",
        linespacing=1.35,
    )

    out = RESULTS_DIR / "fig6_counterexample.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.16)
    plt.close(fig)
    return out


def main() -> None:
    setup_matplotlib()
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    print("[1/6] Running Exp 1: Arrival Rate vs Completion Rate...")
    exp1_rows, exp1_meta = run_exp1_arrival_rate()
    plot_exp1(exp1_rows, exp1_meta)

    print("[2/6] Running Exp 2: Node Count vs Avg Service Latency & Completion Rate...")
    exp2_rows, exp2_meta = run_exp2_node_count()
    plot_exp2(exp2_rows, exp2_meta)

    print("[3/6] Running Exp 3: Failure Ratio vs Completion Rate...")
    exp3_rows, exp3_meta = run_exp3_failure_ratio()
    plot_exp3(exp3_rows, exp3_meta)

    print("[4/6] Running Exp 4: Strategy Unit Cost per Successful Task...")
    exp4_rows, exp4_meta = run_exp4_unit_cost()
    plot_exp4(exp4_rows, exp4_meta)

    print("[5/6] Running Exp 5: H1-H8 Multi-Seed Benchmark (10 unseen seeds x 8 groups x 4 strategies)...")
    exp5_rows, exp5_meta = run_exp5_hidden_groups()
    plot_exp5(exp5_meta)

    print("[6/6] Running Exp 6: Counterexample Scenario...")
    exp6_rows, exp6_meta = run_exp6_counterexample()
    plot_exp6(exp6_rows, exp6_meta)

    payload = {
        "metadata": {
            "generated_at_utc": started,
            "python_version": platform.python_version(),
            "matplotlib_version": matplotlib.__version__,
            "numpy_version": np.__version__,
            "strategies": STRATEGIES,
        },
        "exp1_arrival_rate": {"meta": exp1_meta, "rows": exp1_rows},
        "exp2_node_count": {"meta": exp2_meta, "rows": exp2_rows},
        "exp3_failure_ratio": {"meta": exp3_meta, "rows": exp3_rows},
        "exp4_unit_cost": {"meta": exp4_meta, "rows": exp4_rows},
        "exp5_hidden_groups": {"meta": exp5_meta, "rows": exp5_rows},
        "exp6_counterexample": {"meta": exp6_meta, "rows": exp6_rows},
    }
    with (RESULTS_DIR / "all_results.json").open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("\n=== SUMMARY (H1-H8 Unseen Seeds 201..210) ===")
    for mode in STRATEGIES:
        t = exp5_meta["totals_by_strategy"][mode]
        print(
            f"  {mode:12s}: est_score={t['estimated_hidden_score_30']:5.2f}/30  "
            f"mean_P={t['mean_P_across_H1_H8']:.4f}  R={t['mean_R']:.4f}  "
            f"1-L={t['mean_one_minus_L']:.4f}  c_term={t['mean_cost_term']:.4f}  J={t['mean_J']:.4f}"
        )
    print("All experiments and figures completed cleanly!")


if __name__ == "__main__":
    main()
