# -*- coding: utf-8 -*-
"""AgentSwitch 对照实验（四张必选图的数据与作图）。

运行：在 final_project 目录下执行  python results/experiments.py
输出：results/exp1_arrival_rate.csv / exp2_node_count.csv /
      results/exp3_failure.csv / exp4_cost.csv 及对应 PNG 图。
"""
import os
import sys
import csv
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

from channel import Channel
from simulator import simulate
from public_cases import agent, task, event, request, register

MODES = ["static", "random", "round_robin", "least_load", "custom"]
LABEL = {"static": "static", "random": "random", "round_robin": "round_robin",
         "least_load": "least_load", "custom": "custom（本文）"}

try:
    fm.fontManager.addfont(r"C:\Windows\Fonts\msyh.ttc")
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
except Exception:
    pass
plt.rcParams["axes.unicode_minus"] = False


class Trace:
    """包裹 Channel，记录每个任务的到达与成功交付时刻（用于原始时延）。"""

    def __init__(self, inner):
        self.inner = inner
        self.arrival = {}
        self.finish = {}

    def __call__(self, ev):
        r = self.inner(ev)
        t = ev.get("time", 0)
        if ev.get("type") == "request":
            self.arrival[ev["task"]["id"]] = t
        for a in (r or []):
            if a and a[0] == "result":
                self.finish[a[1]] = t
        return r

    def mean_delay(self):
        if not self.finish:
            return None
        return sum(self.finish[k] - self.arrival[k] for k in self.finish) / len(self.finish)


def run_mode(events, mode):
    ch = Channel()
    tr = Trace(ch)
    try:
        m = simulate(tr, events, mode)
    finally:
        ch.close()
    m["raw_delay"] = tr.mean_delay()
    m["successes"] = len(tr.finish)
    return m


def save_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fields})


# ---------------------------------------------------------------------------
# 实验 1：到达率 → 按时完成率
# ---------------------------------------------------------------------------
def exp1_arrival_rate(seed=42):
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2", "s3"]
    nodes = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4), rng.randint(1, 12),
                   rng.randint(1, 10)) for i in range(20)]
    reg = [register(a) for a in nodes]
    ntask = 300
    base, t = [], 0.0
    for _ in range(ntask):
        t += rng.expovariate(1.0)              # 基准（λ=1）到达时刻
        base.append(t)
    allow = [rng.randint(12, 60) for _ in range(ntask)]
    sk = [rng.choice(skills) for _ in range(ntask)]
    rows = []
    for lam in [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0, 15.0]:
        ev = list(reg)
        for i in range(ntask):
            at = base[i] / lam
            ev.append(request(task(f"T{i}", sk[i], at + allow[i]), at))
        for mode in MODES:
            m = run_mode(ev, mode)
            rows.append({"rate": lam, "mode": mode, "rate_on_time": m["rate"],
                         "latency_norm": m["latency"], "cost": m["cost"],
                         "fairness": m["fairness"]})
            print("exp1 λ=%.1f %-10s R=%.3f" % (lam, mode, m["rate"]), flush=True)
    save_csv(os.path.join(HERE, "exp1_arrival_rate.csv"), rows,
             ["rate", "mode", "rate_on_time", "latency_norm", "cost", "fairness"])
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    for mode in MODES:
        xs = [r["rate"] for r in rows if r["mode"] == mode]
        ys = [r["rate_on_time"] * 100 for r in rows if r["mode"] == mode]
        ax.plot(xs, ys, "o-", label=LABEL[mode], linewidth=1.6)
    ax.set_xlabel("到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("图1  到达率与按时完成率（20 节点，300 请求，同一随机种子 42）")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig1_arrival_rate.png"), dpi=170)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 实验 2：节点数 → 平均服务时延（成功任务）与成功率
# ---------------------------------------------------------------------------
def exp2_node_count(seed=42):
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2", "s3"]
    pool = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4), rng.randint(1, 12),
                  rng.randint(1, 10)) for i in range(60)]
    ntask = 300
    times, t = [], 0.0
    for _ in range(ntask):
        t += rng.expovariate(0.8)
        times.append(t)
    allow = [rng.randint(12, 60) for _ in range(ntask)]
    sk = [rng.choice(skills) for _ in range(ntask)]
    req = [request(task(f"T{i}", sk[i], times[i] + allow[i]), times[i])
           for i in range(ntask)]
    rows = []
    for n in [4, 8, 12, 16, 20, 24, 32, 40, 60]:
        ev = [register(a) for a in pool[:n]] + req
        for mode in MODES:
            m = run_mode(ev, mode)
            rows.append({"nodes": n, "mode": mode, "raw_delay": m["raw_delay"],
                         "rate_on_time": m["rate"], "successes": m["successes"],
                         "latency_norm": m["latency"], "cost": m["cost"]})
            print("exp2 n=%2d %-10s delay=%s R=%.3f" % (
                n, mode, ("%.2f" % m["raw_delay"]) if m["raw_delay"] is not None else "NA",
                m["rate"]), flush=True)
    save_csv(os.path.join(HERE, "exp2_node_count.csv"), rows,
             ["nodes", "mode", "raw_delay", "rate_on_time", "successes",
              "latency_norm", "cost"])
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.6))
    for mode in MODES:
        sub = [r for r in rows if r["mode"] == mode]
        xs = [r["nodes"] for r in sub]
        ys = [(r["raw_delay"] if r["raw_delay"] is not None else float("nan")) for r in sub]
        axs[0].plot(xs, ys, "o-", label=LABEL[mode])
        axs[1].plot(xs, [r["rate_on_time"] * 100 for r in sub], "o-", label=LABEL[mode])
    axs[0].set_xlabel("节点数（个）")
    axs[0].set_ylabel("成功任务平均服务时延（秒）")
    axs[0].set_title("图2a  节点数与平均服务时延")
    axs[1].set_xlabel("节点数（个）")
    axs[1].set_ylabel("按时完成率（%）")
    axs[1].set_title("图2b  节点数与按时完成率")
    for ax in axs:
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig2_node_count.png"), dpi=170)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 实验 3：故障节点比例 → 完成率
# ---------------------------------------------------------------------------
def exp3_failure(seed=42, fault_time=30.0):
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2", "s3"]
    nodes = [agent(f"A{i}", [skills[i % 4]], rng.randint(1, 4), rng.randint(1, 12),
                   rng.randint(1, 10)) for i in range(20)]
    reg = [register(a) for a in nodes]
    ntask = 300
    times, t = [], 0.0
    for _ in range(ntask):
        t += rng.expovariate(4.0)          # 中高负载：约 4 请求/秒
        times.append(t)
    allow = [rng.randint(12, 60) for _ in range(ntask)]
    sk = [rng.choice(skills) for _ in range(ntask)]
    req = [request(task(f"T{i}", sk[i], times[i] + allow[i]), times[i])
           for i in range(ntask)]
    order = list(range(20))
    rng.shuffle(order)          # 固定一个随机顺序，按比例取前 k 个（嵌套子集，保证曲线可比）
    rows = []
    for frac in [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        k = round(20 * frac)
        offline = [nodes[i]["id"] for i in order[:k]]
        ev = reg + req + [event("offline", fault_time, id=nid) for nid in offline]
        for mode in MODES:
            m = run_mode(ev, mode)
            rows.append({"fault_fraction": frac, "fault_time": fault_time, "mode": mode,
                         "completion_rate": m["rate"], "latency_norm": m["latency"]})
            print("exp3 frac=%.1f %-10s R=%.3f" % (frac, mode, m["rate"]), flush=True)
    save_csv(os.path.join(HERE, "exp3_failure.csv"), rows,
             ["fault_fraction", "fault_time", "mode", "completion_rate", "latency_norm"])
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    for mode in MODES:
        sub = [r for r in rows if r["mode"] == mode]
        ax.plot([r["fault_fraction"] * 100 for r in sub],
                [r["completion_rate"] * 100 for r in sub], "o-", label=LABEL[mode])
    ax.set_xlabel("故障节点比例（%）")
    ax.set_ylabel("按时完成率（%）")
    ax.set_title("图3  故障节点比例与完成率（20 节点，t=30s 离线，300 请求，4 请求/秒）")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig3_failure.png"), dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    exp1_arrival_rate()
    exp2_node_count()
    exp3_failure()
    print("DONE")
