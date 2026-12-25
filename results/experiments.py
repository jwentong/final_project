"""对照实验：按任务书要求生成四张图（每个主题再分低负载 / 高负载，共八张），
并保存原始数据到 results/figures 与 results/data。

运行：
    python results/experiments.py

图 1  到达率 与 按时完成率（低负载 / 高负载，缩放到达时间，保持各任务允许时长）
图 2  节点数 与 平均服务时延（低负载 / 高负载，同时报告成功率与成功数）
图 3  故障节点比例 与 完成率（低负载 / 高负载，固定业务，改变离线节点数量）
图 4  各策略 单位成功任务成本（低负载 H1 / 高负载 H8）
"""

import heapq
import random
import sys
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from student import Switch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


HERE = Path(__file__).resolve().parent
FIG_DIR = HERE / "figures"
DATA_DIR = HERE / "data"


def make_send():
    box = {"switch": None}

    def send(event):
        if event["type"] == "reset":
            box["switch"] = Switch()
            return []
        if event["type"] == "snapshot":
            return box["switch"].snapshot()
        return box["switch"].step(event)

    return send


def simulate_tracked(send, events, mode="custom"):
    """与 simulator.simulate 同协议，额外记录成功任务的绝对服务时延。"""
    send({"type": "reset"})
    pending, live, running, nodes = [], {}, {}, {}
    completed, submitted = set(), {}
    usage, capacity, load = Counter(), Counter(), Counter()
    cost = latency = rejected = serial = now = 0
    service_latencies = []

    def enqueue(e, priority=1):
        nonlocal serial
        serial += 1
        heapq.heappush(pending, (e["time"], priority, serial, e))

    for e in events:
        enqueue(e)
    while pending:
        time, _, _, e = heapq.heappop(pending)
        kind, key = e["type"], e.get("id")
        if kind == "done" and running.get(key) != (e["agent"], time):
            continue
        if kind == "tick" and key not in live:
            continue
        for node, a in nodes.items():
            capacity[node] += (time - now) * a["capacity"]
            usage[node] += (time - now) * load[node]
        now = time
        if kind == "register":
            a = e["agent"]
            nodes[a["id"]] = a
        elif kind == "offline":
            del nodes[key]
            load[key] = 0
            running = {k: v for k, v in running.items() if v[0] != key}
        elif kind == "request":
            t = e["task"]
            if t["id"] in submitted:
                if send(dict(e, mode=mode)) != []:
                    raise ValueError("重复请求不得再次派发")
                continue
            live[t["id"]] = t
            submitted[t["id"]] = now
            enqueue(dict(type="tick", time=t["deadline"], id=t["id"]), -1)
        cancelling = kind == "cancel" and key in live
        actions = send(dict(e, mode=mode))
        if not isinstance(actions, list):
            raise ValueError("动作必须是列表")
        for action in actions:
            op, k, *args = action
            if k not in live:
                raise ValueError("任务不存在或已经结束")
            if cancelling and k == key and op != "cancelled":
                raise ValueError("取消请求必须返回 cancelled")
            t = live[k]
            if op == "start":
                node, = args
                a = nodes[node]
                if (k in running or load[node] >= a["capacity"] or t["skill"] not in a["skills"]
                        or not completed.issuperset(t["deps"]) or now >= t["deadline"]
                        or t["target"] not in (None, node)):
                    raise ValueError("非法调度")
                finish = now + a["delay"]
                running[k] = (node, finish)
                load[node] += 1
                cost += a["cost"]
                enqueue(dict(type="done", time=finish, id=k, agent=node), 0)
                continue
            if args:
                raise ValueError("终态动作只包含动作名和任务编号")
            if op == "result" and kind == "done" and k == key and now < t["deadline"]:
                completed.add(k)
                latency += (now - submitted[k]) / (t["deadline"] - submitted[k])
                service_latencies.append(now - submitted[k])
            elif op == "reject" and k not in running:
                rejected += 1
            elif not ((op == "expire" and now >= t["deadline"]) or
                      (op == "cancelled" and cancelling and k == key)):
                raise ValueError("非法终态")
            if k in running:
                load[running.pop(k)[0]] -= 1
            del live[k]
        if (kind in ("done", "tick") or cancelling) and key in live:
            raise ValueError("未处理回执、超时或取消")
    n = len(submitted)
    success = len(completed)
    pools = {}
    for e in events:
        if e["type"] == "register":
            a = e["agent"]
            i = a["id"]
            pools.setdefault(a["skills"][0], {})[i] = usage[i] / max(1, capacity[i])
    fairness = []
    for pool in pools.values():
        xs = list(pool.values())
        if sum(xs):
            fairness.append(sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs)))
    return {
        "rate": success / n,
        "latency": (latency + n - success) / n,
        "service_latency": sum(service_latencies) / len(service_latencies) if service_latencies else None,
        "cost": cost / success if success else None,
        "fairness": sum(fairness) / max(1, len(fairness)),
        "blocked": rejected / n,
        "success": success,
        "total": n,
    }


def agent(name, skills, capacity=2, delay=4, cost=5):
    return {"id": name, "skills": skills, "capacity": capacity, "delay": delay, "cost": cost}


def request(tid, skill, deadline, deps=None, target=None):
    return {"id": tid, "skill": skill, "deadline": deadline, "deps": deps or [], "target": target}


def make_events(nodes, requests, offline=None):
    events = [{"type": "register", "time": 0, "agent": a} for a in nodes]
    for arrival, task in requests:
        events.append({"type": "request", "time": arrival, "task": task})
    for nid, when in (offline or []):
        events.append({"type": "offline", "time": when, "id": nid})
    return events


MODES = ("random", "round_robin", "least_load", "custom")
MODE_COLORS = {"random": "#999999", "round_robin": "#5b9bd5",
               "least_load": "#70ad47", "custom": "#c00000"}


def run_modes(events):
    return {mode: simulate_tracked(make_send(), events, mode) for mode in MODES}


def exp1_arrival_rate(load):
    suffix = "low" if load == "low" else "high"
    rates = ([0.5, 0.8, 1.2, 1.6, 2.0, 2.5, 3.0] if load == "low"
             else [3.0, 4.0, 5.0, 6.0, 8.0, 10.0])
    nodes = [agent(f"A{i}", [f"s{i // 2}"]) for i in range(8)]
    rng = random.Random(2024)
    results = {mode: {"x": [], "y": []} for mode in MODES}
    for rate in rates:
        t = 0.0
        requests = []
        for i in range(400):
            t += rng.expovariate(rate)
            skill = f"s{i % 4}"
            requests.append((t, request(f"T{i}", skill, t + 20)))
        metrics = run_modes(make_events(nodes, requests))
        for mode in MODES:
            results[mode]["x"].append(rate)
            results[mode]["y"].append(metrics[mode]["rate"])
    rows = [["arrival_rate", "mode", "on_time_rate"]]
    for mode in MODES:
        for x, y in zip(results[mode]["x"], results[mode]["y"]):
            rows.append([x, mode, y])
    write_csv(f"exp1_arrival_rate_{suffix}.csv", rows)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for mode in MODES:
        ax.plot(results[mode]["x"], results[mode]["y"], marker="o",
                color=MODE_COLORS[mode], label=mode)
    ax.set_xlabel("到达率 (请求/秒)")
    ax.set_ylabel("按时完成率 (%)")
    ax.set_ylim(0, 1.05)
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig1_arrival_rate_{suffix}.png", dpi=150)
    plt.close(fig)


def exp2_node_count(load):
    suffix = "low" if load == "low" else "high"
    arrival = 1.0 if load == "low" else 4.0
    rng = random.Random(2025)
    results = {mode: {"x": [], "y": [], "success_rate": [], "success": []} for mode in MODES}
    for count in [2, 4, 6, 8, 10, 12]:
        nodes = [agent(f"A{i}", ["math"]) for i in range(count)]
        t = 0.0
        requests = []
        for i in range(300):
            t += rng.expovariate(arrival)
            requests.append((t, request(f"T{i}", "math", t + 20)))
        metrics = run_modes(make_events(nodes, requests))
        for mode in MODES:
            results[mode]["x"].append(count)
            results[mode]["y"].append(metrics[mode]["service_latency"])
            results[mode]["success_rate"].append(metrics[mode]["rate"])
            results[mode]["success"].append(metrics[mode]["success"])
    rows = [["node_count", "mode", "service_latency", "success_rate", "success", "total"]]
    for mode in MODES:
        for i, x in enumerate(results[mode]["x"]):
            rows.append([x, mode, results[mode]["y"][i], results[mode]["success_rate"][i],
                         results[mode]["success"][i], 300])
    write_csv(f"exp2_node_count_{suffix}.csv", rows)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for mode in MODES:
        ys = [v if v is not None else 0 for v in results[mode]["y"]]
        ax.plot(results[mode]["x"], ys, marker="o", color=MODE_COLORS[mode], label=mode)
    ax.set_xlabel("节点数 (个)")
    ax.set_ylabel("平均服务时延 (仿真秒)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig2_node_count_{suffix}.png", dpi=150)
    plt.close(fig)


def exp3_fault_ratio(load):
    suffix = "low" if load == "low" else "high"
    arrival = 2.0 if load == "low" else 4.0
    off_counts = [0, 1, 2, 3, 4] if load == "low" else [0, 1, 2, 3, 4, 5, 6, 7, 8]
    rng = random.Random(2026)
    results = {mode: {"x": [], "y": []} for mode in MODES}
    base_nodes = [agent(f"A{i}", ["math"]) for i in range(10)]
    t = 0.0
    requests = []
    for i in range(300):
        t += rng.expovariate(arrival)
        requests.append((t, request(f"T{i}", "math", t + 20)))
    for off_count in off_counts:
        offline = [(f"A{i}", 6.0) for i in range(off_count)]
        metrics = run_modes(make_events(base_nodes, requests, offline))
        for mode in MODES:
            results[mode]["x"].append(off_count / len(base_nodes))
            results[mode]["y"].append(metrics[mode]["rate"])
    rows = [["fault_ratio", "mode", "completion_rate"]]
    for mode in MODES:
        for i, x in enumerate(results[mode]["x"]):
            rows.append([x, mode, results[mode]["y"][i]])
    write_csv(f"exp3_fault_ratio_{suffix}.csv", rows)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for mode in MODES:
        ax.plot([x * 100 for x in results[mode]["x"]], results[mode]["y"],
                marker="o", color=MODE_COLORS[mode], label=mode)
    ax.set_xlabel("故障节点比例 (%)")
    ax.set_ylabel("任务完成率 (%)")
    ax.set_ylim(0, 1.05)
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig3_fault_ratio_{suffix}.png", dpi=150)
    plt.close(fig)


def exp4_unit_cost(load):
    suffix = "low" if load == "low" else "high"
    from simulator import scenario
    if load == "low":
        events = scenario(1, 42, 100)   # H1 常规：10 节点、100 请求
    else:
        events = scenario(8, 42, 600)   # H8 混合：40 节点、600 请求
    metrics = run_modes(events)
    labels = list(MODES)
    values = [metrics[m]["cost"] for m in MODES]
    rows = [["strategy", "unit_cost", "success", "total"]]
    for mode in MODES:
        rows.append([mode, metrics[mode]["cost"], metrics[mode]["success"], metrics[mode]["total"]])
    write_csv(f"exp4_unit_cost_{suffix}.csv", rows)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    bars = ax.bar(labels, [v if v is not None else 0 for v in values],
                  color=[MODE_COLORS[m] for m in MODES])
    for bar, val in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.05,
                f"{val:.2f}" if val is not None else "无可用数据",
                ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("路由策略")
    ax.set_ylabel("单位成功任务成本 (仿真单位)")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig4_unit_cost_{suffix}.png", dpi=150)
    plt.close(fig)


def write_csv(name, rows):
    path = DATA_DIR / name
    with path.open("w", encoding="utf-8", newline="") as fh:
        for row in rows:
            fh.write(",".join(str(x) for x in row) + "\n")
    print(f"保存 {path.relative_to(HERE.parent)}")


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for load in ("low", "high"):
        exp1_arrival_rate(load)
        exp2_node_count(load)
        exp3_fault_ratio(load)
        exp4_unit_cost(load)
    print("完成：八张图（四主题 × 低/高负载）已保存到 results/figures/，原始数据已保存到 results/data/")


if __name__ == "__main__":
    main()
