"""生成 AgentSwitch 课程实验的原始数据。

运行（项目根目录）：
    py -3.12 -B results/run_experiments.py

只使用 Python 标准库和项目自带模块；调用 simulator.simulate 和
student.Switch。输出写入 results/raw/。
"""

from __future__ import annotations

import copy
import csv
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import event
from simulator import scenario, simulate
from student import Switch

MODES = ("random", "round_robin", "least_load", "custom")
SEED = 42
RAW_DIR = Path(__file__).resolve().parent / "raw"


class InProcessSwitch:
    """模拟 worker.py 的协议转发，并记录事件和动作。"""

    def __init__(self):
        self.switch = Switch()
        self.log = []

    def __call__(self, event):
        kind = event["type"]
        if kind == "reset":
            self.switch = Switch()
            result = []
        elif kind == "snapshot":
            result = self.switch.snapshot()
        else:
            result = self.switch.step(event)
        self.log.append((event, result))
        return result


def run_once(events, mode):
    """运行一个事件序列，返回仿真器指标和按时成功任务的平均服务时延。"""
    channel = InProcessSwitch()
    metrics = simulate(channel, events, mode)
    arrivals = {
        item["task"]["id"]: item["time"]
        for item in events
        if item["type"] == "request"
    }
    service_times = []
    for ev, actions in channel.log:
        if ev["type"] == "reset":
            continue
        for action in actions:
            if action[0] == "result":
                task_id = action[1]
                service_times.append(ev["time"] - arrivals[task_id])
    result = dict(metrics)
    result["avg_service_latency_s"] = (
        mean(service_times) if service_times else None
    )
    result["successes"] = len(service_times)
    result["requests"] = len(arrivals)
    return result


def rounded(value):
    if value is None:
        return ""
    if isinstance(value, float):
        return round(value, 6)
    return value


def metric_row(strategy, metrics, nodes):
    return {
        "strategy": strategy,
        "nodes": nodes,
        "requests": metrics["requests"],
        "successes": metrics["successes"],
        "completion_rate": rounded(metrics["rate"]),
        "avg_service_latency_s": rounded(metrics["avg_service_latency_s"]),
        "normalized_latency": rounded(metrics["latency"]),
        "unit_cost": rounded(metrics["cost"]),
        "fairness": rounded(metrics["fairness"]),
        "blocked": rounded(metrics["blocked"]),
        "throughput": rounded(metrics["throughput"]),
        "utilization": rounded(metrics["utilization"]),
    }


def node_count(events):
    return len(
        {
            item["agent"]["id"]
            for item in events
            if item["type"] == "register"
        }
    )


def arrival_rate(events):
    times = sorted(
        item["time"] for item in events if item["type"] == "request"
    )
    if len(times) < 2 or times[-1] == times[0]:
        return 0.0
    return (len(times) - 1) / (times[-1] - times[0])


def scale_times(events, factor):
    """缩放所有事件时间；请求的 deadline 随到达时间等量平移。"""
    result = []
    for original in events:
        item = copy.deepcopy(original)
        old_time = original["time"]
        item["time"] = round(old_time * factor, 6)
        if item["type"] == "request":
            allowance = original["task"]["deadline"] - old_time
            item["task"]["deadline"] = round(item["time"] + allowance, 6)
        result.append(item)
    return result


def write_csv(filename, rows, fieldnames):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with (RAW_DIR / filename).open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fieldnames, extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(rows)


def experiment_arrival_rate():
    base = scenario(1, SEED, 400)
    factors = (
        0.25,
        0.125,
        0.0625,
        0.03125,
        0.015625,
        0.0078125,
        0.00390625,
    )
    rows = []
    for factor in factors:
        events = scale_times(base, factor)
        measured_rate = arrival_rate(events)
        nodes = node_count(events)
        for mode in MODES:
            metrics = run_once(events, mode)
            row = {
                "experiment": "E1-arrival-rate",
                "factor": factor,
                "arrival_rate_req_per_s": rounded(measured_rate),
                **metric_row(mode, metrics, nodes),
            }
            rows.append(row)
    fields = [
        "experiment",
        "factor",
        "arrival_rate_req_per_s",
        "strategy",
        "nodes",
        "requests",
        "successes",
        "completion_rate",
        "avg_service_latency_s",
        "normalized_latency",
        "unit_cost",
        "fairness",
        "blocked",
        "throughput",
        "utilization",
    ]
    write_csv("arrival_rate.csv", rows, fields)
    config = {
        "base_scenario": "scenario(group=1, seed=42, size=400)",
        "factors": list(factors),
        "arrival_rate_formula": "(requests - 1) / (last_arrival - first_arrival)",
        "deadline_rule": "deadline = new_arrival + (old_deadline - old_arrival)",
        "requests": 400,
        "nodes": 10,
    }
    return rows, config


def experiment_node_count():
    base = scenario(5, SEED, 500)
    other_types = {
        item["type"] for item in base
    } - {"register", "request"}
    if other_types:
        raise RuntimeError(f"unexpected event types: {sorted(other_types)}")
    node_ids = sorted(
        item["agent"]["id"]
        for item in base
        if item["type"] == "register"
    )
    counts = (10, 15, 20, 25, 30)
    rows = []
    for count in counts:
        allowed = set(node_ids[:count])
        events = [
            copy.deepcopy(item)
            for item in base
            if item["type"] == "request"
            or (
                item["type"] == "register"
                and item["agent"]["id"] in allowed
            )
        ]
        requested_skills = {
            item["task"]["skill"]
            for item in events
            if item["type"] == "request"
        }
        registered_skills = {
            skill
            for item in events
            if item["type"] == "register"
            for skill in item["agent"]["skills"]
        }
        if not requested_skills <= registered_skills:
            raise RuntimeError(
                f"node count {count} misses skills "
                f"{sorted(requested_skills - registered_skills)}"
            )
        for mode in MODES:
            metrics = run_once(events, mode)
            rows.append(
                {
                    "experiment": "E2-node-count",
                    "node_count": count,
                    **metric_row(mode, metrics, count),
                }
            )
    fields = [
        "experiment",
        "node_count",
        "strategy",
        "nodes",
        "requests",
        "successes",
        "completion_rate",
        "avg_service_latency_s",
        "normalized_latency",
        "unit_cost",
        "fairness",
        "blocked",
        "throughput",
        "utilization",
    ]
    write_csv("node_count.csv", rows, fields)
    config = {
        "base_scenario": "scenario(group=5, seed=42, size=500)",
        "node_counts": list(counts),
        "node_selection": "first N node IDs from the 30-node base; all skills covered",
        "service_latency_rule": "mean(delivery_time - request_arrival) over on-time successful tasks",
        "requests": 500,
    }
    return rows, config


def experiment_failure_ratio():
    base = scenario(5, SEED, 500)
    node_ids = sorted(
        item["agent"]["id"]
        for item in base
        if item["type"] == "register"
    )
    fractions = (0, 10, 20, 30, 40, 50)
    offline_time = 10
    rows = []
    for percent in fractions:
        failed_count = round(len(node_ids) * percent / 100)
        failed = node_ids[:failed_count]
        events = copy.deepcopy(base)
        events.extend(
            event("offline", offline_time, id=node_id)
            for node_id in failed
        )
        for mode in MODES:
            metrics = run_once(events, mode)
            rows.append(
                {
                    "experiment": "E3-failure-ratio",
                    "failure_pct": percent,
                    "failed_nodes": failed_count,
                    "offline_time_s": offline_time,
                    **metric_row(mode, metrics, len(node_ids)),
                }
            )
    fields = [
        "experiment",
        "failure_pct",
        "failed_nodes",
        "offline_time_s",
        "strategy",
        "nodes",
        "requests",
        "successes",
        "completion_rate",
        "avg_service_latency_s",
        "normalized_latency",
        "unit_cost",
        "fairness",
        "blocked",
        "throughput",
        "utilization",
    ]
    write_csv("failure_ratio.csv", rows, fields)
    config = {
        "base_scenario": "scenario(group=5, seed=42, size=500)",
        "failure_pcts": list(fractions),
        "offline_time_s": offline_time,
        "node_selection": "first k node IDs; nodes stay offline (no recovery)",
        "nodes": 30,
        "requests": 500,
    }
    return rows, config


def experiment_strategy_cost():
    base = scenario(8, SEED, 600)
    nodes = node_count(base)
    rows = []
    for mode in MODES:
        metrics = run_once(base, mode)
        rows.append(
            {
                "experiment": "E4-strategy-cost",
                "scenario": "group8-mixed",
                **metric_row(mode, metrics, nodes),
            }
        )
    fields = [
        "experiment",
        "scenario",
        "strategy",
        "nodes",
        "requests",
        "successes",
        "completion_rate",
        "avg_service_latency_s",
        "normalized_latency",
        "unit_cost",
        "fairness",
        "blocked",
        "throughput",
        "utilization",
    ]
    write_csv("strategy_cost.csv", rows, fields)
    config = {
        "base_scenario": "scenario(group=8, seed=42, size=600)",
        "scenario_name": "H8-mixed",
        "unit_cost_rule": "total dispatch cost / on-time successful tasks",
        "requests": 600,
        "nodes": nodes,
    }
    return rows, config


def experiment_strategy_summary():
    rows = []
    group_sizes = {}
    for group in range(1, 9):
        events = scenario(group, SEED)
        request_total = sum(
            1 for item in events if item["type"] == "request"
        )
        group_sizes[group] = request_total
        for mode in MODES:
            metrics = run_once(events, mode)
            rows.append(
                {
                    "experiment": "E5-strategy-summary",
                    "group": group,
                    **metric_row(mode, metrics, node_count(events)),
                }
            )
    fields = [
        "experiment",
        "group",
        "strategy",
        "nodes",
        "requests",
        "successes",
        "completion_rate",
        "avg_service_latency_s",
        "normalized_latency",
        "unit_cost",
        "fairness",
        "blocked",
        "throughput",
        "utilization",
    ]
    write_csv("strategy_summary.csv", rows, fields)
    config = {
        "scenarios": "scenario(group=1..8, seed=42) with default sizes",
        "group_sizes": group_sizes,
    }
    return rows, config


def git_value(*args):
    try:
        return subprocess.check_output(
            ["git", "-C", str(ROOT), *args],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return None


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    experiments = {}
    counts = {}
    for key, builder, filename in (
        ("E1", experiment_arrival_rate, "arrival_rate.csv"),
        ("E2", experiment_node_count, "node_count.csv"),
        ("E3", experiment_failure_ratio, "failure_ratio.csv"),
        ("E4", experiment_strategy_cost, "strategy_cost.csv"),
        ("E5", experiment_strategy_summary, "strategy_summary.csv"),
    ):
        rows, config = builder()
        experiments[key] = config
        counts[filename] = len(rows)
        print(f"{filename}: {len(rows)} rows")

    metadata = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "student_code_commit": git_value(
            "log", "-1", "--format=%h", "--", "student.py"
        ),
        "repository_head": git_value("rev-parse", "--short", "HEAD"),
        "seed": SEED,
        "modes": list(MODES),
        "row_counts": counts,
        "experiments": experiments,
    }
    (RAW_DIR / "experiment_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        "metadata:",
        json.dumps(
            {
                key: metadata[key]
                for key in (
                    "generated_at",
                    "python",
                    "student_code_commit",
                    "repository_head",
                )
            },
            ensure_ascii=False,
        ),
    )


if __name__ == "__main__":
    main()
