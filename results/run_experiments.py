"""四组对照实验数据生成：到达率、节点数、故障率、单位成功成本。仅标准库。"""

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from channel import Channel  # noqa: E402
from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import scenario, simulate  # noqa: E402

MODES = ["random", "round_robin", "least_load", "custom"]
OUT = Path(__file__).resolve().parent


def run(events, mode):
    ch = Channel()
    try:
        return simulate(ch, events, mode)
    finally:
        ch.close()


def run_traced(events, mode):
    ch = Channel()
    arrivals, finished = {}, {}

    def send(e):
        actions = ch(e)
        if e["type"] == "request":
            arrivals[e["task"]["id"]] = e["time"]
        for action in actions:
            if action[0] == "result":
                finished[action[1]] = e["time"]
        return actions

    try:
        metrics = simulate(send, events, mode)
    finally:
        ch.close()
    lat = [finished[t] - arrivals[t] for t in finished if t in arrivals]
    return metrics, (sum(lat) / len(lat) if lat else None)


def make_nodes(count):
    rng = random.Random(7)
    skills = ["s0", "s1", "s2"]
    return [agent(f"A{i}", [skills[i % 3]], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
            for i in range(count)]


def make_requests(count, seed, rate=5.0):
    rng = random.Random(seed)
    out, t = [], 0.0
    for i in range(count):
        t += rng.expovariate(rate)
        out.append((f"T{i}", rng.choice(["s0", "s1", "s2"]), int(t), rng.randint(12, 60)))
    return out


def main():
    nodes24 = make_nodes(24)
    reqs = make_requests(150, seed=11)
    data = {}

    # 实验 1：到达率（请求时间等比缩放，允许时长不变）与按时完成率
    base = [(tid, skill, arrive, dur) for tid, skill, arrive, dur in reqs]
    exp1 = []
    for factor in (4, 2, 1, 0.5):
        scaled_t = 0
        events = [register(a) for a in nodes24[:10]]
        for tid, skill, arrive, dur in base:
            t = int(arrive / factor)
            events.append(request(task(tid, skill, t + dur), t))
            scaled_t = max(scaled_t, t)
        row = {"factor": factor, "arrival_rate": round(len(base) / scaled_t, 4)}
        for m in MODES:
            row[m] = round(run(events, m)["rate"], 4)
        exp1.append(row)
    data["exp1_arrival_rate"] = exp1

    # 实验 2：节点数量与平均服务时延、成功率
    exp2 = []
    for count in (3, 6, 12, 24):
        events = [register(a) for a in nodes24[:count]]
        for tid, skill, arrive, dur in reqs:
            events.append(request(task(tid, skill, arrive + dur), arrive))
        row = {"nodes": count}
        for m in MODES:
            metrics, lat = run_traced(events, m)
            row[m] = {"latency": round(lat, 3) if lat is not None else None, "rate": round(metrics["rate"], 4)}
        exp2.append(row)
    data["exp2_node_count"] = exp2

    # 实验 3：故障比例与完成率
    exp3 = []
    for frac in (0.0, 0.15, 0.3, 0.45, 0.6):
        rng = random.Random(5)
        events = [register(a) for a in nodes24[:10]]
        for a in rng.sample(nodes24[:10], int(10 * frac)):
            events.append(event("offline", 0, id=a["id"]))
        for tid, skill, arrive, dur in reqs:
            events.append(request(task(tid, skill, arrive + dur), arrive))
        row = {"offline_ratio": frac}
        for m in MODES:
            row[m] = round(run(events, m)["rate"], 4)
        exp3.append(row)
    data["exp3_offline"] = exp3

    # 实验 4：各策略单位成功任务成本
    events4 = scenario(8, 42, 200)
    exp4 = {}
    for m in MODES:
        cost = run(events4, m)["cost"]
        exp4[m] = round(cost, 3) if cost is not None else None
    data["exp4_cost"] = exp4

    (OUT / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
