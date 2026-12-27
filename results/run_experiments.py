"""重新运行报告中的四个对照实验，并保存原始数据。

在仓库根目录运行：
    python results/run_experiments.py

只使用 Python 3.12 标准库、教师提供的 simulator.py 和本项目的 student.py。
图表由 results/plot_results.py 生成（需要 matplotlib）。
"""
from __future__ import annotations

import copy
import csv
import json
import statistics
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent
DATA_DIR = RESULTS_DIR / "data"
MODES = ("random", "round_robin", "least_load", "custom")
SEED = 42


class RecordingSender:
    """在提交给教师 simulator 的 send 函数外记录成功任务的服务时延。"""

    def __init__(self):
        self.switch = None
        self.arrivals = {}
        self.service_latencies = []

    def __call__(self, event):
        kind = event.get("type")
        if kind == "reset":
            self.switch = Switch()
            return []
        if kind == "snapshot":
            return self.switch.snapshot()
        if kind == "request":
            self.arrivals[event["task"]["id"]] = event["time"]
        actions = self.switch.step(event)
        for action in actions:
            if isinstance(action, list) and action and action[0] == "result":
                task_id = action[1]
                self.service_latencies.append(event["time"] - self.arrivals[task_id])
        return actions


def p_score(metrics):
    if metrics["cost"] is None:
        return 0.0
    r = metrics["rate"]
    l = metrics["latency"]
    c = metrics["cost"]
    j = metrics["fairness"]
    return 0.4 * r + 0.25 * (1 - l) + r * (0.2 * min(1, 4 / c) + 0.15 * j)


def run_case(events, mode):
    sender = RecordingSender()
    metrics = simulate(sender, events, mode)
    average_service = statistics.mean(sender.service_latencies) if sender.service_latencies else None
    return metrics, average_service, len(sender.service_latencies)


def base_row(experiment, base_name, events, strategy, mode_metrics, avg_service, success_count):
    metrics = mode_metrics
    requests = sum(1 for event in events if event["type"] == "request")
    node_ids = {
        event["agent"]["id"] for event in events if event["type"] == "register"
    }
    return {
        "experiment": experiment,
        "scenario": base_name,
        "seed": SEED,
        "strategy": strategy,
        "requests": requests,
        "nodes": len(node_ids),
        "success_count": success_count,
        "success_rate_pct": round(metrics["rate"] * 100, 6),
        "avg_service_latency_s": round(avg_service, 6) if avg_service is not None else "",
        "normalized_latency": round(metrics["latency"], 6),
        "cost_per_success": "" if metrics["cost"] is None else round(metrics["cost"], 6),
        "fairness_jain": round(metrics["fairness"], 6),
        "blocked_rate": round(metrics["blocked"], 6),
        "throughput": round(metrics["throughput"], 6),
        "utilization": round(metrics["utilization"], 6),
        "P_score": round(p_score(metrics), 6),
    }


def scale_requests(events, factor):
    """按比例缩放请求到达时刻，并平移截止时刻以保持每个任务的允许时长。"""
    out = []
    for event in events:
        item = copy.deepcopy(event)
        if item["type"] == "request":
            arrival = item["time"]
            allowed = item["task"]["deadline"] - arrival
            item["time"] = arrival * factor
            item["task"]["deadline"] = item["time"] + allowed
        out.append(item)
    return out


def arrival_rate(events):
    arrivals = [event["time"] for event in events if event["type"] == "request"]
    span = max(arrivals) - min(arrivals)
    return len(arrivals) / span if span > 1e-12 else 0.0


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def experiment_arrival():
    """图 1：H1 常规业务；缩放请求到达时间，保持允许时长。"""
    base = scenario(1, SEED, 300)
    factors = [0.25, 0.125, 0.0625, 0.03125, 0.015625, 0.0078125, 0.00390625]
    rows = []
    rates = {}
    for factor in factors:
        events = scale_requests(base, factor)
        rate = arrival_rate(events)
        rates[str(factor)] = rate
        for mode in MODES:
            metrics, avg, successes = run_case(events, mode)
            row = base_row("exp1_arrival", "H1", events, mode, metrics, avg, successes)
            row["scale_factor"] = factor
            row["arrival_rate_req_per_s"] = round(rate, 6)
            rows.append(row)
    fieldnames = list(rows[0].keys())
    write_csv(DATA_DIR / "exp1_arrival.csv", rows, fieldnames)
    return {
        "base": "scenario(1, 42, 300)",
        "scale_factors": factors,
        "actual_arrival_rate_req_per_s": {str(k): round(v, 6) for k, v in rates.items()},
        "arrival_rate_definition": "请求数 / (最后请求到达时刻 - 最早请求到达时刻)",
    }


def experiment_nodes():
    """图 2：H5 异构高负载；固定请求，改变节点数。"""
    base = scenario(5, SEED, 500)
    registrations = [event for event in base if event["type"] == "register"]
    non_registration = [event for event in base if event["type"] != "register"]
    node_counts = [9, 12, 15, 18, 21, 24, 27, 30]
    rows = []
    for node_count in node_counts:
        events = copy.deepcopy(registrations[:node_count] + non_registration)
        for mode in MODES:
            metrics, avg, successes = run_case(events, mode)
            row = base_row("exp2_nodes", "H5", events, mode, metrics, avg, successes)
            row["node_count"] = node_count
            rows.append(row)
    write_csv(DATA_DIR / "exp2_nodes.csv", rows, list(rows[0].keys()))
    return {
        "base": "scenario(5, 42, 500)",
        "node_counts": node_counts,
        "node_selection": "保留注册顺序中的前 K 个节点，所有请求保持不变",
    }


def experiment_faults():
    """图 3：H5；固定请求，改变故障节点比例；t=5s 离线，t=35s 恢复。"""
    base = scenario(5, SEED, 500)
    registrations = [event for event in base if event["type"] == "register"]
    non_registration = [event for event in base if event["type"] != "register"]
    node_counts = [0, 3, 6, 9, 12, 15]
    rows = []
    points = []
    for failed_count in node_counts:
        selected = registrations[:failed_count]
        failed_ids = [event["agent"]["id"] for event in selected]
        events = copy.deepcopy(base)
        for event in selected:
            agent = event["agent"]
            events.append({"type": "offline", "time": 5, "id": agent["id"]})
            events.append({"type": "register", "time": 35, "agent": copy.deepcopy(agent)})
        ratio = failed_count / len(registrations) * 100
        points.append({
            "fault_ratio_pct": ratio,
            "fault_count": failed_count,
            "total_nodes": len(registrations),
            "failed_nodes": failed_ids,
            "offline_time_s": 5,
            "recovery_time_s": 35,
        })
        for mode in MODES:
            metrics, avg, successes = run_case(events, mode)
            row = base_row("exp3_faults", "H5", events, mode, metrics, avg, successes)
            row["fault_ratio_pct"] = round(ratio, 6)
            row["fault_count"] = failed_count
            row["offline_time_s"] = 5
            row["recovery_time_s"] = 35
            row["failed_nodes"] = ",".join(failed_ids)
            rows.append(row)
    write_csv(DATA_DIR / "exp3_faults.csv", rows, list(rows[0].keys()))
    return {
        "base": "scenario(5, 42, 500)",
        "fault_points": points,
        "node_selection": "按注册顺序选择前 K 个节点（A0..A{K-1}）",
    }


def experiment_cost():
    """图 4：H8 混合业务；固定种子比较四种策略的单位成功成本。"""
    events = scenario(8, SEED, 600)
    rows = []
    for mode in MODES:
        metrics, avg, successes = run_case(events, mode)
        row = base_row("exp4_cost", "H8", events, mode, metrics, avg, successes)
        rows.append(row)
    write_csv(DATA_DIR / "exp4_cost.csv", rows, list(rows[0].keys()))
    return {
        "base": "scenario(8, 42, 600)",
        "metric": "全部派发费用 / 按时成功任务数；无成功任务时图中标注“无可用数据”",
    }


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    metadata = {
        "seed": SEED,
        "strategies": list(MODES),
        "custom_constants": {
            "cost_weight": Switch.CUSTOM_COST_WEIGHT,
            "load_weight": Switch.CUSTOM_LOAD_WEIGHT,
            "count_weight": Switch.CUSTOM_COUNT_WEIGHT,
            "util_weight": Switch.CUSTOM_UTIL_WEIGHT,
        },
        "experiments": {},
    }
    for name, function in (
        ("exp1_arrival", experiment_arrival),
        ("exp2_nodes", experiment_nodes),
        ("exp3_faults", experiment_faults),
        ("exp4_cost", experiment_cost),
    ):
        print(f"running {name} ...", flush=True)
        metadata["experiments"][name] = function()
    (DATA_DIR / "experiment_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("saved raw data under", DATA_DIR)
    print("custom constants:", metadata["custom_constants"])


if __name__ == "__main__":
    main()
