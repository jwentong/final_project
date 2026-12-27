# -*- coding: utf-8 -*-
"""AgentSwitch 可复现实验：通过真实 worker 通道运行最终 student.py。

仅用 Python 3.12 标准库与教师仓库原有模拟器。每次实验点创建独立子进程和新
Switch；除随机种子的自然波动外，只改变各图指定的自变量。输出原值到 results/data。
绘图由 results/plot_results.py 从已保存的原始 CSV 完成，可单独重画。

运行（项目根目录）：python results/experiment.py
"""
import copy
import csv
import hashlib
import json
import math
import platform
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel import Channel                      # noqa: E402  教师原始通道
from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import scenario, simulate          # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

MODES = ("random", "round_robin", "least_load", "custom")
SEED = 42
BASE_FIELDS = ("rate", "latency", "cost", "fairness", "blocked", "throughput", "utilization")


class RecordingChannel:
    """不改变协议：转调教师 Channel，同时记录 request 到达和真实 result 交付时刻。"""

    def __init__(self):
        self.channel = Channel()
        self.arrivals = {}
        self.deliveries = {}

    def __call__(self, event):
        actions = self.channel(event)
        if event["type"] == "request":
            self.arrivals[event["task"]["id"]] = event["time"]
        if isinstance(actions, list):
            for action in actions:
                if action and action[0] == "result":
                    tid = action[1]
                    if tid in self.deliveries:
                        raise AssertionError(f"重复交付 {tid}")
                    if tid not in self.arrivals:
                        raise AssertionError(f"交付未知任务 {tid}")
                    self.deliveries[tid] = event["time"]
        return actions

    def close(self):
        self.channel.close()


def perf_score(m):
    """按公开公式由实测指标计算综合P，不替代模拟器原值。

    2026-12-25上游更新后的单组隐藏分为1.5+1.5P+0.75Q；Q取决于同组教师三基准
    均值B，是相对量，不能由单个运行行伪造。本脚本原始CSV只保存可独立核验的P。
    """
    R, L, C, J = m["rate"], m["latency"], m["cost"], m["fairness"]
    if not C or R <= 0:
        return None, None
    p = 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)
    return p


def run_case(events, mode):
    """通过独立进程运行一个场景；返回原指标与由实际事件计算的派生量。"""
    probe = RecordingChannel()
    begin = time.perf_counter()
    try:
        m = simulate(probe, events, mode, False)
    finally:
        probe.close()
    elapsed = time.perf_counter() - begin
    n = sum(1 for e in events if e["type"] == "request")
    latencies = [probe.deliveries[tid] - t0 for tid, t0 in probe.arrivals.items()
                 if tid in probe.deliveries]
    successes = len(probe.deliveries)
    if successes != round(m["rate"] * n):
        raise AssertionError("结果动作计数与 simulator.rate 不一致")
    p = perf_score(m)
    row = {k: m[k] for k in BASE_FIELDS}
    row.update({"mode": mode, "requests": n, "successes": successes,
                "service_latency_mean_s": (sum(latencies) / len(latencies)) if latencies else None,
                "p_score": p, "wall_seconds": elapsed})
    return row


def write_csv(name, rows):
    path = DATA / name
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if row.get(k) is None else row[k]) for k in fields})
    print(f"保存 {path.relative_to(ROOT)}  {len(rows)} 行")
    return path


def progress(tag, rows=None):
    if rows is not None:
        detail = "  ".join(
            f"{r['mode']}:R={r['rate']:.3f},L={r['latency']:.3f},C={r['cost']:.3f},J={r['fairness']:.3f}"
            for r in rows)
        print(f"{tag}  {detail}", flush=True)
    else:
        print(tag, flush=True)


# ---------------------------------------------------------------- 图1 到达率
def experiment_arrival_rate():
    """H1 固定业务与种子，仅把所有请求到达时刻除以因子，期限随之平移。"""
    base = scenario(1, SEED, 400)
    req0 = [e for e in base if e["type"] == "request"]
    base_rate = (len(req0) - 1) / (req0[-1]["time"] - req0[0]["time"])
    rows = []
    for factor in (1, 2, 4, 6, 8, 12, 16, 24, 32, 40, 48):
        events = []
        for e in base:
            e = copy.deepcopy(e)
            if e["type"] == "request":
                old_t = e["time"]
                window = e["task"]["deadline"] - old_t
                new_t = old_t / factor
                e["time"] = new_t
                e["task"]["deadline"] = new_t + window
            events.append(e)
        for mode in MODES:
            row = run_case(events, mode)
            row.update({"factor": factor, "observed_arrival_rate": base_rate * factor,
                        "nominal_rate_count_over_40_times_factor": 0.25 * factor,
                        "seed": SEED, "scenario": "H1_scaled_arrivals"})
            rows.append(row)
            progress(f"图1 factor={factor} {mode}", [row])
    return rows


# -------------------------------------------------------------- 图2 节点数量
def node_count_workload():
    """固定600个请求：5种能力均匀选择、到达率参数2.4、允许窗口25～60秒。"""
    rng = random.Random(42)
    skills = [f"s{i}" for i in range(5)]
    arrivals = []
    t = 0.0
    for i in range(600):
        t += rng.expovariate(2.4)
        arrivals.append((f"T{i}", rng.choice(skills), t, rng.randint(25, 60)))
    return skills, arrivals


def experiment_node_count():
    """同构节点均支持五种能力，容量2、时延5秒、单次费用4；只增删节点数。"""
    skills, arrivals = node_count_workload()
    rows = []
    for n_nodes in (2, 3, 4, 5, 6, 8, 10, 12, 16):
        events = [register(agent(f"A{i:02}", list(skills), capacity=2, delay=5, cost=4))
                  for i in range(n_nodes)]
        events += [request(task(tid, skill, t + window), t)
                   for tid, skill, t, window in arrivals]
        for mode in MODES:
            row = run_case(events, mode)
            row.update({"node_count": n_nodes, "node_capacity": 2, "node_delay_s": 5,
                        "node_cost": 4, "node_skills": 5, "seed": 42})
            rows.append(row)
            progress(f"图2 nodes={n_nodes} {mode}", [row])
    return rows


# ------------------------------------------------------------ 图3 故障比例
def experiment_fault_fraction():
    """H6基础业务固定，到达时间压缩4倍以形成压力；t=15s令k个节点永久离线。"""
    base = scenario(6, SEED, 500)
    initial = [copy.deepcopy(e) for e in base if e["type"] == "register" and e["time"] == 0]
    requests = []
    for e in base:
        if e["type"] != "request":
            continue
        e = copy.deepcopy(e)
        window = e["task"]["deadline"] - e["time"]
        e["time"] /= 4
        e["task"]["deadline"] = e["time"] + window
        requests.append(e)
    node_ids = [e["agent"]["id"] for e in initial]
    victim_order = random.Random(7).sample(node_ids, len(node_ids))
    n_requests = len(requests)
    offered_rate = (n_requests - 1) / (requests[-1]["time"] - requests[0]["time"])
    rows = []
    for k in (0, 2, 4, 6, 8, 10, 12, 14, 16):
        victims = sorted(victim_order[:k])
        events = copy.deepcopy(initial) + copy.deepcopy(requests)
        events += [event("offline", 15, id=nid) for nid in victims]
        for mode in MODES:
            row = run_case(events, mode)
            row.update({"offline_nodes": k, "registered_nodes": len(node_ids),
                        "fault_fraction_pct": 100 * k / len(node_ids),
                        "fault_time_s": 15, "recovery": "none_in_controlled_curve",
                        "offered_rate_after_scaling": offered_rate, "seed": SEED})
            rows.append(row)
            progress(f"图3 offline={k} {mode}", [row])
    return rows


# ---------------------------------------------------- 图4 策略单位成功成本
def experiment_strategy_cost():
    """完整 H8 混合业务，40节点、600请求，seed=42；原样调用教师 scenario。"""
    events = scenario(8, SEED, 600)
    rows = []
    for mode in MODES:
        row = run_case(events, mode)
        row.update({"scenario": "H8_mixed", "seed": SEED, "nodes": 40, "requests_planned": 600})
        rows.append(row)
        progress(f"图4 {mode}", [row])
    return rows


def supplementary_official_groups():
    """附加稳健性核对：教师 simulator 基础 H1～H8，原样参数，各四策略。"""
    rows = []
    groups = [100, 2000, 400, 400, 500, 300, 400, 600]
    for group, size in enumerate(groups, 1):
        events = scenario(group, SEED, size)
        for mode in MODES:
            row = run_case(events, mode)
            row.update({"group": f"H{group}", "scenario": f"official_H{group}", "seed": SEED,
                        "nodes_requested": None})
            rows.append(row)
            progress(f"附加 H{group} {mode}", [row])
    return rows


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)
    meta = {
        "project": "AgentSwitch 现代交换原理期末项目",
        "source_repo": "https://github.com/jwentong/final_project",
        "source_commit": "b964412d704f3006ff755891a1d1357612984986",
        "upstream_latest_rules_commit": "ac5dcc5a26d82cb04527b0a57a2c12fee026396c",
        "student_sha256": hashlib.sha256((ROOT / "student.py").read_bytes()).hexdigest(),
        "python": platform.python_version(), "platform": platform.platform(),
        "started_utc": started.isoformat(), "seed": SEED, "modes": list(MODES),
        "measurement": ("每次实验点独立启动 Channel→worker.py→student.Switch；rate、latency、cost、"
                        "fairness、blocked、throughput、utilization 为教师 simulator.simulate 原始返回值；"
                        "service_latency_mean_s 由实际 result 动作时刻减实际 request 到达时刻对成功任务取均值；"
                        "P由公开公式计算；相对性能Q需同组教师三基线的P均值B，不在单行原始CSV中虚构隐藏分。cost 无成功时为 null，CSV 留空，图上标无可用数据。"),
        "experiments": {
            "arrival_rate": "H1(seed42,size400)原事件；仅将request.time除以factor，deadline-newtime保持原允许时长；节点注册不变。列observed_arrival_rate=(n-1)/(last-first)×factor。",
            "node_count": "固定600请求与种子42的到达样本；节点均支持s0..s4，容量2、时延5s、成本4；只改变节点数。",
            "fault_fraction": "H6(seed42,size500)的初始20节点与500请求；请求时刻除以4，窗口不变；t=15s按固定随机顺序(seed7)令前k个节点永久离线；本图不注入恢复。",
            "strategy_cost": "教师scenario(8,42,600)原样；不改变事件、节点或成本。",
            "official_groups": "教师scenario(g,42,默认规模) g=1..8原样；仅作补充正确性/性能核对，不替代四张主图。上游2026-12-25更新相对计分规则，P定义未变。"
        },
        "notes": ["实验脚本不写回教师原始文件；所有结果由最终 student.py 实际运行生成。",
                  "有限样本的到达率与指标会随种子波动；本表固定seed42，不对隐藏私有场景作任何推断。"]
    }
    print("Python", platform.python_version(), "student sha256", meta["student_sha256"], flush=True)
    outputs = {}
    for name, fn in (("arrival_rate_raw.csv", experiment_arrival_rate),
                     ("node_count_raw.csv", experiment_node_count),
                     ("fault_fraction_raw.csv", experiment_fault_fraction),
                     ("strategy_cost_raw.csv", experiment_strategy_cost),
                     ("official_groups_raw.csv", supplementary_official_groups)):
        rows = fn()
        write_csv(name, rows)
        outputs[name] = len(rows)
    meta["finished_utc"] = datetime.now(timezone.utc).isoformat()
    meta["elapsed_seconds"] = (datetime.now(timezone.utc) - started).total_seconds()
    meta["row_counts"] = outputs
    (DATA / "experiment_metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(f"完成，共 {sum(outputs.values())} 次独立仿真，用时 {meta['elapsed_seconds']:.1f}s。", flush=True)


if __name__ == "__main__":
    main()
