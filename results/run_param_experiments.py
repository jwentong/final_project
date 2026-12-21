import copy
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from channel import Channel
from public_cases import agent, event, register, request, task
from simulator import scenario

MODES = ["static", "random", "round_robin", "least_load", "custom"]


def simulate_raw(send, events, mode="custom"):
    """与 simulator.simulate 一致的离散仿真，额外统计成功任务的原始服务时延（秒）。"""
    send({"type": "reset"})
    pending, live, running, nodes = [], {}, {}, {}
    completed, submitted = set(), {}
    usage, capacity, load = Counter(), Counter(), Counter()
    cost = rejected = serial = now = 0
    raw_latencies = []

    import heapq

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
            enqueue(event("tick", t["deadline"], id=t["id"]), -1)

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
                if (
                    k in running
                    or load[node] >= a["capacity"]
                    or t["skill"] not in a["skills"]
                    or not completed.issuperset(t["deps"])
                    or now >= t["deadline"]
                    or t["target"] not in (None, node)
                ):
                    raise ValueError("非法调度")
                finish = now + a["delay"]
                running[k] = (node, finish)
                load[node] += 1
                cost += a["cost"]
                enqueue(event("done", finish, id=k, agent=node), 0)
                continue

            if args:
                raise ValueError("终态动作只包含动作名和任务编号")

            if op == "result" and kind == "done" and k == key and now < t["deadline"]:
                completed.add(k)
                raw_latencies.append(now - submitted[k])
            elif op == "reject" and k not in running:
                rejected += 1
            elif not (
                (op == "expire" and now >= t["deadline"])
                or (op == "cancelled" and cancelling and k == key)
            ):
                raise ValueError("非法终态")

            if k in running:
                load[running.pop(k)[0]] -= 1
            del live[k]

        if (kind in ("done", "tick") or cancelling) and key in live:
            raise ValueError("未处理回执、超时或取消")

    n, success = len(submitted), len(completed)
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

    return dict(
        rate=success / n if n else 0.0,
        avg_service_delay=(sum(raw_latencies) / len(raw_latencies))
        if raw_latencies
        else None,
        cost=cost / success if success else None,
        fairness=sum(fairness) / max(1, len(fairness)),
        blocked=rejected / n if n else 0.0,
        throughput=success / max(1, now),
        utilization=sum(usage.values()) / max(1, sum(capacity.values())),
    )


def scale_events(base_events, scale):
    """缩放到达时间，并平移截止时间，保持每个任务的允许时长不变。"""
    out = []
    for e in base_events:
        e = copy.deepcopy(e)
        if e["type"] == "request":
            old_t = e["time"]
            new_t = old_t / scale
            e["time"] = new_t
            task_obj = e["task"]
            allowed = task_obj["deadline"] - old_t
            task_obj["deadline"] = new_t + allowed
        else:
            e["time"] = e["time"] / scale
        out.append(e)
    return out


def make_fixed_arrival_scenario(node_count, total, seed=42, arrival_interval_mean=1.0):
    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(max(3, node_count // 5 + 3))]
    nodes = [
        agent(
            f"A{i}",
            [skills[i % len(skills)]],
            rng.randint(1, 4),
            rng.randint(1, 12),
            rng.randint(1, 10),
        )
        for i in range(node_count)
    ]
    events = [register(a) for a in nodes]
    t = 0
    for i in range(total):
        t += max(1, int(rng.expovariate(1.0 / arrival_interval_mean)))
        skill = rng.choice(skills)
        events.append(
            request(task(f"T{i}", skill, t + rng.randint(12, 60), []), t)
        )
    return events, nodes


def make_offline_scenario(node_count, total, ratio, seed=42):
    events, nodes = make_fixed_arrival_scenario(
        node_count, total, seed=seed, arrival_interval_mean=1.5
    )
    req_times = [e["time"] for e in events if e["type"] == "request"]
    max_t = max(req_times) if req_times else 1
    fault_time = max(1, int(max_t * 0.4))
    n_off = int(round(node_count * ratio / 100.0))
    rng = random.Random(seed + 1000)
    chosen = rng.sample(nodes, n_off) if n_off > 0 else []
    for a in chosen:
        events.append(event("offline", fault_time, id=a["id"]))
    return events, fault_time


def calc_p(m):
    R = m["rate"]
    L = m.get("latency")
    C = m.get("cost")
    J = m.get("fairness", 0.0)
    if R <= 0 or C is None:
        return 0.0
    if L is None:
        L = 1.0
    return 0.40 * R + 0.25 * (1 - L) + R * (
        0.20 * min(1, 4 / C) + 0.15 * J
    )


def run_all():
    results = {"arrival_rate": [], "node_count": [], "offline_ratio": [], "strategy_cost": []}

    # 图 1：到达率 vs 按时完成率
    base = scenario(1, 42, 100)
    reqs = [e for e in base if e["type"] == "request"]
    for scale in [0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0]:
        ev = scale_events(base, scale)
        times = [e["time"] for e in ev if e["type"] == "request"]
        if len(times) > 1 and max(times) > min(times):
            arrival_rate = (len(times) - 1) / (max(times) - min(times))
        else:
            arrival_rate = float(len(times))
        for mode in MODES:
            ch = Channel()
            try:
                m = simulate_raw(ch, ev, mode)
                results["arrival_rate"].append(
                    {
                        "scale": scale,
                        "arrival_rate": round(arrival_rate, 4),
                        "mode": mode,
                        "rate": round(m["rate"] * 100, 2),
                        "avg_service_delay": m["avg_service_delay"],
                        "cost": m["cost"],
                    }
                )
                print(
                    f"[图1] scale={scale:<4} rate={arrival_rate:.3f} req/s "
                    f"{mode:11s} 完成率={m['rate']*100:.1f}%"
                )
            finally:
                ch.close()

    # 图 2：节点数 vs 平均服务时延（同时报告成功率）
    for node_count in [4, 8, 12, 16, 20, 30]:
        ev, _ = make_fixed_arrival_scenario(
            node_count, 100, seed=42, arrival_interval_mean=1.0
        )
        for mode in MODES:
            ch = Channel()
            try:
                m = simulate_raw(ch, ev, mode)
                results["node_count"].append(
                    {
                        "node_count": node_count,
                        "mode": mode,
                        "avg_service_delay": m["avg_service_delay"],
                        "rate": round(m["rate"] * 100, 2),
                    }
                )
                print(
                    f"[图2] 节点={node_count:<2} {mode:11s} "
                    f"时延={m['avg_service_delay']}s 成功率={m['rate']*100:.1f}%"
                )
            finally:
                ch.close()

    # 图 3：故障节点比例 vs 完成率
    for ratio in [0, 10, 20, 30, 40, 50]:
        ev, fault_t = make_offline_scenario(20, 200, ratio, seed=42)
        for mode in MODES:
            ch = Channel()
            try:
                m = simulate_raw(ch, ev, mode)
                results["offline_ratio"].append(
                    {
                        "offline_ratio": ratio,
                        "fault_time": fault_t,
                        "mode": mode,
                        "rate": round(m["rate"] * 100, 2),
                        "avg_service_delay": m["avg_service_delay"],
                    }
                )
                print(
                    f"[图3] 故障比例={ratio:<2}% fault_t={fault_t} "
                    f"{mode:11s} 完成率={m['rate']*100:.1f}%"
                )
            finally:
                ch.close()

    # 图 4：策略名称 vs 单位成功任务成本（来自 raw_metrics.json 加权汇总）
    raw_path = ROOT / "results" / "raw_metrics.json"
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    group_sizes = {1: 100, 2: 2000, 3: 400, 4: 400, 5: 500, 6: 300, 7: 400, 8: 600}
    for mode in MODES:
        rows = [r for r in raw if r.get("mode") == mode and "metrics" in r]
        total_success = 0.0
        total_cost = 0.0
        group_costs = []
        for r in rows:
            n = group_sizes.get(r["group"], 100)
            success = r["metrics"]["rate"] * n
            cost = r["metrics"]["cost"]
            if success > 0 and cost is not None:
                total_success += success
                total_cost += cost * success
            group_costs.append(
                {"group": r["group"], "cost": cost, "rate": r["metrics"]["rate"]}
            )
        weighted_cost = total_cost / total_success if total_success > 0 else None
        results["strategy_cost"].append(
            {
                "mode": mode,
                "weighted_cost": weighted_cost,
                "group_costs": group_costs,
            }
        )
        print(
            f"[图4] {mode:11s} 加权单位成功成本="
            f"{'无可用数据' if weighted_cost is None else f'{weighted_cost:.2f}'}"
        )

    out = ROOT / "results" / "param_results.json"
    out.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"已写入 {out}")
    return results


def generate_charts(results):
    # 尝试 matplotlib，可用则导出 PNG + SVG；不可用则纯 SVG
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        plt.rcParams["font.sans-serif"] = [
            "Microsoft YaHei",
            "SimHei",
            "Arial Unicode MS",
            "DejaVu Sans",
        ]
        plt.rcParams["axes.unicode_minus"] = False
        has_mpl = True
    except Exception:
        plt = None
        has_mpl = False

    out_dir = ROOT / "results"

    def save_fig(fig, stem):
        fig.savefig(out_dir / f"{stem}.png", dpi=150, bbox_inches="tight")
        fig.savefig(out_dir / f"{stem}.svg", bbox_inches="tight")

    if has_mpl:
        # 图1
        fig, ax = plt.subplots(figsize=(8, 5))
        for mode in MODES:
            rows = sorted(
                [r for r in results["arrival_rate"] if r["mode"] == mode],
                key=lambda x: x["arrival_rate"],
            )
            ax.plot(
                [r["arrival_rate"] for r in rows],
                [r["rate"] for r in rows],
                marker="o",
                label=mode,
            )
        ax.set_xlabel("到达率 (请求/秒)")
        ax.set_ylabel("按时完成率 (%)")
        ax.set_title("到达率 vs 按时完成率（截止时间随到达时间平移）")
        ax.set_ylim(0, 105)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend()
        save_fig(fig, "fig1_arrival_rate")
        plt.close(fig)

        # 图2：两个子图，时延 + 成功率
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 7), sharex=True)
        for mode in MODES:
            rows = sorted(
                [r for r in results["node_count"] if r["mode"] == mode],
                key=lambda x: x["node_count"],
            )
            xs = [r["node_count"] for r in rows]
            ys_delay = [
                r["avg_service_delay"] if r["avg_service_delay"] is not None else 0
                for r in rows
            ]
            ys_rate = [r["rate"] for r in rows]
            ax1.plot(xs, ys_delay, marker="o", label=mode)
            ax2.plot(xs, ys_rate, marker="s", label=mode)
        ax1.set_ylabel("平均服务时延 (秒)")
        ax1.set_title("节点数 vs 平均服务时延（成功任务交付时刻-到达时刻均值）")
        ax1.grid(True, linestyle="--", alpha=0.4)
        ax1.legend(fontsize=8)
        ax2.set_xlabel("节点数 (个)")
        ax2.set_ylabel("成功率 (%)")
        ax2.set_ylim(0, 105)
        ax2.grid(True, linestyle="--", alpha=0.4)
        save_fig(fig, "fig2_node_latency")
        plt.close(fig)

        # 图3
        fig, ax = plt.subplots(figsize=(8, 5))
        for mode in MODES:
            rows = sorted(
                [r for r in results["offline_ratio"] if r["mode"] == mode],
                key=lambda x: x["offline_ratio"],
            )
            ax.plot(
                [r["offline_ratio"] for r in rows],
                [r["rate"] for r in rows],
                marker="o",
                label=mode,
            )
        ax.set_xlabel("故障节点比例 (%)")
        ax.set_ylabel("完成率 (%)")
        ax.set_title("故障节点比例 vs 完成率（固定业务请求与故障时刻）")
        ax.set_ylim(0, 105)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend()
        save_fig(fig, "fig3_offline_rate")
        plt.close(fig)

        # 图4
        fig, ax = plt.subplots(figsize=(8, 5))
        rows = results["strategy_cost"]
        names = [r["mode"] for r in rows]
        vals = [r["weighted_cost"] if r["weighted_cost"] is not None else 0 for r in rows]
        bars = ax.bar(names, vals, color=["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"])
        for bar, r in zip(bars, rows):
            txt = (
                "无可用数据"
                if r["weighted_cost"] is None
                else f"{r['weighted_cost']:.2f}"
            )
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height(),
                txt,
                ha="center",
                va="bottom",
                fontsize=9,
            )
        ax.set_xlabel("策略名称")
        ax.set_ylabel("单位成功任务成本")
        ax.set_title("策略名称 vs 单位成功任务成本（8 类场景加权）")
        ax.grid(True, axis="y", linestyle="--", alpha=0.4)
        save_fig(fig, "fig4_strategy_cost")
        plt.close(fig)

    # 无论 matplotlib 是否可用，都生成 HTML 索引（内嵌 SVG 数据也可直接打开）
    html_lines = ["<!doctype html><meta charset='utf-8'><title>AgentSwitch 实验图</title>",
                  "<h1>AgentSwitch 实验对照图</h1>",
                  "<p>若未生成 PNG，请直接查看以下 SVG 或在浏览器中打印/截图插入 Word。</p>"]
    for stem, title in [
        ("fig1_arrival_rate", "图1 到达率 vs 按时完成率"),
        ("fig2_node_latency", "图2 节点数 vs 平均服务时延（含成功率）"),
        ("fig3_offline_rate", "图3 故障节点比例 vs 完成率"),
        ("fig4_strategy_cost", "图4 策略名称 vs 单位成功任务成本"),
    ]:
        svg_path = out_dir / f"{stem}.svg"
        html_lines.append(f"<h2>{title}</h2>")
        if svg_path.exists():
            html_lines.append(svg_path.read_text(encoding="utf-8"))
        elif (out_dir / f"{stem}.png").exists():
            html_lines.append(f"<img src='{stem}.png' style='max-width:900px'>")
    (out_dir / "figures.html").write_text("\n".join(html_lines), encoding="utf-8")
    print(f"图表与索引已生成：{out_dir}")


if __name__ == "__main__":
    results = run_all()
    generate_charts(results)