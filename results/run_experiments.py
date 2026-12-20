"""AgentSwitch 对照实验：random / round_robin / least_load / custom 四种策略。

运行（在项目根目录）：
    python results/run_experiments.py
输出：
    results/data/*.csv             原始数据（每行一个实验点 × 策略）
    results/figures/fig1_arrival_rate.png
    results/figures/fig2_nodes_latency.png
    results/figures/fig3_fault_rate.png
    results/figures/fig4_cost_per_success.png
"""
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import simulate  # noqa: E402
from student import Switch  # noqa: E402

STRATEGIES = ["random", "round_robin", "least_load", "custom"]
COLORS = {"random": "#94a3b8", "round_robin": "#f59e0b",
          "least_load": "#38bdf8", "custom": "#34d399"}
MARKERS = {"random": "o", "round_robin": "s", "least_load": "^", "custom": "D"}
OUT = Path(__file__).resolve().parent
DATA = OUT / "data"
FIG = OUT / "figures"
DATA.mkdir(exist_ok=True)
FIG.mkdir(exist_ok=True)


class LocalChannel:
    """进程内驱动同一个 Switch，接口与 channel.Channel 一致（reset/step/snapshot）。"""

    def __init__(self):
        self.switch = None

    def __call__(self, ev):
        if ev["type"] == "reset":
            self.switch = Switch()
            return []
        if ev["type"] == "snapshot":
            return self.switch.snapshot()
        return self.switch.step(ev)


def run_point(events, mode):
    ch = LocalChannel()
    return simulate(ch, events, mode)


def write_csv(name, rows, fieldnames):
    path = DATA / name
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    return path


# ------------------------------------------------------------------
# 实验 1：到达率 vs 按时完成率
# 固定 20 个节点，缩放请求到达时间与截止时间（保持每个任务的允许时长）。
# 节点：12 种能力，每类 1-2 个节点，容量 1-4，时延 1-12，费用 1-10。
# ------------------------------------------------------------------
def experiment_arrival():
    total = 400
    skills = ["math", "search", "code", "plan", "vision"]
    # 窄域节点：每个节点只擅长一种能力，时延 8-18 秒，容量 1-2
    # 使到达率提升时排队与超时真正出现，便于观察完成率下降。
    nodes = [
        ("M0", ["math"], 2, 8, 4), ("M1", ["math"], 1, 12, 2), ("M2", ["math"], 2, 16, 1),
        ("M3", ["math"], 1, 18, 3), ("M4", ["math"], 2, 10, 5),
        ("S0", ["search"], 2, 9, 4), ("S1", ["search"], 1, 13, 2), ("S2", ["search"], 2, 17, 1),
        ("S3", ["search"], 1, 15, 3), ("S4", ["search"], 2, 11, 5),
        ("C0", ["code"], 2, 10, 4), ("C1", ["code"], 1, 14, 2), ("C2", ["code"], 2, 18, 1),
        ("C3", ["code"], 1, 12, 3), ("C4", ["code"], 2, 8, 5),
        ("P0", ["plan"], 2, 11, 4), ("P1", ["plan"], 1, 15, 2), ("P2", ["plan"], 2, 17, 3),
        ("V0", ["vision"], 2, 12, 4), ("V1", ["vision"], 1, 16, 2),
    ]
    rng = random.Random(42)
    base_tasks = []
    t = 0.0
    for i in range(total):
        t += rng.expovariate(1.0 / 0.5)  # 基准：2 请求/秒
        base_tasks.append({
            "id": f"T{i}", "skill": rng.choice(skills),
            "arrival": t, "allow": rng.randint(20, 45),
        })
    rates = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
    rows = []
    for rate in rates:
        scale = rate / 2.0  # 基准 2 请求/秒
        events = [register(agent(n, sk, cap, dl, co), 0)
                  for n, sk, cap, dl, co in nodes]
        for bt in base_tasks:
            arr = bt["arrival"] / scale
            events.append(request(task(bt["id"], bt["skill"],
                                       round(arr + bt["allow"], 3)), round(arr, 3)))
        for mode in STRATEGIES:
            m = run_point(events, mode)
            rows.append({"rate_req_per_s": rate, "mode": mode, "seed": 42,
                         "rate": round(m["rate"], 4),
                         "success": round(m["rate"] * total, 2),
                         "latency": round(m["latency"], 4),
                         "cost_per_success": None if m["cost"] is None else round(m["cost"], 3),
                         "fairness": round(m["fairness"], 4)})
    write_csv("exp1_arrival_rate.csv", rows,
              ["rate_req_per_s", "mode", "seed", "rate", "success", "latency",
               "cost_per_success", "fairness"])
    return rates, rows


# ------------------------------------------------------------------
# 实验 2：节点数 vs 平均服务时延
# 固定 300 个请求，节点数 4..20；平均服务时延 = 成功任务 (交付时刻-到达时刻) 均值。
# ------------------------------------------------------------------
def experiment_nodes():
    total = 300
    rng = random.Random(42)
    skills = ["math", "search", "code"]
    specs = []
    for i in range(20):
        specs.append((f"N{i:02d}", [skills[i % 3]], rng.randint(1, 4),
                      rng.randint(1, 12), rng.randint(1, 10)))
    tasks = []
    t = 0
    for i in range(total):
        t += int(rng.expovariate(3.0 / 1.0))  # 约 3 请求/秒
        tasks.append({"id": f"T{i}", "skill": rng.choice(skills),
                      "arrival": t, "deadline": t + rng.randint(12, 60)})
    node_counts = [4, 6, 8, 10, 12, 14, 16, 20]
    rows = []
    for nc in node_counts:
        events = [register(agent(n, sk, cap, dl, co), 0)
                  for n, sk, cap, dl, co in specs[:nc]]
        for tk in tasks:
            events.append(request(task(tk["id"], tk["skill"], tk["deadline"]), tk["arrival"]))
        for mode in STRATEGIES:
            ch = LocalChannel()
            delivered = {}
            arrivals = {tk["id"]: tk["arrival"] for tk in tasks}
            # 包装 send 以记录成功交付时刻
            def send(ev, _ch=ch, _del=delivered, _arr=arrivals):
                acts = _ch(ev)
                if ev.get("type") == "done":
                    for a in acts:
                        if a[0] == "result":
                            _del[a[1]] = ev["time"] - _arr[a[1]]
                return acts
            m = simulate(send, events, mode)
            avg_lat = sum(delivered.values()) / len(delivered) if delivered else None
            rows.append({"nodes": nc, "mode": mode, "seed": 42,
                         "avg_service_latency_s": None if avg_lat is None else round(avg_lat, 3),
                         "success_count": len(delivered),
                         "rate": round(m["rate"], 4),
                         "norm_latency": round(m["latency"], 4),
                         "cost_per_success": None if m["cost"] is None else round(m["cost"], 3),
                         "fairness": round(m["fairness"], 4)})
    write_csv("exp2_nodes_latency.csv", rows,
              ["nodes", "mode", "seed", "avg_service_latency_s", "success_count",
               "rate", "norm_latency", "cost_per_success", "fairness"])
    return node_counts, rows


# ------------------------------------------------------------------
# 实验 3：故障节点比例 vs 完成率
# 固定 20 节点、300 请求；下线节点数 0,2,4,...,18（比例 0%-90%），在需求活跃期随机时刻离线，
# 不恢复（与 group 6 的“离线+20s 恢复”不同，这里观察持续故障对完成率的影响）。
# ------------------------------------------------------------------
def experiment_fault():
    total = 300
    rng = random.Random(42)
    skills = ["math", "search", "code", "plan"]
    specs = [(f"N{i:02d}", [skills[i % 4]], rng.randint(1, 4),
              rng.randint(1, 12), rng.randint(1, 10)) for i in range(20)]
    tasks = []
    t = 0
    for i in range(total):
        t += int(rng.expovariate(3.0 / 1.0))
        tasks.append({"id": f"T{i}", "skill": rng.choice(skills),
                      "arrival": t, "deadline": t + rng.randint(12, 60)})
    base_events = [register(agent(n, sk, cap, dl, co), 0)
                   for n, sk, cap, dl, co in specs]
    base_events += [request(task(tk["id"], tk["skill"], tk["deadline"]), tk["arrival"])
                    for tk in tasks]
    fault_counts = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18]
    rows = []
    for fc in fault_counts:
        frng = random.Random(7)  # 固定选择哪些节点故障及其时刻
        victims = frng.sample([s[0] for s in specs], fc)
        offline_events = [event("offline", frng.randint(1, 80), id=v) for v in victims]
        events = base_events + offline_events
        for mode in STRATEGIES:
            m = run_point(events, mode)
            rows.append({"fault_nodes": fc, "fault_ratio_pct": round(100 * fc / len(specs), 1),
                         "mode": mode, "seed": 42, "rate": round(m["rate"], 4),
                         "success": round(m["rate"] * total, 2),
                         "latency": round(m["latency"], 4),
                         "cost_per_success": None if m["cost"] is None else round(m["cost"], 3),
                         "fairness": round(m["fairness"], 4)})
    write_csv("exp3_fault_ratio.csv", rows,
              ["fault_nodes", "fault_ratio_pct", "mode", "seed", "rate", "success",
               "latency", "cost_per_success", "fairness"])
    return fault_counts, rows


# ------------------------------------------------------------------
# 实验 4：各策略单位成功任务成本（来自实验 1 各到达率与实验 2 各节点数）
# ------------------------------------------------------------------
def experiment_cost(rows1, rows2):
    rows = []
    seen = set()
    for label, source in [("到达率实验", rows1), ("节点数实验", rows2)]:
        for r in source:
            key = (source is rows1, r.get("rate_req_per_s"), r.get("nodes"),
                   r["mode"], r["cost_per_success"])
            if key in seen:
                continue
            seen.add(key)
            rows.append({"experiment": label,
                         "x": r.get("rate_req_per_s", r.get("nodes")),
                         "mode": r["mode"], "seed": 42,
                         "cost_per_success": "" if r["cost_per_success"] is None
                         else r["cost_per_success"]})
    write_csv("exp4_cost.csv", rows,
              ["experiment", "x", "mode", "seed", "cost_per_success"])
    return rows


# ------------------------------------------------------------------
# 绘图
# ------------------------------------------------------------------
def plot_fig1(rates, rows):
    fig, ax = plt.subplots(figsize=(8, 5))
    for mode in STRATEGIES:
        data = [r for r in rows if r["mode"] == mode]
        ax.plot([r["rate_req_per_s"] for r in data],
                [r["rate"] * 100 for r in data],
                marker=MARKERS[mode], color=COLORS[mode], label=mode, linewidth=1.8)
    ax.set_xlabel("到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("图 1 到达率与按时完成率（20 节点，400 请求，seed=42）")
    ax.set_ylim(0, 105)
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "fig1_arrival_rate.png", dpi=150)
    plt.close(fig)


def plot_fig2(node_counts, rows):
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for mode in STRATEGIES:
        data = [r for r in rows if r["mode"] == mode]
        xs = [r["nodes"] for r in data]
        ys = [r["avg_service_latency_s"] if r["avg_service_latency_s"] is not None else 0
              for r in data]
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode], label=mode, linewidth=1.8)
        for r in data:
            if r["avg_service_latency_s"] is None:
                ax.annotate("无成功任务", (r["nodes"], 0), textcoords="offset points",
                            xytext=(0, 6), ha="center", fontsize=8, color=COLORS[mode])
    # 同步汇报成功率（仅 custom 与 random 代表，避免图面拥挤）
    base = [r for r in rows if r["mode"] == "random"]
    ax2 = ax.twinx()
    ax2.plot([r["nodes"] for r in base], [r["rate"] * 100 for r in base],
             color="#64748b", linestyle="--", linewidth=1.2, marker="x",
             label="成功率（random，右轴）")
    ax2.set_ylabel("成功率（%，虚线）", color="#64748b")
    ax2.tick_params(axis="y", colors="#64748b")
    ax2.set_ylim(0, 105)
    ax.set_xlabel("节点数量（个）")
    ax.set_ylabel("平均服务时延（秒）")
    ax.set_title("图 2 节点数量与平均服务时延（300 请求，seed=42；右轴为 random 成功率）")
    ax.set_ylim(bottom=0)
    ax.grid(alpha=.3)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "fig2_nodes_latency.png", dpi=150)
    plt.close(fig)


def plot_fig3(fault_counts, rows):
    fig, ax = plt.subplots(figsize=(8, 5))
    for mode in STRATEGIES:
        data = [r for r in rows if r["mode"] == mode]
        ax.plot([r["fault_ratio_pct"] for r in data],
                [r["rate"] * 100 for r in data],
                marker=MARKERS[mode], color=COLORS[mode], label=mode, linewidth=1.8)
    ax.set_xlabel("故障节点比例（%）")
    ax.set_ylabel("完成率（%）")
    ax.set_title("图 3 故障比例与完成率（20 节点，300 请求，seed=42）")
    ax.set_ylim(0, 105)
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "fig3_fault_ratio.png", dpi=150)
    plt.close(fig)


def plot_fig4(rows1, rows2):
    """实验 1 到达率 x 单位成功成本（缺失=无可用数据，不抬升折线）。"""
    fig, ax = plt.subplots(figsize=(8.5, 5))
    # 左图：随到达率变化的单位成功成本
    for mode in STRATEGIES:
        data1 = [r for r in rows1 if r["mode"] == mode]
        xs = [r["rate_req_per_s"] for r in data1]
        ys = [r["cost_per_success"] if r["cost_per_success"] is not None else float("nan")
              for r in data1]
        if all(v != v for v in ys):
            ax.annotate(f"{mode}：无可用数据（无成功任务）",
                        xy=(0.02, 0.5 - 0.12 * STRATEGIES.index(mode)),
                        xycoords="axes fraction", color=COLORS[mode], fontsize=9)
            continue
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode],
                label=f"{mode}（均值 {sum(ys)/len(ys):.2f}）", linewidth=1.8)
    ax.set_xlabel("到达率（请求/秒）")
    ax.set_ylabel("单位成功任务成本（费用单位）")
    ax.set_ylim(bottom=0)
    ax.set_title("图 4 各策略单位成功任务成本（算法 1：到达率实验，400 请求，seed=42）")
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "fig4_cost_per_success.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 5))
    for mode in STRATEGIES:
        data2 = [r for r in rows2 if r["mode"] == mode]
        xs = [r["nodes"] for r in data2]
        ys = [r["cost_per_success"] if r["cost_per_success"] is not None else float("nan")
              for r in data2]
        if all(v != v for v in ys):
            ax.annotate(f"{mode}：无可用数据（无成功任务）",
                        xy=(0.02, 0.5 - 0.12 * STRATEGIES.index(mode)),
                        xycoords="axes fraction", color=COLORS[mode], fontsize=9)
            continue
        ax.plot(xs, ys, marker=MARKERS[mode], color=COLORS[mode],
                label=f"{mode}（均值 {sum(ys)/len(ys):.2f}）", linewidth=1.8)
    ax.set_xlabel("节点数量（个）")
    ax.set_ylabel("单位成功任务成本（费用单位）")
    ax.set_ylim(bottom=0)
    ax.set_title("图 4b 各策略单位成功任务成本（算法 2：节点数实验，300 请求，seed=42）")
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "fig4b_cost_nodes.png", dpi=150)
    plt.close(fig)


def main():
    print("实验 1：到达率与按时完成率 ...")
    rates, rows1 = experiment_arrival()
    plot_fig1(rates, rows1)
    print("实验 2：节点数量与平均服务时延 ...")
    node_counts, rows2 = experiment_nodes()
    plot_fig2(node_counts, rows2)
    print("实验 3：故障比例与完成率 ...")
    fault_counts, rows3 = experiment_fault()
    plot_fig3(fault_counts, rows3)
    print("实验 4：单位成功任务成本 ...")
    experiment_cost(rows1, rows2)
    plot_fig4(rows1, rows2)
    print("完成：results/data/*.csv 与 results/figures/*.png")


if __name__ == "__main__":
    main()
