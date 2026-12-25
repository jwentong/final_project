"""对照实验：四种策略在同一业务输入下的比较，生成任务书要求的数据。

运行（在项目根目录）：
    python results/run_experiments.py            # 全部实验，写入 results/data/
    python results/run_experiments.py --exp 4    # 只运行第 4 个实验
随后：
    python results/plot_figures.py               # 生成 results/figures/ 下的四张图

实验设计与任务书一致：
  1. 到达率 - 按时完成率：固定业务与随机种子，把到达时间按比例缩放，截止时间随之平移，
     保持每个任务的允许时长不变。
  2. 节点数 - 平均服务时延：固定业务请求，改变节点数量；平均服务时延 = 成功任务的
     交付时刻减到达时刻的均值（秒），同时记录成功率。
  3. 故障节点比例 - 完成率：固定业务请求，在第 FAULT_AT 秒让指定数量的节点下线并保持离线。
  4. 策略 - 单位成功成本：8 类默认场景 × SEEDS，总派发费用 / 按时成功数。
随机种子、参数与原始数据都保存在 results/data/，图由 plot_figures.py 读取这些文件绘制。
"""
import argparse
import csv
import json
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from public_cases import agent, event                    # noqa: E402
from simulator import scenario, simulate                 # noqa: E402
from student import Switch                               # noqa: E402
from evaluate import score                               # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
STRATEGIES = ("random", "round_robin", "least_load", "custom")
SEEDS = (42, 43, 44, 45, 46)
SCALES = (0.5, 1, 2, 4, 8, 16)
NODE_COUNTS = (2, 4, 6, 10, 14, 20)
FAULT_COUNTS = (0, 2, 4, 6, 8)
FAULT_AT = 30


def measure(events, mode):
    """运行一次仿真，额外统计未归一化的平均服务时延（秒）。"""
    submitted, raw_latency = {}, []
    state = {}

    def send(e):
        if e["type"] == "reset":
            state["sw"] = Switch()
            return []
        if e["type"] == "request" and e["task"]["id"] not in submitted:
            submitted[e["task"]["id"]] = e["time"]
        actions = state["sw"].step(e)
        if e["type"] == "done" and ["result", e["id"]] in actions:
            raw_latency.append(e["time"] - submitted[e["id"]])
        return actions

    m = simulate(send, events, mode)
    p, s = score(m)
    m = dict(m, P=p, group_score=s, raw_latency=sum(raw_latency) / len(raw_latency) if raw_latency else None,
             cost_total=m["cost"] * m["rate"] * len(submitted) if m["cost"] is not None else 0.0)
    return m


def scale_arrivals(events, factor):
    """到达时间除以 factor（到达率乘以 factor），截止时间平移同样的量，允许时长不变。"""
    out = []
    for e in events:
        if e["type"] != "request":
            out.append(e)
            continue
        t = e["time"] / factor
        task = dict(e["task"], deadline=t + (e["task"]["deadline"] - e["time"]))
        out.append(dict(e, time=t, task=task))
    return out


def business(seed, total):
    """H1 的业务请求（10 个节点对应的能力集合）。"""
    return scenario(1, seed, total)


def nodes_for(count, seed=7):
    """按课程生成规则构造 count 个节点：能力循环分配，容量 1–4，时延 1–12，费用 1–10。"""
    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(5)]
    return [agent(f"A{i}", [skills[i % len(skills)]], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
            for i in range(count)]


def experiment1():
    rows = []
    for factor in SCALES:
        for mode in STRATEGIES:
            for seed in SEEDS:
                events = scale_arrivals(business(seed, 200), factor)
                m = measure(events, mode)
                arrivals = [e["time"] for e in events if e["type"] == "request"]
                # 从仿真时刻 0 量到该种子的最后一次到达，不能复用其他种子的跨度。
                rate = len(arrivals) / max(arrivals)
                rows.append(dict(scale=factor, arrival_rate=rate, mode=mode, seed=seed,
                                 **{k: m[k] for k in ("rate", "latency", "cost", "fairness", "P")}))
    return rows, ("scale", "arrival_rate", "mode", "seed", "rate", "latency", "cost", "fairness", "P")


def experiment2():
    rows = []
    for count in NODE_COUNTS:
        registers = [event("register", 0, agent=a) for a in nodes_for(count)]
        for mode in STRATEGIES:
            for seed in SEEDS:
                events = registers + [e for e in business(seed, 200) if e["type"] == "request"]
                m = measure(events, mode)
                rows.append(dict(nodes=count, mode=mode, seed=seed, raw_latency=m["raw_latency"],
                                 **{k: m[k] for k in ("rate", "latency", "cost", "fairness", "P")}))
    return rows, ("nodes", "mode", "seed", "raw_latency", "rate", "latency", "cost", "fairness", "P")


def experiment3():
    rows = []
    base_nodes = sorted(a["id"] for a in nodes_for(10))
    for k in FAULT_COUNTS:
        faults = [event("offline", FAULT_AT, id=nid) for nid in base_nodes[:k]]
        for mode in STRATEGIES:
            for seed in SEEDS:
                events = [e for e in business(seed, 200) if e["type"] == "register"] + \
                    [e for e in business(seed, 200) if e["type"] == "request"] + faults
                events.sort(key=lambda e: e["time"])      # 同一时刻保持注册在前
                m = measure(events, mode)
                rows.append(dict(failed=k, ratio=k / 10, fault_at=FAULT_AT, mode=mode, seed=seed,
                                 **{k: m[k] for k in ("rate", "latency", "cost", "fairness", "P")}))
    return rows, ("failed", "ratio", "fault_at", "mode", "seed", "rate", "latency", "cost", "fairness", "P")


def experiment4():
    rows = []
    for group in range(1, 9):
        for mode in STRATEGIES:
            for seed in SEEDS:
                m = measure(scenario(group, seed), mode)
                rows.append(dict(group=group, mode=mode, seed=seed,
                                 **{k: m[k] for k in ("rate", "latency", "cost", "fairness", "P", "group_score",
                                                     "cost_total", "blocked", "throughput", "utilization")}))
    return rows, ("group", "mode", "seed", "rate", "latency", "cost", "fairness", "P", "group_score",
                  "cost_total", "blocked", "throughput", "utilization")


def write_csv(name, rows, columns):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", type=int, choices=range(1, 5))
    args = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    params = dict(seeds=SEEDS, strategies=STRATEGIES, scales=SCALES, node_counts=NODE_COUNTS,
                  fault_counts=FAULT_COUNTS, fault_at=FAULT_AT, business="scenario(1, seed, 200)",
                  python=sys.version.split()[0])
    with open(os.path.join(DATA, "params.json"), "w", encoding="utf-8") as f:
        json.dump(params, f, ensure_ascii=False, indent=1)
    for i, fn in enumerate((experiment1, experiment2, experiment3, experiment4), 1):
        if args.exp and args.exp != i:
            continue
        start = time.perf_counter()
        rows, columns = fn()
        path = write_csv(f"exp{i}.csv", rows, columns)
        print(f"实验 {i}: {len(rows)} 行 -> {path} ({time.perf_counter() - start:.1f}s)")


if __name__ == "__main__":
    main()
