"""对照实验：用教师仿真器比较 random / round_robin / least_load / custom。

用法（在项目根目录）：

    .\\.venv\\Scripts\\python.exe results\\experiment.py --experiment rate
    .\\.venv\\Scripts\\python.exe results\\experiment.py --experiment node
    .\\.venv\\Scripts\\python.exe results\\experiment.py --experiment fault
    .\\.venv\\Scripts\\python.exe results\\experiment.py --experiment cost
    .\\.venv\\Scripts\\python.exe results\\experiment.py --experiment all

每个实验点固定 3 个随机种子（1/2/3），四策略共用同一批事件，取均值作图。
原始数据写入 results/data/*.csv，图写入 results/figures/。
"""

import argparse
import csv
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from channel import Channel                 # noqa: E402
from simulator import simulate              # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
FIGS = Path(__file__).resolve().parent / "figures"
MODES = ("random", "round_robin", "least_load", "custom")
SKILLS = ["math", "code", "search"]
SEEDS = (1, 2, 3)
ALLOWED = (4, 14)          # 每个任务的允许时长区间（秒）
METRICS = ("rate", "latency", "cost", "fairness", "blocked", "throughput", "utilization")


def build_events(nodes_count, requests, rate, seed, offline_ratio=0.0,
                 allowed=ALLOWED):
    """生成事件序列：节点、请求、可选中途下线。

    rate 为每秒到达请求数；每个任务的允许时长在 allowed 区间取值，
    与到达时间无关，因此缩放到达时间即可改变到达率而保持允许时长。
    """
    rng = random.Random(seed)
    nodes = []
    for i in range(nodes_count):
        nodes.append({"id": f"A{i}", "skills": [SKILLS[i % len(SKILLS)]],
                      "capacity": rng.randint(1, 4),
                      "delay": rng.randint(1, 12),
                      "cost": rng.randint(1, 10)})
    events = [{"type": "register", "time": 0, "agent": a} for a in nodes]

    time = 0.0
    for i in range(requests):
        time += rng.expovariate(rate)
        skill = rng.choice(SKILLS)
        span = rng.randint(*allowed)
        events.append({"type": "request", "time": round(time, 2),
                       "task": {"id": f"T{i}", "skill": skill,
                                "deadline": round(time + span, 2),
                                "deps": [], "target": None}})

    if offline_ratio > 0:
        victims = rng.sample(nodes, max(1, int(round(nodes_count * offline_ratio))))
        when = round(time * 0.4, 2)
        for a in victims:
            events.append({"type": "offline", "time": when, "id": a["id"]})
    return events, round(time, 2)


def run(events, mode):
    channel = Channel()
    try:
        return simulate(channel, events, mode)
    finally:
        channel.close()


def measure(seeds=SEEDS, **kwargs):
    """同一组参数跑多个种子，返回各策略的指标均值与种子数。"""
    total = {mode: {key: [] for key in METRICS} for mode in MODES}
    spans = []
    for seed in seeds:
        events, span = build_events(seed=seed, **kwargs)
        spans.append(span)
        for mode in MODES:
            m = run(events, mode)
            for key in METRICS:
                if m.get(key) is not None:
                    total[mode][key].append(m[key])
    mean = {}
    for mode in MODES:
        row = {}
        for key in METRICS:
            values = total[mode][key]
            row[key] = statistics.fmean(values) if values else None
        mean[mode] = row
    return mean, statistics.fmean(spans)


def save_csv(name, rows):
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / f"{name}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"  数据 -> {path.relative_to(ROOT)}")


def setup_plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    FIGS.mkdir(parents=True, exist_ok=True)
    return plt


STYLES = {"random": ("o", "#e08b3d"), "round_robin": ("s", "#7a6fd0"),
          "least_load": ("^", "#3a9e6f"), "custom": ("D", "#2f7db8")}


def row_of(experiment, mode, **fields):
    row = {"experiment": experiment, "strategy": mode}
    row.update(fields)
    return row


# ------------------------------------------------------------------ 实验一

def experiment_rate():
    """到达率与按时完成率：10 节点、300 任务、允许时长 4~14 秒。"""
    print("[实验一] 到达率 vs 按时完成率")
    plt = setup_plot()
    rates = [0.5, 1, 2, 4, 6, 8]
    rows = []
    curves = {m: [] for m in MODES}
    for rate in rates:
        mean, span = measure(nodes_count=10, requests=300, rate=rate)
        print(f"  到达率 {rate} 请求/秒（平均跨度 {span:.0f}s）")
        for mode in MODES:
            m = mean[mode]
            curves[mode].append(m["rate"] * 100)
            rows.append(row_of("rate", mode, arrival_rate=rate,
                               rate=round(m["rate"], 4),
                               latency=round(m["latency"], 4),
                               cost=None if m["cost"] is None else round(m["cost"], 3),
                               fairness=round(m["fairness"], 4),
                               blocked=round(m["blocked"], 4),
                               throughput=round(m["throughput"], 4)))
            print(f"    {mode:<12} 按时率 {m['rate']:6.1%}  时延 {m['latency']:.3f}")
    save_csv("exp1_rate", rows)

    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)
    for mode in MODES:
        mark, color = STYLES[mode]
        ax.plot(rates, curves[mode], marker=mark, color=color, label=mode, linewidth=1.8)
    ax.set_xlabel("到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("图1 到达率与按时完成率（10 节点 / 300 任务 / 允许 4~14s）")
    ax.set_ylim(0, 105)
    ax.grid(alpha=0.25, linestyle="--")
    ax.legend(loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(FIGS / "fig1_rate.png")
    plt.close(fig)
    print("  图 -> results/figures/fig1_rate.png")


# ------------------------------------------------------------------ 实验二

def experiment_node():
    """节点数量与平均服务时延：到达率与节点数等比放大，保持每节点负载。"""
    print("[实验二] 节点数 vs 平均服务时延")
    plt = setup_plot()
    plan = [(5, 1.0), (10, 2.0), (20, 4.0), (40, 8.0)]
    rows, xs = [], []
    lat = {m: [] for m in MODES}
    ok = {m: [] for m in MODES}
    for nodes, rate in plan:
        xs.append(nodes)
        mean, span = measure(nodes_count=nodes, requests=400, rate=rate)
        print(f"  节点 {nodes} 个，到达率 {rate} 请求/秒")
        for mode in MODES:
            m = mean[mode]
            lat[mode].append(m["latency"])
            ok[mode].append(m["rate"] * 100)
            rows.append(row_of("node", mode, nodes=nodes, arrival_rate=rate,
                               rate=round(m["rate"], 4),
                               latency=round(m["latency"], 4),
                               cost=None if m["cost"] is None else round(m["cost"], 3),
                               fairness=round(m["fairness"], 4),
                               throughput=round(m["throughput"], 4)))
    save_csv("exp2_nodes", rows)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.2), dpi=160)
    for mode in MODES:
        mark, color = STYLES[mode]
        ax1.plot(xs, lat[mode], marker=mark, color=color, label=mode, linewidth=1.8)
        ax2.plot(xs, ok[mode], marker=mark, color=color, label=mode, linewidth=1.8)
    ax1.set_xlabel("节点数（个）")
    ax1.set_ylabel("平均归一化时延（成功任务耗时/允许时长）")
    ax1.set_title("平均服务时延")
    ax1.set_ylim(0, 1.0)
    ax1.grid(alpha=0.25, linestyle="--")
    ax1.legend(frameon=False, fontsize=9)
    ax2.set_xlabel("节点数（个）")
    ax2.set_ylabel("按时完成率（%）")
    ax2.set_title("同时报告成功率")
    ax2.set_ylim(0, 105)
    ax2.grid(alpha=0.25, linestyle="--")
    ax2.legend(frameon=False, fontsize=9)
    fig.suptitle("图2 节点数量与平均服务时延（每节点负载固定）", y=1.03)
    fig.tight_layout()
    fig.savefig(FIGS / "fig2_nodes.png", bbox_inches="tight")
    plt.close(fig)
    print("  图 -> results/figures/fig2_nodes.png")


# ------------------------------------------------------------------ 实验三

def experiment_fault():
    """故障比例与完成率：同一批请求，改变中途下线节点个数。"""
    print("[实验三] 故障节点比例 vs 完成率")
    plt = setup_plot()
    ratios = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    rows, curves = [], {m: [] for m in MODES}
    for ratio in ratios:
        mean, span = measure(nodes_count=20, requests=300, rate=5.0,
                             offline_ratio=ratio)
        print(f"  离线比例 {int(ratio * 100)}%（平均跨度 {span:.0f}s）")
        for mode in MODES:
            m = mean[mode]
            curves[mode].append(m["rate"] * 100)
            rows.append(row_of("fault", mode, offline_ratio=ratio,
                               rate=round(m["rate"], 4),
                               latency=round(m["latency"], 4),
                               cost=None if m["cost"] is None else round(m["cost"], 3),
                               fairness=round(m["fairness"], 4),
                               blocked=round(m["blocked"], 4)))
    save_csv("exp3_faults", rows)

    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)
    for mode in MODES:
        mark, color = STYLES[mode]
        ax.plot([r * 100 for r in ratios], curves[mode], marker=mark, color=color,
                label=mode, linewidth=1.8)
    ax.set_xlabel("中途下线节点比例（%）")
    ax.set_ylabel("完成率（%）")
    ax.set_title("图3 故障比例与完成率（20 节点 / 300 任务 / 5 请求每秒）")
    ax.grid(alpha=0.25, linestyle="--")
    ax.legend(frameon=False)
    lo = min(min(v) for v in curves.values())
    ax.set_ylim(max(0, lo - 5), 105)
    fig.tight_layout()
    fig.savefig(FIGS / "fig3_faults.png")
    plt.close(fig)
    print("  图 -> results/figures/fig3_faults.png")


# ------------------------------------------------------------------ 实验四

def experiment_cost():
    """各策略单位成功任务成本：中等负载下的固定场景。"""
    print("[实验四] 各策略单位成功任务成本")
    plt = setup_plot()
    mean, span = measure(nodes_count=12, requests=400, rate=2.0)
    rows, costs = [], []
    for mode in MODES:
        m = mean[mode]
        cost = None if m["cost"] is None else round(m["cost"], 3)
        costs.append(cost)
        rows.append(row_of("cost", mode, arrival_rate=2.0, nodes=12, requests=400,
                           rate=round(m["rate"], 4), cost=cost,
                           latency=round(m["latency"], 4),
                           fairness=round(m["fairness"], 4),
                           throughput=round(m["throughput"], 4)))
        print(f"  {mode:<12} 按时率 {m['rate']:6.1%}  单位成本 "
              f"{'无可用数据' if cost is None else f'{cost:.2f}'}")
    save_csv("exp4_cost", rows)

    fig, ax = plt.subplots(figsize=(6.6, 4.2), dpi=160)
    heights = [0 if c is None else c for c in costs]
    bars = ax.bar(MODES, heights, color=[STYLES[m][1] for m in MODES], width=0.6)
    for bar, cost in zip(bars, costs):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.05,
                "无可用数据" if cost is None else f"{cost:.2f}",
                ha="center", va="bottom", fontsize=10)
    ax.set_xlabel("调度策略")
    ax.set_ylabel("单位成功任务成本（累计费用/按时成功数）")
    ax.set_title("图4 各策略单位成功任务成本（12 节点 / 400 任务）")
    ax.grid(axis="y", alpha=0.25, linestyle="--")
    ax.set_ylim(0, max(heights + [1]) * 1.25)
    fig.tight_layout()
    fig.savefig(FIGS / "fig4_cost.png")
    plt.close(fig)
    print("  图 -> results/figures/fig4_cost.png")


EXPERIMENTS = {"rate": experiment_rate, "node": experiment_node,
               "fault": experiment_fault, "cost": experiment_cost}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", default="all",
                        choices=list(EXPERIMENTS) + ["all"])
    args = parser.parse_args()
    chosen = EXPERIMENTS.values() if args.experiment == "all" \
        else [EXPERIMENTS[args.experiment]]
    for fn in chosen:
        fn()
    print("完成。")


if __name__ == "__main__":
    main()