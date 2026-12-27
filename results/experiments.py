#!/usr/bin/env python3
"""AgentSwitch 对照实验：生成可复现的逐次运行原始数据。

在进程内把真实 student.Switch 接到课程 simulator.simulate；reset 新建实例，
其余事件原样交给 Switch.step，语义与 worker.py 的 JSON 转发一致。
"""
from __future__ import annotations

import hashlib
import json
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

RAW = ROOT / "results" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

MAIN_MODES = ["random", "round_robin", "least_load", "custom"]
OFFICIAL_MODES = ["static", *MAIN_MODES]
SKILLS = ["math", "code", "log", "search"]
# 每个技能组的节点池：一个快而贵的节点 + 一个慢而便宜的节点，容量不同。
PROFILES = [
    {"delay": 1, "capacity": 1, "cost": 9},
    {"delay": 4, "capacity": 2, "cost": 2},
]


def digest(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def controlled_topology(n_nodes: int) -> list[dict]:
    """每个技能组都由相同的快/慢节点对组成，节点数取 8 的倍数。"""
    if n_nodes % (4 * len(PROFILES)) != 0:
        raise ValueError("节点数必须是 8 的倍数，才能保持能力与报价构成不变")
    copies = n_nodes // (4 * len(PROFILES))
    nodes = []
    for skill_index, skill in enumerate(SKILLS):
        for copy in range(copies):
            for profile_index, profile in enumerate(PROFILES):
                nodes.append(
                    {
                        "type": "register",
                        "time": 0,
                        "agent": {
                            "id": f"A{skill_index}{copy}{profile_index}",
                            "skills": [skill],
                            "capacity": profile["capacity"],
                            "delay": profile["delay"],
                            "cost": profile["cost"],
                        },
                    }
                )
    return nodes


def controlled_requests(seed: int, count: int, rate: float, window=(12, 36)) -> list[dict]:
    """Poisson 到达；保留相同任务序列，只由 rate 决定到达间隔。"""
    rng = random.Random(seed * 1009 + 81)
    events = []
    now = 0.0
    for index in range(count):
        now += rng.expovariate(rate)
        skill = SKILLS[rng.randrange(len(SKILLS))]
        allowed = rng.randint(*window)
        events.append(
            {
                "type": "request",
                "time": now,
                "task": {
                    "id": f"T{index}",
                    "skill": skill,
                    "deadline": now + allowed,
                    "deps": [],
                    "target": None,
                },
            }
        )
    return events


def controlled_events(seed: int, count: int, rate: float, n_nodes: int) -> list[dict]:
    return controlled_topology(n_nodes) + controlled_requests(seed, count, rate)


def failure_events(
    seed: int,
    fraction: float,
    *,
    n_nodes: int = 16,
    count: int = 300,
    rate: float = 8.0,
    fault_time: float = 15.0,
) -> tuple[list[dict], list[str]]:
    events = controlled_events(seed, count, rate, n_nodes)
    node_ids = [event["agent"]["id"] for event in events if event["type"] == "register"]
    rng = random.Random(seed * 733 + 29)
    offline = rng.sample(node_ids, round(fraction * len(node_ids)))
    for node_id in offline:
        events.append({"type": "offline", "time": fault_time, "id": node_id})
    return events, sorted(offline)


def quality(metrics: dict) -> float | None:
    if metrics.get("cost") is None:
        return None
    r = metrics["rate"]
    return (
        0.40 * r
        + 0.25 * (1 - metrics["latency"])
        + r
        * (
            0.20 * min(1, 4 / metrics["cost"])
            + 0.15 * metrics["fairness"]
        )
    )


def observe(events: list[dict], mode: str) -> dict:
    """运行仿真并同时记录成功时延、派发次数和费用去向。"""
    box = {}
    arrivals = {}
    attempts = defaultdict(list)
    delivered = {}
    latencies = {}

    def send(event):
        kind = event["type"]
        if kind == "reset":
            box["switch"] = Switch()
            return []
        if kind == "snapshot":
            return box["switch"].snapshot()
        if kind == "request":
            task_id = event["task"]["id"]
            arrivals.setdefault(task_id, event["time"])
        switch = box["switch"]
        actions = switch.step(event)
        now = event.get("time", 0)
        for action in actions:
            if action[0] == "start":
                node = switch.nodes[action[2]]
                attempts[action[1]].append(
                    {"time": now, "agent": action[2], "cost": float(node.cost)}
                )
            elif action[0] == "result":
                delivered[action[1]] = now
                latencies[action[1]] = now - arrivals[action[1]]
        return actions

    metrics = simulate(send, events, mode=mode)
    switch = box["switch"]
    success = len(delivered)
    total_submitted = len(arrivals)
    if success:
        if abs(metrics["rate"] - success / total_submitted) > 1e-12:
            raise AssertionError("观测器与仿真器成功计数不一致")
        if abs(switch.total_cost / success - metrics["cost"]) > 1e-9:
            raise AssertionError("观测器与仿真器费用不一致")
    final_cost = sum(attempts[task_id][-1]["cost"] for task_id in delivered)
    retry_cost = sum(
        attempt["cost"]
        for task_id in delivered
        for attempt in attempts[task_id][:-1]
    )
    failed_cost = sum(
        attempt["cost"]
        for task_id, items in attempts.items()
        if task_id not in delivered
        for attempt in items
    )
    if success:
        if abs(final_cost + retry_cost + failed_cost - switch.total_cost) > 1e-9:
            raise AssertionError("费用分解不守恒")
        average_delay = statistics.mean(latencies.values())
        delay_p95 = sorted(latencies.values())[max(0, int(0.95 * success) - 1)]
    else:
        average_delay = None
        delay_p95 = None
    return {
        "metrics": metrics,
        "quality_p": quality(metrics),
        "observed": {
            "submitted": total_submitted,
            "success": success,
            "avg_delay_success_seconds": average_delay,
            "p95_delay_success_seconds": delay_p95,
            "attempts": sum(len(items) for items in attempts.values()),
            "total_cost": float(switch.total_cost),
            "successful_final_attempt_cost": final_cost,
            "retry_cost": retry_cost,
            "failed_task_cost": failed_cost,
            "per_success": {
                "final_attempt_cost": final_cost / success if success else None,
                "retry_overhead": retry_cost / success if success else None,
                "failed_task_overhead": failed_cost / success if success else None,
                "total_cost": metrics["cost"],
            }
            if success
            else None,
        },
    }


def bundle(name: str, purpose: str, parameters: dict, runs: list[dict]) -> dict:
    return {
        "experiment": name,
        "purpose": purpose,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "code": {
            "student_sha256": file_digest(ROOT / "student.py"),
            "simulator_sha256": file_digest(ROOT / "simulator.py"),
            "experiments_sha256": file_digest(Path(__file__)),
        },
        "adapter": "进程内 reset→新建 Switch，其他事件直接调用 Switch.step；与 worker.py 语义一致。",
        "parameters": parameters,
        "runs": runs,
    }


def run_case(events: list[dict], mode: str, label: dict) -> dict:
    result = observe(events, mode)
    return {"label": label, "mode": mode, "events_sha256": digest(events), **result}


def experiment_arrival() -> dict:
    rates = [1, 2, 3, 4, 5, 6, 8, 10, 12, 14]
    seeds = [2026, 2027, 2028, 2029, 2030]
    runs = []
    for rate in rates:
        for seed in seeds:
            events = controlled_events(seed, 300, float(rate), 8)
            for mode in MAIN_MODES:
                runs.append(run_case(events, mode, {"seed": seed, "arrival_rate": float(rate)}))
        print("fig1 arrival_rate", rate, flush=True)
    return bundle(
        "fig1_arrival_rate",
        "到达率与按时完成率；固定任务序列与允许时长，只缩放到达时间。",
        {
            "nodes": 8, "requests_per_run": 300, "profile": PROFILES,
            "allowed_window_uniform_seconds": [12, 36],
            "arrival_process": "Poisson，rate 为请求/秒",
            "arrival_rates_rps": rates, "seeds": seeds, "modes": MAIN_MODES,
            "controlled_variables": "相同种子的节点配置、能力序列、每任务允许时长；四策略共用同一事件序列。",
        },
        runs,
    )


def experiment_nodes() -> dict:
    node_counts = [8, 16, 24, 32, 40]
    seeds = [2026, 2027, 2028, 2029, 2030]
    runs = []
    for n_nodes in node_counts:
        for seed in seeds:
            events = controlled_events(seed, 300, 8.0, n_nodes)
            for mode in MAIN_MODES:
                runs.append(run_case(events, mode, {"seed": seed, "nodes": n_nodes}))
        print("fig2 nodes", n_nodes, flush=True)
    return bundle(
        "fig2_nodes",
        "节点数与成功任务平均服务时延，同时报告按时完成率。",
        {
            "node_counts": node_counts, "requests_per_run": 300, "arrival_rate_rps": 8.0,
            "profile": PROFILES, "allowed_window_uniform_seconds": [12, 36],
            "seeds": seeds, "modes": MAIN_MODES,
            "controlled_variables": "每次增加一整组相同构成的快/慢节点对，保持各能力节点比例与业务序列不变。",
        },
        runs,
    )


def experiment_failures() -> dict:
    fractions = [0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75]
    seeds = [2026, 2027, 2028, 2029, 2030]
    runs = []
    for fraction in fractions:
        for seed in seeds:
            events, offline = failure_events(seed, fraction)
            for mode in MAIN_MODES:
                row = run_case(
                    events, mode,
                    {"seed": seed, "offline_fraction": fraction, "offline_nodes": offline},
                )
                runs.append(row)
        print("fig3 offline_fraction", fraction, flush=True)
    return bundle(
        "fig3_failures",
        "故障节点比例与按时完成率；固定业务请求、节点配置与故障时刻。",
        {
            "nodes": 16, "requests_per_run": 300, "arrival_rate_rps": 8.0,
            "profile": PROFILES, "allowed_window_uniform_seconds": [12, 36],
            "fault_time_seconds": 15.0, "offline_fractions": fractions,
            "seeds": seeds, "modes": MAIN_MODES,
            "fault_model": "同一时刻从16个节点中随机选 round(fraction×16) 个下线，不恢复；四策略共用同一组下线节点。",
        },
        runs,
    )


def experiment_official() -> dict:
    groups = [1, 2, 3, 4, 5, 6, 7, 8]
    seeds = [42, 43, 44, 45, 46]
    runs = []
    for group in groups:
        for seed in seeds:
            events = scenario(group, seed)
            for mode in OFFICIAL_MODES:
                runs.append(run_case(events, mode, {"seed": seed, "group": group}))
        print("official H", group, flush=True)
    return bundle(
        "official_benchmark",
        "课程 simulator.scenario 的 H1–H8 基准，补充展示 self-designed 五类策略与原始指标。",
        {
            "groups": groups, "seeds": seeds, "modes": OFFICIAL_MODES,
            "sizes": "使用 simulator.scenario 默认请求数",
            "notes": "仅作本地对照，不代表教师隐藏评测成绩。",
        },
        runs,
    )


def main():
    jobs = [
        ("fig1_arrival_rate.json", experiment_arrival),
        ("fig2_nodes.json", experiment_nodes),
        ("fig3_failures.json", experiment_failures),
        ("official_benchmark.json", experiment_official),
    ]
    only = set(sys.argv[1:])
    for filename, job in jobs:
        if only and filename not in only and job.__name__.replace("experiment_", "") not in only:
            continue
        data = job()
        path = RAW / filename
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print("saved", path.relative_to(ROOT), "runs", len(data["runs"]), flush=True)


if __name__ == "__main__":
    main()
