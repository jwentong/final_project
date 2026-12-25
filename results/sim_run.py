"""
AgentSwitch 对照实验脚本

按 PRD 第三阶段要求，固定业务输入与随机种子，分别运行四种调度策略
（random / round_robin / least_load / custom），产出四组原始数据与四张图。

    python results/sim_run.py              # 跑全部实验并画图
    python results/sim_run.py --quick      # 小样本自检，只打印表格

输出：
    results/arrival_rate.csv   到达率 -> 按时完成率
    results/node_count.csv     节点数 -> 平均服务时延（秒）与成功率
    results/offline_ratio.csv  故障节点比例 -> 完成率
    results/strategy_cost.csv  策略 -> 单位成功任务成本
    results/fig1_arrival_rate.png ... fig4_strategy_cost.png
"""
import argparse
import csv
import os
import random
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import simulate  # noqa: E402
from student import Switch  # noqa: E402

POLICIES = ("random", "round_robin", "least_load", "custom")
RESULTS = os.path.join(ROOT, "results")


class Recorder:
    """把事件转给同一个 Switch 实例，并按 PRD 口径统计端到端服务时延（秒）：
    成功任务的交付时刻减到达时刻（含排队等待）。"""

    def __init__(self):
        self.sw = Switch()
        self.arrived = {}
        self.latencies = []

    def __call__(self, ev):
        kind = ev["type"]
        if kind == "reset":
            self.sw = Switch()
            self.arrived = {}
            self.latencies = []
            return []
        if kind == "snapshot":
            return self.sw.snapshot()
        now = ev.get("time", 0)
        if kind == "request":
            self.arrived[ev["task"]["id"]] = now
        actions = self.sw.step(ev)
        for act in actions:
            op, tid = act[0], act[1]
            if op == "result":
                if tid in self.arrived:
                    self.latencies.append(now - self.arrived.pop(tid))
            elif op in ("expire", "cancelled", "reject"):
                self.arrived.pop(tid, None)
        return actions

    @property
    def mean_latency(self):
        return statistics.fmean(self.latencies) if self.latencies else float("nan")


def build(seed=42, nodes=8, rate=0.5, size=300, allowed=20, offline_frac=0.0,
          offline_at=15, deps_every=0, skills=("s0", "s1", "s2"),
          cap=(1, 3), delay=(1, 6), cost=(1, 10), offline_count=None):
    """构造固定业务输入：节点表 + 请求序列（到达间隔服从指数分布）。"""
    rng = random.Random(seed)
    # 能力按轮转分配，保证每种能力至少有一个节点，避免“无路由”掩盖调度差异
    pool_size = min(len(skills), nodes)
    pool_skills = list(skills)[:pool_size]
    # 先按固定顺序生成 16 个候选节点再截断，使不同节点数的实验共享同一批节点
    # （节点池嵌套），这样节点数增加带来的趋势不被重新抽样掩盖。
    pool_all = [agent(f"A{i}", [pool_skills[i % pool_size]], rng.randint(*cap),
                      rng.randint(*delay), rng.randint(*cost))
                for i in range(max(16, nodes))]
    pool = pool_all[:nodes]
    events = [register(a) for a in pool]
    clock = 0.0
    for i in range(size):
        clock += rng.expovariate(rate) if rate > 0 else 1.0
        deps = []
        if deps_every and i % deps_every == deps_every - 1:
            deps = [f"T{i-2}", f"T{i-1}"]
        events.append(request(task(f"T{i}", rng.choice(pool_skills), clock + allowed, deps),
                              int(clock)))
    if offline_count is None and offline_frac > 0:
        offline_count = max(1, round(nodes * offline_frac))
    if offline_count:
        for a in rng.sample(pool, min(offline_count, nodes)):
            events.append(event("offline", offline_at, id=a["id"]))
    return events


def run(events, mode):
    rec = Recorder()
    m = simulate(rec, events, mode)
    return dict(rate=m["rate"], latency=rec.mean_latency,
                norm_latency=m["latency"], cost=m["cost"],
                fairness=m["fairness"], blocked=m["blocked"])


def write_csv(name, fieldnames, rows):
    path = os.path.join(RESULTS, name)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else
                            round(r[k], 4) if isinstance(r.get(k), float) else r.get(k))
                        for k in fieldnames})
    print(f"  写出 {os.path.relpath(path, ROOT)}（{len(rows)} 行）")


def exp_arrival(quick=False):
    """图1：横轴到达率，纵轴按时完成率。截止时间随到达时刻平移，允许时长固定 8 秒。

    节点耗时为 1~10 秒且互不相同，因此“选谁来执行”直接决定能否按时交付。
    """
    rates = [0.6, 1.2, 1.8] if quick else [0.3, 0.6, 0.9, 1.2, 1.5, 1.8, 2.2, 2.6]
    rows = []
    for rate in rates:
        for mode in POLICIES:
            events = build(rate=rate, nodes=8, size=160 if quick else 320, allowed=8,
                           cap=(1, 3), delay=(1, 10), cost=(1, 10))
            m = run(events, mode)
            rows.append(dict(arrival_rate=rate, policy=mode,
                             completion_pct=m["rate"] * 100, **m))
    write_csv("arrival_rate.csv",
              ["arrival_rate", "policy", "completion_pct", "rate", "latency",
               "norm_latency", "cost", "fairness", "blocked"], rows)
    return rows


def exp_nodes(quick=False):
    """图2：横轴节点数，纵轴平均服务时延（秒），同时报告按时完成率。"""
    counts = [2, 4, 8, 12] if quick else [2, 4, 6, 8, 10, 12, 16]
    rows = []
    for n in counts:
        for mode in POLICIES:
            # 负载固定：到达率 1.2 请求/秒，允许 10 秒；节点数决定排队程度与可选节点质量
            events = build(nodes=n, rate=1.2, size=160 if quick else 320, allowed=10,
                           cap=(1, 3), delay=(1, 10), cost=(1, 10))
            m = run(events, mode)
            rows.append(dict(nodes=n, policy=mode, mean_latency_s=m["latency"],
                             success_pct=m["rate"] * 100, **m))
    write_csv("node_count.csv",
              ["nodes", "policy", "mean_latency_s", "success_pct", "rate",
               "norm_latency", "cost", "fairness", "blocked"], rows)
    return rows


def exp_offline(quick=False):
    """图3：横轴故障节点比例，纵轴完成率。业务请求固定，故障时刻固定在第 12 秒。

    6 个节点，逐个增加下线节点数（0~4 个），保证横轴取到互不相同的比例。
    """
    counts = [0, 1, 3] if quick else [0, 1, 2, 3, 4]
    rows = []
    for off in counts:
        frac = off / 6
        for mode in POLICIES:
            # 业务请求与故障时刻固定，只改变下线节点数量
            events = build(nodes=6, rate=0.8, size=160 if quick else 300, allowed=10,
                           cap=(1, 3), delay=(1, 10), cost=(1, 10),
                           offline_count=off, offline_at=12)
            m = run(events, mode)
            rows.append(dict(offline_frac=frac * 100, offline_nodes=off, policy=mode,
                             completion_pct=m["rate"] * 100, **m))
    write_csv("offline_ratio.csv",
              ["offline_frac", "offline_nodes", "policy", "completion_pct", "rate",
               "latency", "norm_latency", "cost", "fairness", "blocked"], rows)
    return rows


def exp_cost(quick=False):
    """图4：横轴策略，纵轴单位成功任务成本（总派发费用 / 按时成功数）。"""
    # 混合业务：随机能力需求 + 每 4 个请求带一次并行汇合依赖 + 四分之一节点中途下线
    rows = []
    for mode in POLICIES:
        events = build(nodes=10, rate=1.0, size=240 if quick else 600, allowed=12,
                       cap=(1, 3), delay=(1, 10), cost=(1, 10),
                       offline_frac=0.25, offline_at=20, deps_every=4)
        m = run(events, mode)
        rows.append(dict(policy=mode, cost_per_success=m["cost"],
                         completion_pct=m["rate"] * 100, **m))
    write_csv("strategy_cost.csv",
              ["policy", "cost_per_success", "completion_pct", "rate", "latency",
               "norm_latency", "cost", "fairness", "blocked"], rows)
    return rows


def plot(rows1, rows2, rows3, rows4):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("未安装 matplotlib，跳过绘图（数据已在 results/*.csv）")
        return
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    label = {"random": "random（种子42）", "round_robin": "round_robin",
             "least_load": "least_load", "custom": "custom（本实现）"}
    style = {"random": "o-.", "round_robin": "s--", "least_load": "^-", "custom": "D-"}
    colors = {"random": "#8c8c8c", "round_robin": "#c9a227",
              "least_load": "#2f7ab5", "custom": "#b5343a"}

    def draw(fname, rows, xkey, ykey, xlabel, ylabel, title, pct=True):
        fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)
        for mode in POLICIES:
            pts = sorted((r[xkey], r[ykey]) for r in rows if r["policy"] == mode)
            ax.plot([p[0] for p in pts], [p[1] for p in pts],
                    style[mode], color=colors[mode], label=label[mode],
                    linewidth=1.8, markersize=5)
        if pct:
            ax.set_ylim(0, 105)
        ax.set_xlabel(xlabel, fontsize=11)
        ax.set_ylabel(ylabel, fontsize=11)
        ax.set_title(title, fontsize=12)
        ax.grid(alpha=.3, linestyle=":")
        ax.legend(fontsize=9, loc="best")
        fig.tight_layout()
        out = os.path.join(RESULTS, fname)
        fig.savefig(out)
        plt.close(fig)
        print(f"  写出 {os.path.relpath(out, ROOT)}")

    draw("fig1_arrival_rate.png", rows1, "arrival_rate", "completion_pct",
         "到达率（请求/秒）", "按时完成率（%）", "图1 到达率对按时完成率的影响")

    # 图2 双面板：左为平均服务时延，右为按时完成率（PRD 要求同时报告成功率）
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.2), dpi=160)
    for mode in POLICIES:
        pts = sorted((r["nodes"], r["mean_latency_s"]) for r in rows2 if r["policy"] == mode)
        ax1.plot([p[0] for p in pts], [p[1] for p in pts], style[mode],
                 color=colors[mode], label=label[mode], linewidth=1.8, markersize=5)
        pr = sorted((r["nodes"], r["success_pct"]) for r in rows2 if r["policy"] == mode)
        ax2.plot([p[0] for p in pr], [p[1] for p in pr], style[mode],
                 color=colors[mode], label=label[mode], linewidth=1.8, markersize=5)
    ax1.set_xlabel("节点数（个）", fontsize=11)
    ax1.set_ylabel("平均服务时延（秒）", fontsize=11)
    ax1.set_title("(a) 平均服务时延", fontsize=11)
    ax1.grid(alpha=.3, linestyle=":")
    ax1.legend(fontsize=9)
    ax2.set_xlabel("节点数（个）", fontsize=11)
    ax2.set_ylabel("按时完成率（%）", fontsize=11)
    ax2.set_ylim(0, 105)
    ax2.set_title("(b) 按时完成率", fontsize=11)
    ax2.grid(alpha=.3, linestyle=":")
    fig.suptitle("图2 节点数对时延与完成率的影响（到达率 1.2 请求/秒，允许 10 秒）", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out = os.path.join(RESULTS, "fig2_node_count.png")
    fig.savefig(out)
    plt.close(fig)
    print(f"  写出 {os.path.relpath(out, ROOT)}")

    # 图3 双面板：左为完成率，右为单位成功成本；故障场景下策略差异主要体现在成本
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.2), dpi=160)
    for mode in POLICIES:
        pts = sorted((r["offline_frac"], r["completion_pct"]) for r in rows3 if r["policy"] == mode)
        ax1.plot([p[0] for p in pts], [p[1] for p in pts], style[mode],
                 color=colors[mode], label=label[mode], linewidth=1.8, markersize=5)
        pr = sorted((r["offline_frac"], (r["cost"] or 0)) for r in rows3 if r["policy"] == mode)
        ax2.plot([p[0] for p in pr], [p[1] for p in pr], style[mode],
                 color=colors[mode], label=label[mode], linewidth=1.8, markersize=5)
    ax1.set_xlabel("故障节点比例（%）", fontsize=11)
    ax1.set_ylabel("完成率（%）", fontsize=11)
    ax1.set_ylim(0, 105)
    ax1.set_title("(a) 完成率", fontsize=11)
    ax1.grid(alpha=.3, linestyle=":")
    ax1.legend(fontsize=9)
    ax2.set_xlabel("故障节点比例（%）", fontsize=11)
    ax2.set_ylabel("单位成功任务成本（费用/件）", fontsize=11)
    ax2.set_title("(b) 单位成功任务成本", fontsize=11)
    ax2.grid(alpha=.3, linestyle=":")
    fig.suptitle("图3 故障节点比例对完成率与成本的影响（6 节点，故障时刻第 12 秒）", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out = os.path.join(RESULTS, "fig3_offline_ratio.png")
    fig.savefig(out)
    plt.close(fig)
    print(f"  写出 {os.path.relpath(out, ROOT)}")

    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)
    xs = [label[r["policy"]] for r in rows4]
    ys = [r["cost_per_success"] if r["cost_per_success"] is not None else 0 for r in rows4]
    bars = ax.bar(xs, ys, color=[colors[r["policy"]] for r in rows4], width=.55)
    for b, r in zip(bars, rows4):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{b.get_height():.2f}",
                ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("调度策略", fontsize=11)
    ax.set_ylabel("单位成功任务成本（费用/件）", fontsize=11)
    ax.set_title("图4 各策略单位成功任务成本（混合业务，种子42）", fontsize=12)
    ax.grid(axis="y", alpha=.3, linestyle=":")
    fig.tight_layout()
    out = os.path.join(RESULTS, "fig4_strategy_cost.png")
    fig.savefig(out)
    plt.close(fig)
    print(f"  写出 {os.path.relpath(out, ROOT)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="小样本自检")
    args = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    print("实验1 到达率 -> 按时完成率")
    r1 = exp_arrival(args.quick)
    print("实验2 节点数 -> 平均服务时延")
    r2 = exp_nodes(args.quick)
    print("实验3 故障比例 -> 完成率")
    r3 = exp_offline(args.quick)
    print("实验4 策略 -> 单位成功成本")
    r4 = exp_cost(args.quick)
    plot(r1, r2, r3, r4)

    print("\n关键结论")
    for tag, rows, yk, better in (("到达率", r1, "completion_pct", max),
                                  ("节点数", r2, "mean_latency_s", min),
                                  ("故障比例", r3, "completion_pct", max)):
        usable = [r for r in rows if r.get(yk) is not None and r[yk] == r[yk]]
        if usable:
            best = better(usable, key=lambda r: r[yk])
            print(f"  {tag}: 最优 {best['policy']} = {best[yk]:.3f}")
    for r in r4:
        c = r["cost_per_success"]
        print(f"  {r['policy']:12s} 单位成功成本 {c if c is None else round(c, 3)}"
              f"  完成率 {r['rate']*100:.1f}%")


if __name__ == "__main__":
    main()
