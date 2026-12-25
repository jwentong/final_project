"""AgentSwitch 对照实验：数据生成、汇总与四张（及一张补充）图。

在项目根目录运行：
    python results/run_experiments.py

输出：
    results/data/*.json   每张图的原始数据、参数与随机种子
    results/data/*.csv    每张图的汇总表
    results/figures/*.png 图表（200 dpi）

核心交换逻辑来自 student.Switch，仿真与协议校验来自 simulator.simulate。
"""
import csv
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

DATA = ROOT / "results" / "data"
FIGS = ROOT / "results" / "figures"
DATA.mkdir(parents=True, exist_ok=True)
FIGS.mkdir(parents=True, exist_ok=True)

MODES = ["random", "round_robin", "least_load", "custom"]
MODE_LABEL = {
    "random": "random（随机）",
    "round_robin": "round_robin（轮询）",
    "least_load": "least_load（最小负载）",
    "custom": "custom（自研策略）",
}
COLORS = {
    "random": "#4C72B0",
    "round_robin": "#DD8452",
    "least_load": "#55A868",
    "custom": "#C44E52",
}
MARKERS = {"random": "o", "round_robin": "s", "least_load": "^", "custom": "D"}

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 10.5,
    "axes.titlesize": 12,
    "axes.labelsize": 11,
    "legend.fontsize": 9,
    "figure.dpi": 120,
    "savefig.dpi": 200,
    "axes.grid": True,
    "grid.alpha": 0.28,
    "grid.linestyle": "--",
})


# --------------------------------------------------------------------- 仿真包装
def simulate_record(events, mode):
    """调用 simulator.simulate，同时从动作流记录每个成功任务的交付时延。"""
    switch = None
    arrivals = {}
    service_latencies = []

    def send(event):
        nonlocal switch
        if event["type"] == "reset":
            switch = Switch()
            return []
        if event["type"] == "snapshot":
            return switch.snapshot()
        if event["type"] == "request":
            arrivals[event["task"]["id"]] = event["time"]
        actions = switch.step(event)
        for action in actions:
            if action[0] == "result":
                tid = action[1]
                service_latencies.append(event["time"] - arrivals[tid])
        return actions

    metrics = simulate(send, events, mode=mode)
    metrics["avg_service_latency"] = (
        sum(service_latencies) / len(service_latencies) if service_latencies else None
    )
    metrics["success_count"] = len(service_latencies)
    return metrics


def score_p(m):
    """隐藏评测性能公式（SCORING.md）。"""
    R, L, C, J = m["rate"], m["latency"], m["cost"], m["fairness"]
    if not C:
        return 0.0
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)


def mean_metrics(samples):
    keys = ["rate", "latency", "cost", "fairness", "blocked", "utilization"]
    out = {}
    for k in keys:
        vals = [s[k] for s in samples if s.get(k) is not None]
        out[k] = statistics.fmean(vals) if vals else None
    out["avg_service_latency"] = statistics.fmean(
        s["avg_service_latency"] for s in samples if s.get("avg_service_latency") is not None
    )
    out["P"] = statistics.fmean(score_p(s) for s in samples)
    return out


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


# --------------------------------------------------------------------- 工作负载
def make_node_pool(n, seed, num_skills=5):
    rng = random.Random(seed)
    return [
        {
            "id": f"A{i}",
            "skills": [f"s{i % num_skills}"],
            "capacity": rng.randint(1, 4),
            "delay": rng.randint(1, 12),
            "cost": rng.randint(1, 10),
        }
        for i in range(n)
    ]


def make_request_times(n_tasks, rate, seed, num_skills=5, allow=(12, 60)):
    """返回整数时刻的请求模板（未缩放），保证允许时长在 [12, 60] 秒。"""
    rng = random.Random(seed)
    events = []
    t = 0.0
    for i in range(n_tasks):
        t += rng.expovariate(rate)
        ti = int(round(t))
        allowance = rng.randint(*allow)
        events.append({
            "time": ti,
            "task": {
                "id": f"T{i}",
                "skill": f"s{rng.randrange(num_skills)}",
                "deadline": ti + allowance,
                "deps": [],
                "target": None,
            },
        })
    return events


def build_request_events(template, scale=1.0):
    out = []
    for e in template:
        nt = int(round(e["time"] * scale))
        allowance = e["task"]["deadline"] - e["time"]
        out.append({
            "type": "request",
            "time": nt,
            "task": dict(e["task"], deadline=nt + allowance),
        })
    return out


# --------------------------------------------------------------------- 实验一
def exp_arrival_rate():
    params = {
        "purpose": "到达率与按时完成率；缩放到达时间并平移截止时间，保持允许时长",
        "nodes": 30,
        "tasks": 500,
        "seeds": [2026, 7, 99],
        "base_rate": 8.0,
        "target_rates": [0.5, 2, 4, 6, 8, 10, 12, 16, 20, 24, 28],
    }
    points = []
    for target_rate in params["target_rates"]:
        samples_all = {m: [] for m in MODES}
        actual_rates = []
        for seed in params["seeds"]:
            pool = make_node_pool(params["nodes"], seed)
            template = make_request_times(params["tasks"], params["base_rate"], seed + 1000)
            scale = params["base_rate"] / target_rate
            reqs = build_request_events(template, scale)
            times = [e["time"] for e in reqs]
            actual_rates.append((len(times) - 1) / max(1, max(times) - min(times)))
            events = [{"type": "register", "time": 0, "agent": a} for a in pool] + reqs
            for mode in MODES:
                m = simulate_record(events, mode)
                m["seed"] = seed
                samples_all[mode].append(m)
        point = {
            "target_rate": target_rate,
            "actual_rate": statistics.fmean(actual_rates),
            "by_mode": {mode: mean_metrics(samples_all[mode]) for mode in MODES},
            "samples": samples_all,
        }
        points.append(point)
        print(f"[实验1] 到达率 {target_rate:>4}/s -> "
              + " ".join(f"{m}:{point['by_mode'][m]['rate']:.3f}" for m in MODES))

    out = {"params": params, "points": points}
    (DATA / "exp1_arrival_rate.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for p in points:
        for m in MODES:
            x = p["by_mode"][m]
            rows.append({
                "target_rate": p["target_rate"], "actual_rate": round(p["actual_rate"], 3),
                "mode": m, "completion_rate": round(x["rate"], 4),
                "latency": round(x["latency"], 4), "cost": round(x["cost"], 3),
                "fairness": round(x["fairness"], 4), "P": round(x["P"], 4),
            })
    write_csv(DATA / "exp1_arrival_rate.csv", rows, list(rows[0].keys()))

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    xs = [p["actual_rate"] for p in points]
    for mode in MODES:
        ys = [p["by_mode"][mode]["rate"] * 100 for p in points]
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode],
                linewidth=2.0, markersize=5.5, label=MODE_LABEL[mode])
    ax.set_xlabel("请求到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("到达率对按时完成率的影响（30 节点，500 请求，3 个种子均值）")
    ax.set_ylim(84, 101)
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(FIGS / "fig1_arrival_rate_completion.png")
    plt.close(fig)
    return out


# --------------------------------------------------------------------- 实验二
def exp_node_count():
    params = {
        "purpose": "节点数量与平均服务时延，同时报告按时完成率",
        "node_counts": [5, 6, 8, 10, 12, 16, 20, 30, 40],
        "tasks": 600,
        "rate": 4.0,
        "seeds": [11, 22, 33],
        "pool_size": 40,
        "allow": [12, 60],
    }
    points = []
    for n in params["node_counts"]:
        samples_all = {m: [] for m in MODES}
        for seed in params["seeds"]:
            pool = make_node_pool(params["pool_size"], seed)[:n]
            template = make_request_times(params["tasks"], params["rate"], seed + 5000)
            requests = build_request_events(template)
            events = [{"type": "register", "time": 0, "agent": a} for a in pool] + requests
            for mode in MODES:
                m = simulate_record(events, mode)
                m["seed"] = seed
                samples_all[mode].append(m)
        point = {"nodes": n, "by_mode": {m: mean_metrics(samples_all[m]) for m in MODES},
                 "samples": samples_all}
        points.append(point)
        print(f"[实验2] 节点数 {n:>2} -> "
              + " ".join(f"{m}:lat={point['by_mode'][m]['avg_service_latency']:.2f}，R={point['by_mode'][m]['rate']:.3f}"
                         for m in MODES))

    out = {"params": params, "points": points}
    (DATA / "exp2_node_count.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for p in points:
        for m in MODES:
            x = p["by_mode"][m]
            rows.append({
                "nodes": p["nodes"], "mode": m,
                "avg_service_latency": round(x["avg_service_latency"], 4),
                "completion_rate": round(x["rate"], 4),
                "norm_latency": round(x["latency"], 4),
                "cost": round(x["cost"], 3), "fairness": round(x["fairness"], 4),
                "P": round(x["P"], 4),
            })
    write_csv(DATA / "exp2_node_count.csv", rows, list(rows[0].keys()))

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6))
    xs = [p["nodes"] for p in points]
    ax1, ax2 = axes
    for mode in MODES:
        ys = [p["by_mode"][mode]["avg_service_latency"] for p in points]
        ax1.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode],
                 linewidth=2.0, markersize=5.5, label=MODE_LABEL[mode])
        rs = [p["by_mode"][mode]["rate"] * 100 for p in points]
        ax2.plot(xs, rs, marker=MARKERS[mode], color=COLORS[mode],
                 linewidth=2.0, markersize=5.5, label=MODE_LABEL[mode])
    ax1.set_xlabel("节点数量（个）")
    ax1.set_ylabel("成功任务平均服务时延（秒）")
    ax1.set_title("(a) 平均服务时延 = 交付时刻 − 到达时刻")
    ax1.legend(loc="upper right")
    ax2.set_xlabel("节点数量（个）")
    ax2.set_ylabel("按时完成率（%）")
    ax2.set_title("(b) 按时完成率（同时报告，避免只比较时延）")
    ax2.set_ylim(55, 103)
    ax2.legend(loc="lower right")
    fig.suptitle("节点数量对平均服务时延与按时完成率的影响（600 请求，4 请求/秒，3 个种子均值）",
                 fontsize=12.5, y=1.02)
    fig.tight_layout()
    fig.savefig(FIGS / "fig2_node_count_latency.png", bbox_inches="tight")
    plt.close(fig)
    return out


# --------------------------------------------------------------------- 实验三
def exp_failure_ratio():
    params = {
        "purpose": "故障节点比例与完成率；固定业务请求，在 t=40 秒将选定节点永久下线",
        "nodes": 20,
        "tasks": 600,
        "rate": 5.0,
        "failure_time": 40,
        "fractions": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7],
        "seeds": [2026, 21, 42],
    }
    points = []
    for frac in params["fractions"]:
        samples_all = {m: [] for m in MODES}
        offline_log = None
        for seed in params["seeds"]:
            pool = make_node_pool(params["nodes"], seed)
            template = make_request_times(params["tasks"], params["rate"], seed + 9000)
            requests = build_request_events(template)
            k = int(round(params["nodes"] * frac))
            offline_nodes = sorted(
                a["id"] for a in random.Random(seed + 77).sample(pool, k))
            events = ([{"type": "register", "time": 0, "agent": a} for a in pool]
                      + requests
                      + [{"type": "offline", "time": params["failure_time"], "id": nid}
                         for nid in offline_nodes])
            if seed == params["seeds"][0]:
                offline_log = [{"id": nid, "time": params["failure_time"]}
                               for nid in offline_nodes]
            for mode in MODES:
                m = simulate_record(events, mode)
                m["seed"] = seed
                samples_all[mode].append(m)
        point = {"fraction": frac, "offline_count": int(round(params["nodes"] * frac)),
                 "offline_nodes": offline_log,
                 "by_mode": {m: mean_metrics(samples_all[m]) for m in MODES},
                 "samples": samples_all}
        points.append(point)
        print(f"[实验3] 故障 {frac*100:>4.0f}% -> "
              + " ".join(f"{m}:{point['by_mode'][m]['rate']*100:.1f}%" for m in MODES))

    out = {"params": params, "points": points}
    (DATA / "exp3_failure_ratio.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for p in points:
        for m in MODES:
            x = p["by_mode"][m]
            rows.append({
                "failure_fraction": p["fraction"], "offline_count": p["offline_count"],
                "mode": m, "completion_rate": round(x["rate"], 4),
                "norm_latency": round(x["latency"], 4), "cost": round(x["cost"], 3),
                "fairness": round(x["fairness"], 4), "P": round(x["P"], 4),
            })
    write_csv(DATA / "exp3_failure_ratio.csv", rows, list(rows[0].keys()))

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    xs = [p["fraction"] * 100 for p in points]
    for mode in MODES:
        ys = [p["by_mode"][mode]["rate"] * 100 for p in points]
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode],
                linewidth=2.0, markersize=5.5, label=MODE_LABEL[mode])
    ax.set_xlabel("故障节点比例（%，t=40 秒下线，规模 20 节点）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("故障节点比例对完成率的影响（600 请求，5 请求/秒，3 个种子均值）")
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(FIGS / "fig3_failure_ratio_completion.png")
    plt.close(fig)
    return out


# --------------------------------------------------------------------- 实验四
def exp_strategy_cost():
    params = {
        "purpose": "四种策略单位成功任务成本；H8 混合业务，40 节点，600 请求，种子 42",
        "group": 8, "nodes": 40, "tasks": 600, "seed": 42,
    }
    events = scenario(params["group"], params["seed"], params["tasks"])
    modes_result = {}
    for mode in MODES:
        m = simulate_record(events, mode)
        modes_result[mode] = m
    out = {"params": params, "results": modes_result}
    (DATA / "exp4_strategy_cost.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for m in MODES:
        x = modes_result[m]
        rows.append({
            "mode": m, "completion_rate": round(x["rate"], 4),
            "success_count": x["success_count"],
            "unit_success_cost": None if x["cost"] is None else round(x["cost"], 4),
            "norm_latency": round(x["latency"], 4), "fairness": round(x["fairness"], 4),
            "P": round(score_p(x), 4),
        })
    write_csv(DATA / "exp4_strategy_cost.csv", rows, list(rows[0].keys()))
    print("[实验4] " + " ".join(f"{m}:C={modes_result[m]['cost']:.3f},R={modes_result[m]['rate']:.3f}"
                                for m in MODES))

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    vals = [modes_result[m]["cost"] if modes_result[m]["cost"] is not None else 0 for m in MODES]
    labels = [m for m in MODES]
    bars = ax.bar(labels, vals, color=[COLORS[m] for m in MODES], width=0.58,
                  edgecolor="#333333", linewidth=0.6)
    for bar, mode, v in zip(bars, MODES, vals):
        x = modes_result[mode]
        if x["cost"] is None:
            txt = "无可用数据"
        else:
            txt = f"{x['cost']:.2f}\n(按时 {x['rate']*100:.1f}%)"
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.06, txt,
                ha="center", va="bottom", fontsize=9.5)
    ax.set_ylabel("单位成功任务成本（仿真费用单位 / 按时成功任务）")
    ax.set_xlabel("路由策略")
    ax.set_title("各策略单位成功任务成本（H8 混合业务，40 节点，600 请求，种子 42）")
    ax.set_ylim(0, max(vals) * 1.25 if max(vals) else 1)
    fig.tight_layout()
    fig.savefig(FIGS / "fig4_strategy_unit_cost.png")
    plt.close(fig)
    return out


# --------------------------------------------------------------------- 补充实验
def exp_eight_groups():
    params = {
        "purpose": "隐藏评测八类场景上的综合性能分 P（多种子均值），用于检验 custom 的泛化",
        "groups": list(range(1, 9)),
        "seeds": [42, 7, 101, 202, 303, 404, 505, 606, 707, 808],
    }
    groups = []
    for g in params["groups"]:
        per_seed = {m: [] for m in MODES}
        for seed in params["seeds"]:
            events = scenario(g, seed)
            for mode in MODES:
                m = simulate_record(events, mode)
                m["seed"] = seed
                m["P"] = score_p(m)
                per_seed[mode].append(m)
        by_mode = {}
        for mode in MODES:
            samples = per_seed[mode]
            by_mode[mode] = {
                "P": statistics.fmean(s["P"] for s in samples),
                "rate": statistics.fmean(s["rate"] for s in samples),
                "latency": statistics.fmean(s["latency"] for s in samples),
                "cost": statistics.fmean(s["cost"] for s in samples if s["cost"] is not None),
                "fairness": statistics.fmean(s["fairness"] for s in samples),
            }
        groups.append({"group": g, "by_mode": by_mode, "samples": per_seed})
        print(f"[补充] H{g} " + " ".join(f"{m}:P={by_mode[m]['P']:.4f}" for m in MODES))

    out = {"params": params, "groups": groups}
    (DATA / "exp5_eight_groups.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for item in groups:
        for m in MODES:
            x = item["by_mode"][m]
            rows.append({
                "group": item["group"], "mode": m, "P": round(x["P"], 4),
                "completion_rate": round(x["rate"], 4),
                "norm_latency": round(x["latency"], 4),
                "cost": round(x["cost"], 3), "fairness": round(x["fairness"], 4),
            })
    write_csv(DATA / "exp5_eight_groups.csv", rows, list(rows[0].keys()))

    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    x = list(range(len(groups)))
    width = 0.19
    for i, mode in enumerate(MODES):
        ys = [item["by_mode"][mode]["P"] for item in groups]
        pos = [v + (i - 1.5) * width for v in x]
        ax.bar(pos, ys, width=width, color=COLORS[mode], label=MODE_LABEL[mode],
               edgecolor="#333333", linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([f"H{item['group']}" for item in groups])
    ax.set_xlabel("隐藏评测场景类别")
    ax.set_ylabel("综合性能分 P（0–1）")
    ax.set_title("八类场景下四种策略的综合性能分 P（每类 10 个随机种子均值）")
    ax.set_ylim(0, 1.02)
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.16), frameon=False)
    fig.tight_layout()
    fig.savefig(FIGS / "fig5_p_score_by_group.png", bbox_inches="tight")
    plt.close(fig)
    return out


def main():
    exp_arrival_rate()
    exp_node_count()
    exp_failure_ratio()
    exp_strategy_cost()
    exp_eight_groups()
    print("完成：数据写入 results/data/，图表写入 results/figures/")


if __name__ == "__main__":
    main()
