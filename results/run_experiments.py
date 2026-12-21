"""T11 四组对照实验：调用教师 simulator.simulate 生成原始数据。

用法（在项目根目录）：
    python results/run_experiments.py            # 运行全部四组实验，写 results/raw/exp*.json
    python results/run_experiments.py --quick    # 只用 1 个种子，用于冒烟测试

四组实验（对应任务书报告要求的四张图）：
  exp1 到达率（请求/秒）→ 按时完成率（%）：缩放 scenario(1) 的到达时间，deadline 随之平移，保持允许时长
  exp2 节点数（个）→ 平均服务时延（秒）与成功率（%）：固定业务请求，改变节点数量
  exp3 故障节点比例（%）→ 完成率（%）：固定业务请求，改变下线节点数量并记录故障时刻
  exp4 策略名称 → 单位成功任务成本：8 类场景 × 多种子的总派发费用 / 按时成功数
每个实验点固定业务输入与随机种子，分别运行 static、random、round_robin、least_load 与 custom（参考）。
"""

import argparse
import json
import math
import platform
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task
from simulator import scenario, simulate
from student import Switch

STRATEGIES = ("static", "random", "round_robin", "least_load", "custom")
RAW_DIR = ROOT / "results" / "raw"


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"],
                                       cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def run_point(events, mode):
    """用教师仿真器驱动一个新的 Switch，同时记录仿真器未直接输出的指标。"""
    sw = Switch()
    rec = {"requests": 0, "starts": 0, "cost": 0.0, "results": 0, "ontime": 0, "delay_sum": 0.0,
           "expired": 0, "rejected": 0, "cancelled": 0}
    arrivals, deadlines, node_cost = {}, {}, {}

    def send(e):
        if e["type"] == "reset":
            sw.__init__()
            return []
        kind = e["type"]
        if kind == "register":
            node_cost[e["agent"]["id"]] = e["agent"]["cost"]
        elif kind == "request":
            t = e["task"]
            if t["id"] not in arrivals:
                arrivals[t["id"]] = e["time"]
                deadlines[t["id"]] = t["deadline"]
                rec["requests"] += 1
        actions = sw.step(e)
        for a in actions:
            op = a[0]
            if op == "start":
                rec["starts"] += 1
                rec["cost"] += node_cost.get(a[2], 0)
            elif op == "result":
                rec["results"] += 1
                tid = a[1]
                if e["time"] < deadlines.get(tid, -math.inf):
                    rec["ontime"] += 1
                    rec["delay_sum"] += e["time"] - arrivals.get(tid, e["time"])
            if op == "expire":
                rec["expired"] += 1
            elif op == "reject":
                rec["rejected"] += 1
            elif op == "cancelled":
                rec["cancelled"] += 1
        return actions

    m = simulate(send, [dict(e) for e in events], mode)
    n, ok = rec["requests"], rec["ontime"]
    return {
        "on_time_rate": round(ok / n, 6) if n else None,
        "success_rate": round(rec["results"] / n, 6) if n else None,
        "avg_service_delay": round(rec["delay_sum"] / ok, 4) if ok else None,
        "cost_per_success": round(rec["cost"] / ok, 4) if ok else None,
        "total_cost": round(rec["cost"], 4),
        "dispatches": rec["starts"],
        "expired": rec["expired"],
        "rejected": rec["rejected"],
        "cancelled": rec["cancelled"],
        "normalized_latency": round(m["latency"], 6),
        "fairness": round(m["fairness"], 6),
        "throughput": round(m["throughput"], 6),
        "utilization": round(m["utilization"], 6),
    }


def mean_of(runs, key):
    vals = [r[key] for r in runs if r.get(key) is not None]
    return round(sum(vals) / len(vals), 6) if vals else None


def summarize(runs):
    out = {}
    for mode in STRATEGIES:
        rows = [r for r in runs if r["strategy"] == mode]
        if not rows:
            continue
        out[mode] = {k: mean_of(rows, k) for k in
                     ("on_time_rate", "success_rate", "avg_service_delay", "cost_per_success",
                      "normalized_latency", "fairness", "utilization", "total_cost", "dispatches")}
        out[mode]["n"] = len(rows)
    return out


def make_nodes(seed, count, skills):
    """同一 seed 下前 k 个节点参数与节点总数无关，便于控制变量。"""
    rng = random.Random(seed * 1000 + 7)
    nodes = []
    for i in range(count):
        nodes.append({
            "id": f"N{i:02d}",
            "skills": [skills[i % len(skills)]],
            "capacity": rng.randint(1, 4),
            "delay": rng.randint(1, 12),
            "cost": rng.randint(1, 10),
        })
    return nodes


def make_workload(seed, n_requests, rate, skills, allowed=(12, 60)):
    rng = random.Random(seed * 7919 + 13)
    now = 0.0
    tasks = []
    for i in range(n_requests):
        now += rng.expovariate(rate)
        tasks.append({
            "id": f"T{i}", "skill": skills[rng.randrange(len(skills))],
            "arrival": round(now, 3), "deadline": round(now + rng.randint(*allowed), 3),
            "deps": [], "target": None,
        })
    return tasks


def build_events(nodes, tasks, extra=()):
    events = [register(agent(n["id"], n["skills"], n["capacity"], n["delay"], n["cost"]), 0)
              for n in nodes]
    events.extend(extra)
    for t in tasks:
        events.append(request(task(t["id"], t["skill"], t["deadline"], t.get("deps", []),
                                   t.get("target")), t["arrival"]))
    return events


def meta(seeds, description, params):
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "git_commit": git_commit(),
        "seeds": seeds,
        "strategies": list(STRATEGIES),
        "description": description,
        "params": params,
    }


# ---------------- 实验 1：到达率 → 按时完成率 ----------------

def experiment_arrival(seeds):
    rates = [0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0]
    points = []
    for target_rate in rates:
        runs = []
        realized = []
        for seed in seeds:
            base = scenario(1, seed, 100)  # 10 节点、100 请求的常规场景
            nodes = [{"id": e["agent"]["id"], "skills": e["agent"]["skills"],
                      "capacity": e["agent"]["capacity"], "delay": e["agent"]["delay"],
                      "cost": e["agent"]["cost"]}
                     for e in base if e["type"] == "register"]
            reqs = [e for e in base if e["type"] == "request"]
            first, last = reqs[0]["time"], reqs[-1]["time"]
            base_rate = (len(reqs) - 1) / (last - first) if last > first else 1.0
            factor = base_rate / target_rate
            tasks = []
            for e in reqs:
                arrival = round(e["time"] * factor, 3)
                allowed = e["task"]["deadline"] - e["time"]
                tasks.append({"id": e["task"]["id"], "skill": e["task"]["skill"],
                              "arrival": arrival, "deadline": round(arrival + allowed, 3),
                              "deps": [], "target": None})
            realized.append((len(tasks) - 1) / (tasks[-1]["arrival"] - tasks[0]["arrival"]))
            events = build_events(nodes, tasks)
            for mode in STRATEGIES:
                row = run_point(events, mode)
                row.update({"seed": seed, "strategy": mode, "requests": len(tasks)})
                runs.append(row)
        points.append({"target_rate": target_rate,
                       "realized_rate": round(sum(realized) / len(realized), 4),
                       "runs": runs, "summary": summarize(runs)})
        best = points[-1]["summary"]["custom"]
        print(f"[exp1] target={target_rate:.2f} realized={points[-1]['realized_rate']:.3f} "
              f"custom rate={best['on_time_rate']}", flush=True)
    return {"meta": meta(seeds, "到达率 → 按时完成率；scenario(1, seed, 100) 缩放到达时间，"
                                "deadline 平移保持允许时长", {"rates": rates, "requests": 100,
                                                             "nodes": 10, "group": 1}),
            "points": points}


# ---------------- 实验 2：节点数 → 平均服务时延 ----------------

def experiment_nodes(seeds):
    counts = [2, 4, 8, 12, 20, 30, 40]
    skills = ["s0", "s1", "s2"]
    points = []
    for count in counts:
        runs = []
        for seed in seeds:
            tasks = make_workload(seed, 300, 1.5, skills)
            nodes = make_nodes(seed, count, skills)
            events = build_events(nodes, tasks)
            for mode in STRATEGIES:
                row = run_point(events, mode)
                row.update({"seed": seed, "strategy": mode, "requests": len(tasks), "nodes": count})
                runs.append(row)
        points.append({"node_count": count, "runs": runs, "summary": summarize(runs)})
        c = points[-1]["summary"]["custom"]
        print(f"[exp2] nodes={count:2d} custom delay={c['avg_service_delay']} "
              f"success={c['success_rate']}", flush=True)
    return {"meta": meta(seeds, "节点数 → 平均服务时延与成功率；固定 300 请求、到达率 1.5 请求/秒、"
                                "3 种技能、允许时长 12–60 秒", {"node_counts": counts, "requests": 300,
                                                            "rate": 1.5, "skills": skills}),
            "points": points}


# ---------------- 实验 3：故障节点比例 → 完成率 ----------------

def experiment_failure(seeds):
    ratios = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    skills = ["s0", "s1", "s2"]
    node_count, n_requests, rate = 10, 300, 4.0
    points = []
    for ratio in ratios:
        runs = []
        failures_by_seed = {}
        for seed in seeds:
            tasks = make_workload(seed, n_requests, rate, skills)
            nodes = make_nodes(seed, node_count, skills)
            rng = random.Random(seed * 31 + 5)
            # 固定每个种子的下线顺序与故障时刻：比例 r 取前 round(r*N) 个，各点故障集合嵌套
            order = rng.sample(nodes, len(nodes))
            horizon = tasks[-1]["arrival"]
            fail_time = {n["id"]: round(rng.uniform(0.1, 0.8) * horizon, 3) for n in order}
            k = round(ratio * node_count)
            failures = sorted(({"id": n["id"], "time": fail_time[n["id"]]} for n in order[:k]),
                              key=lambda f: f["time"])
            failures_by_seed[str(seed)] = failures
            extra = [event("offline", f["time"], id=f["id"]) for f in failures]
            events = build_events(nodes, tasks, extra)
            for mode in STRATEGIES:
                row = run_point(events, mode)
                row.update({"seed": seed, "strategy": mode, "requests": len(tasks)})
                runs.append(row)
        points.append({"ratio": ratio, "failed_nodes": round(ratio * node_count),
                       "failures": failures_by_seed, "runs": runs, "summary": summarize(runs)})
        c = points[-1]["summary"]["custom"]
        print(f"[exp3] ratio={ratio:.1f} custom completion={c['on_time_rate']}", flush=True)
    return {"meta": meta(seeds, "故障节点比例 → 完成率；固定 10 节点、300 请求、到达率 4.0 请求/秒，"
                                "故障顺序与时刻按种子固定（各比例嵌套），故障时刻在业务时间窗 10%–80% "
                                "均匀分布，下线后不恢复",
                         {"ratios": ratios, "nodes": node_count, "requests": n_requests,
                          "rate": rate, "skills": skills}),
            "points": points}


# ---------------- 实验 4：策略 → 单位成功任务成本 ----------------

def experiment_cost(seeds):
    runs = []
    for group in range(1, 9):
        for seed in seeds:
            events = scenario(group, seed)
            for mode in STRATEGIES:
                row = run_point(events, mode)
                row.update({"seed": seed, "strategy": mode, "group": group})
                runs.append(row)
        c = [r for r in runs if r["strategy"] == "custom" and r["group"] == group]
        print(f"[exp4] group={group} custom cost/success="
              f"{mean_of(c, 'cost_per_success')}", flush=True)
    # 每个场景先对种子取均值，再对 8 类场景等权平均（与隐藏评测一致）
    summary = {}
    for mode in STRATEGIES:
        per_group = {}
        for group in range(1, 9):
            rows = [r for r in runs if r["strategy"] == mode and r["group"] == group]
            per_group[str(group)] = {
                k: mean_of(rows, k) for k in ("cost_per_success", "on_time_rate", "success_rate",
                                              "avg_service_delay", "normalized_latency",
                                              "fairness", "total_cost")
            }
        group_costs = [v["cost_per_success"] for v in per_group.values()
                       if v["cost_per_success"] is not None]
        group_rates = [v["on_time_rate"] for v in per_group.values()
                       if v["on_time_rate"] is not None]
        summary[mode] = {
            "cost_per_success": round(sum(group_costs) / len(group_costs), 4) if group_costs else None,
            "on_time_rate": round(sum(group_rates) / len(group_rates), 6) if group_rates else None,
            "per_group": per_group,
        }
    return {"meta": meta(seeds, "策略 → 单位成功任务成本；8 类场景 × 种子，总派发费用 / 按时成功数，"
                                "每类场景先对种子取均值再对 8 类等权平均",
                         {"groups": list(range(1, 9)), "metric": "total_cost / on_time_successes"}),
            "runs": runs, "summary": summary}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out-dir", default=str(RAW_DIR))
    args = parser.parse_args()
    seeds = [1] if args.quick else [1, 2, 3]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    experiments = [
        ("exp1_arrival_rate.json", experiment_arrival),
        ("exp2_nodes.json", experiment_nodes),
        ("exp3_failure_ratio.json", experiment_failure),
        ("exp4_strategy_cost.json", experiment_cost),
    ]
    for name, func in experiments:
        t0 = time.time()
        payload = func(seeds)
        payload["meta"]["elapsed_seconds"] = round(time.time() - t0, 1)
        out = out_dir / name
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {out} ({out.stat().st_size} bytes, {time.time() - t0:.0f}s)", flush=True)
    print(f"all done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
