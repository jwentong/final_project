"""贴近隐藏评测的稳健性探针。

SCORING.md 说明隐藏场景包含“快而贵、慢而便宜”的同能力节点，且部分任务截止更紧。
本脚本按此规律生成场景（成本与延迟负相关、截止更紧），比较多种 custom 策略。
"""

import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from simulator import simulate
from student import Switch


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


def hidden_scenario(group, seed):
    rng = random.Random(seed)
    count = [10, 100, 20, 20, 30, 20, 30, 40][group - 1]
    total = [100, 2000, 400, 400, 500, 300, 400, 600][group - 1]
    skills = [f"s{i}" for i in range(count // 5 + 3)]
    nodes = []
    for i in range(count):
        delay = rng.randint(1, 12)
        # 快而贵、慢而便宜：成本与延迟负相关。
        cost = max(1, min(10, 12 - delay + rng.randint(-1, 1)))
        nodes.append({
            "id": f"A{i}",
            "skills": [skills[i % len(skills)]],
            "capacity": rng.randint(1, 4),
            "delay": delay,
            "cost": cost,
        })
    events = [{"type": "register", "time": 0, "agent": a} for a in nodes]
    time = 0
    for i in range(total):
        if group in (3, 8):
            time = (i // 40) * 15
        else:
            time += int(rng.expovariate(count / (5 if group in (4, 5) else 40)))
        skill = skills[0] if group == 4 and rng.random() < 0.8 else rng.choice(skills)
        deps = []
        if group in (7, 8) and i % 4:
            deps = [f"T{i-1}", f"T{i-2}"] if i % 4 == 3 else [f"T{i-i%4}"]
        slack = rng.randint(4, 30)  # 截止更紧
        events.append({
            "type": "request",
            "time": time,
            "task": {"id": f"T{i}", "skill": skill, "deadline": time + slack,
                     "deps": deps, "target": None},
        })
    if group in (6, 8):
        for a in rng.sample(nodes, count // 4):
            when = rng.randint(1, max(1, time))
            events.append({"type": "offline", "time": when, "id": a["id"]})
            events.append({"type": "register", "time": when + 20, "agent": a})
    return events


def score_p(metrics):
    r = metrics["rate"]
    cost_term = min(1.0, 4.0 / metrics["cost"]) if metrics["cost"] else 1.0
    return (0.40 * r + 0.25 * (1.0 - metrics["latency"])
            + r * (0.20 * cost_term + 0.15 * metrics["fairness"]))


def main():
    policies = os.environ.get("PROBE_POLICIES", "util,utilw0.05,utilw0.2,cost,w0.4").split(",")
    groups = range(1, 9)
    seeds = range(1, 11)
    print("hidden-like scenario probe")
    for policy in policies:
        os.environ["SWITCH_POLICY"] = policy
        total_p = 0.0
        total_rate = 0.0
        total_fair = 0.0
        total_cost = 0.0
        n = 0
        for g in groups:
            for seed in seeds:
                metrics = simulate(make_send(), hidden_scenario(g, seed), "custom")
                total_p += score_p(metrics)
                total_rate += metrics["rate"]
                total_fair += metrics["fairness"]
                total_cost += metrics["cost"] or 0.0
                n += 1
        print(f"{policy:<10} P={total_p/n:.4f} rate={total_rate/n:.4f} "
              f"fair={total_fair/n:.4f} cost={total_cost/n:.3f}")


if __name__ == "__main__":
    main()
