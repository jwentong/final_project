#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AgentSwitch 对照实验脚本
- 固定业务输入与随机种子 42
- 比较 static / random / round_robin / least_load / custom
- 输出 results/data/*.csv、results/figures/*、results/EXPERIMENT_SUMMARY.md
"""

import csv
import heapq
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from student import Switch

SEED = 42
STRATEGIES = ["static", "random", "round_robin", "least_load", "custom"]

DATA_DIR = Path(__file__).resolve().parent / "data"
FIG_DIR = Path(__file__).resolve().parent / "figures"
DATA_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL = True
except Exception:
    HAS_MPL = False


def make_nodes(n):
    nodes = []
    for i in range(n):
        nid = chr(ord("A") + i)
        nodes.append({
            "id": nid,
            "skills": ["math"],
            "capacity": 1,
            "delay": round(1.0 + (i % 3) * 0.5, 2),  # 1.0 / 1.5 / 2.0
            "cost": round(1.0 + (i % 4) * 0.5, 2),    # 1.0 / 1.5 / 2.0 / 2.5
        })
    return nodes


def run_scenario(mode, nodes, requests, offline_plan=None):
    """
    驱动单个 Switch 实例完成一次仿真。
    请求字段：id, skill, deadline, deps, target, arrival
    offline_plan: [(time, [node_id, ...]), ...]
    """
    sw = Switch()
    node_by_id = {n["id"]: n for n in nodes}

    # 初始注册（在业务请求之前）
    for node in nodes:
        sw.step({
            "type": "register",
            "time": 0,
            "mode": mode,
            "agent": node,
        })

    arrival_by_tid = {r["id"]: r["arrival"] for r in requests}
    deadline_by_tid = {r["id"]: r["deadline"] for r in requests}

    pq = []
    seq = 0

    for r in requests:
        arr = round(float(r["arrival"]), 6)
        dl = round(float(r["deadline"]), 6)
        req_ev = {
            "type": "request",
            "time": arr,
            "mode": mode,
            "task": {
                "id": r["id"],
                "skill": r["skill"],
                "deadline": r["deadline"],
                "deps": list(r.get("deps") or []),
                "target": r.get("target"),
            },
        }
        # 其他输入优先级 2
        heapq.heappush(pq, (arr, 2, seq, req_ev))
        seq += 1

        # 截止时刻 tick 优先级 0（同刻先处理到期）
        tick_ev = {"type": "tick", "time": dl, "mode": mode}
        heapq.heappush(pq, (dl, 0, seq, tick_ev))
        seq += 1

    for t, nids in (offline_plan or []):
        t = round(float(t), 6)
        for nid in nids:
            off_ev = {"type": "offline", "time": t, "mode": mode, "id": nid}
            heapq.heappush(pq, (t, 2, seq, off_ev))
            seq += 1

    completed_at = {}
    total_cost = 0.0
    total_dispatches = 0
    expired_cnt = 0
    rejected_cnt = 0
    cancelled_cnt = 0

    while pq:
        t, prio, _, ev = heapq.heappop(pq)
        actions = sw.step(ev)
        if not isinstance(actions, list):
            actions = []

        for act in actions:
            if not isinstance(act, list) or not act:
                continue
            kind = act[0]
            if kind == "start":
                tid, nid = act[1], act[2]
                total_dispatches += 1
                node = node_by_id.get(nid)
                if node is not None:
                    total_cost += float(node.get("cost", 0))
                    finish_t = round(t + float(node.get("delay", 0)), 6)
                    done_ev = {
                        "type": "done",
                        "time": finish_t,
                        "mode": mode,
                        "id": tid,
                        "agent": nid,
                    }
                    # 完成回执优先级 1
                    heapq.heappush(pq, (finish_t, 1, seq, done_ev))
                    seq += 1
            elif kind == "result":
                tid = act[1]
                if tid not in completed_at:
                    completed_at[tid] = t
            elif kind == "expire":
                expired_cnt += 1
            elif kind == "reject":
                rejected_cnt += 1
            elif kind == "cancelled":
                cancelled_cnt += 1

    on_time = []
    delays = []
    for tid, ctime in completed_at.items():
        dl = deadline_by_tid.get(tid)
        if dl is not None and ctime < dl:
            on_time.append(tid)
            delays.append(ctime - arrival_by_tid[tid])

    n_req = len(requests)
    n_success = len(on_time)
    success_rate = (n_success / n_req * 100.0) if n_req else 0.0
    avg_delay = (sum(delays) / len(delays)) if delays else None
    unit_cost = (total_cost / n_success) if n_success > 0 else None

    return {
        "mode": mode,
        "requests": n_req,
        "success_on_time": n_success,
        "success_rate_pct": round(success_rate, 4),
        "avg_delivery_delay_s": None if avg_delay is None else round(avg_delay, 4),
        "total_cost": round(total_cost, 4),
        "unit_cost_per_success": None if unit_cost is None else round(unit_cost, 4),
        "dispatches": total_dispatches,
        "expired": expired_cnt,
        "rejected": rejected_cnt,
        "cancelled": cancelled_cnt,
    }


def make_requests_arrival_rate(rate, count=200, slack=12.0):
    reqs = []
    for i in range(count):
        arr = round(i / rate, 6)
        reqs.append({
            "id": f"T{i+1}",
            "skill": "math",
            "deadline": round(arr + slack, 6),
            "deps": [],
            "target": None,
            "arrival": arr,
        })
    return reqs


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


# ---------------- 绘图（matplotlib 或 SVG 回退） ----------------

PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"]


def _save_line_svg(path, title, xlabel, ylabel, x_ticks, series, y_range=None):
    # series: [(name, [(x, y), ...]), ...]
    W, H = 760, 460
    ml, mr, mt, mb = 70, 130, 50, 65
    pw, ph = W - ml - mr, H - mt - mb

    all_y = [y for _, pts in series for _, y in pts if y is not None]
    if y_range is None:
        ymin = 0.0 if all_y and min(all_y) >= 0 else (min(all_y) if all_y else 0.0)
        ymax = max(all_y) if all_y else 1.0
        if ymax == ymin:
            ymax = ymin + 1.0
        pad = (ymax - ymin) * 0.08
        ymin = max(0.0, ymin - pad) if ymin >= 0 else ymin - pad
        ymax = ymax + pad
    else:
        ymin, ymax = y_range

    xs = [float(x) for x in x_ticks]
    xmin, xmax = min(xs), max(xs)
    if xmax == xmin:
        xmax = xmin + 1.0

    def sx(x):
        return ml + (float(x) - xmin) / (xmax - xmin) * pw

    def sy(y):
        return mt + ph - (float(y) - ymin) / (ymax - ymin) * ph

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        f'<text x="{ml + pw/2}" y="28" text-anchor="middle" font-size="16" font-weight="bold" fill="#111827">{title}</text>',
        f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#374151" stroke-width="1.5"/>',
        f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" stroke="#374151" stroke-width="1.5"/>',
    ]

    # y grid & ticks
    for i in range(6):
        yv = ymin + (ymax - ymin) * i / 5.0
        py = sy(yv)
        parts.append(f'<line x1="{ml}" y1="{py:.2f}" x2="{ml+pw}" y2="{py:.2f}" stroke="#e5e7eb" stroke-width="1"/>')
        parts.append(f'<text x="{ml-8}" y="{py+4:.2f}" text-anchor="end" font-size="12" fill="#374151">{yv:.2f}</text>')

    # x ticks
    for x in x_ticks:
        px = sx(x)
        parts.append(f'<line x1="{px:.2f}" y1="{mt+ph}" x2="{px:.2f}" y2="{mt+ph+5}" stroke="#374151" stroke-width="1"/>')
        parts.append(f'<text x="{px:.2f}" y="{mt+ph+20}" text-anchor="middle" font-size="12" fill="#374151">{x}</text>')

    # axis labels
    parts.append(f'<text x="{ml+pw/2}" y="{H-12}" text-anchor="middle" font-size="13" fill="#111827">{xlabel}</text>')
    parts.append(f'<text x="18" y="{mt+ph/2}" text-anchor="middle" font-size="13" fill="#111827" transform="rotate(-90 18 {mt+ph/2})">{ylabel}</text>')

    # series
    for idx, (name, pts) in enumerate(series):
        color = PALETTE[idx % len(PALETTE)]
        valid = [(sx(x), sy(y)) for x, y in pts if y is not None]
        if len(valid) >= 2:
            d = " ".join(f"{'M' if i == 0 else 'L'}{px:.2f},{py:.2f}" for i, (px, py) in enumerate(valid))
            parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        for px, py in valid:
            parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="3.5" fill="{color}"/>')
        # legend
        ly = mt + 15 + idx * 22
        lx = ml + pw + 16
        parts.append(f'<line x1="{lx}" y1="{ly}" x2="{lx+22}" y2="{ly}" stroke="{color}" stroke-width="2.5"/>')
        parts.append(f'<circle cx="{lx+11}" cy="{ly}" r="3" fill="{color}"/>')
        parts.append(f'<text x="{lx+28}" y="{ly+4}" font-size="12" fill="#111827">{name}</text>')

    parts.append("</svg>")
    Path(path).write_text("\n".join(parts), encoding="utf-8")


def _save_bar_svg(path, title, xlabel, ylabel, labels, values):
    # values: list of float or None
    W, H = 760, 460
    ml, mr, mt, mb = 70, 40, 50, 75
    pw, ph = W - ml - mr, H - mt - mb
    valid = [v for v in values if v is not None]
    ymax = max(valid) if valid else 1.0
    if ymax <= 0:
        ymax = 1.0
    ymax *= 1.15

    def sy(y):
        return mt + ph - (float(y) / ymax) * ph

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        f'<text x="{ml+pw/2}" y="28" text-anchor="middle" font-size="16" font-weight="bold" fill="#111827">{title}</text>',
        f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#374151" stroke-width="1.5"/>',
        f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" stroke="#374151" stroke-width="1.5"/>',
    ]

    for i in range(6):
        yv = ymax * i / 5.0
        py = sy(yv)
        parts.append(f'<line x1="{ml}" y1="{py:.2f}" x2="{ml+pw}" y2="{py:.2f}" stroke="#e5e7eb" stroke-width="1"/>')
        parts.append(f'<text x="{ml-8}" y="{py+4:.2f}" text-anchor="end" font-size="12" fill="#374151">{yv:.2f}</text>')

    n = len(labels)
    slot = pw / max(1, n)
    bw = slot * 0.55

    for i, (lab, v) in enumerate(zip(labels, values)):
        cx = ml + slot * (i + 0.5)
        color = PALETTE[i % len(PALETTE)]
        if v is None:
            parts.append(f'<text x="{cx:.2f}" y="{mt+ph-12}" text-anchor="middle" font-size="12" fill="#d62728">无可用数据</text>')
        else:
            py = sy(v)
            parts.append(f'<rect x="{cx-bw/2:.2f}" y="{py:.2f}" width="{bw:.2f}" height="{mt+ph-py:.2f}" fill="{color}" opacity="0.85"/>')
            parts.append(f'<text x="{cx:.2f}" y="{py-6:.2f}" text-anchor="middle" font-size="12" fill="#111827">{v:.3f}</text>')
        parts.append(f'<text x="{cx:.2f}" y="{mt+ph+20}" text-anchor="middle" font-size="12" fill="#374151">{lab}</text>')

    parts.append(f'<text x="{ml+pw/2}" y="{H-12}" text-anchor="middle" font-size="13" fill="#111827">{xlabel}</text>')
    parts.append(f'<text x="18" y="{mt+ph/2}" text-anchor="middle" font-size="13" fill="#111827" transform="rotate(-90 18 {mt+ph/2})">{ylabel}</text>')
    parts.append("</svg>")
    Path(path).write_text("\n".join(parts), encoding="utf-8")


def save_line_chart(filename_base, title, xlabel, ylabel, x_ticks, series):
    png_path = FIG_DIR / f"{filename_base}.png"
    svg_path = FIG_DIR / f"{filename_base}.svg"

    if HAS_MPL:
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
        plt.figure(figsize=(8, 4.8))
        for name, pts in series:
            xs = [x for x, y in pts if y is not None]
            ys = [y for x, y in pts if y is not None]
            plt.plot(xs, ys, marker="o", linewidth=2, label=name)
        plt.title(title)
        plt.xlabel(xlabel)
        plt.ylabel(ylabel)
        plt.xticks(x_ticks)
        plt.grid(True, linestyle="--", alpha=0.4)
        plt.legend()
        plt.tight_layout()
        plt.savefig(png_path, dpi=160)
        plt.close()
    else:
        _save_line_svg(svg_path, title, xlabel, ylabel, x_ticks, series)


def save_bar_chart(filename_base, title, xlabel, ylabel, labels, values):
    png_path = FIG_DIR / f"{filename_base}.png"
    svg_path = FIG_DIR / f"{filename_base}.svg"

    if HAS_MPL:
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
        plt.figure(figsize=(8, 4.8))
        plot_vals = [v if v is not None else 0 for v in values]
        bars = plt.bar(labels, plot_vals, color=[PALETTE[i % len(PALETTE)] for i in range(len(labels))])
        for i, v in enumerate(values):
            if v is None:
                plt.text(i, 0.05, "无可用数据", ha="center", va="bottom", color="red", fontsize=10)
            else:
                plt.text(i, v, f"{v:.3f}", ha="center", va="bottom", fontsize=10)
        plt.title(title)
        plt.xlabel(xlabel)
        plt.ylabel(ylabel)
        plt.grid(True, axis="y", linestyle="--", alpha=0.4)
        plt.tight_layout()
        plt.savefig(png_path, dpi=160)
        plt.close()
    else:
        _save_bar_svg(svg_path, title, xlabel, ylabel, labels, values)


def main():
    summary_lines = []
    summary_lines.append("# AgentSwitch 对照实验总结\n")
    summary_lines.append(f"- 随机种子：{SEED}")
    summary_lines.append(f"- 对比策略：{', '.join(STRATEGIES)}")
    summary_lines.append(f"- 绘图后端：{'matplotlib PNG' if HAS_MPL else '内置 SVG（未安装 matplotlib）'}\n")

    # ---------- 实验 1：到达率 -> 按时完成率 ----------
    rates = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0]
    nodes = make_nodes(4)
    exp1_rows = []
    exp1_by_mode = {m: [] for m in STRATEGIES}

    for mode in STRATEGIES:
        for rate in rates:
            reqs = make_requests_arrival_rate(rate, count=200, slack=12.0)
            res = run_scenario(mode, nodes, reqs, offline_plan=[])
            row = {
                "strategy": mode,
                "arrival_rate_req_per_s": rate,
                "requests": res["requests"],
                "success_on_time": res["success_on_time"],
                "success_rate_pct": res["success_rate_pct"],
                "avg_delivery_delay_s": res["avg_delivery_delay_s"],
                "total_cost": res["total_cost"],
                "unit_cost_per_success": res["unit_cost_per_success"],
                "dispatches": res["dispatches"],
            }
            exp1_rows.append(row)
            exp1_by_mode[mode].append((rate, res["success_rate_pct"]))

    write_csv(
        DATA_DIR / "exp1_arrival_rate.csv",
        exp1_rows,
        ["strategy", "arrival_rate_req_per_s", "requests", "success_on_time",
         "success_rate_pct", "avg_delivery_delay_s", "total_cost",
         "unit_cost_per_success", "dispatches"],
    )
    save_line_chart(
        "fig1_arrival_rate_completion",
        "图1 到达率 vs 按时完成率（4节点，允许时长12s，200请求）",
        "到达率（请求/秒）",
        "按时完成率（%）",
        rates,
        [(m, exp1_by_mode[m]) for m in STRATEGIES],
    )

    # 引用一组实测数据解释趋势
    c_high = [r for r in exp1_rows if r["strategy"] == "custom" and r["arrival_rate_req_per_s"] == 4.0][0]
    c_low = [r for r in exp1_rows if r["strategy"] == "custom" and r["arrival_rate_req_per_s"] == 0.5][0]
    summary_lines.append("## 图1 到达率 vs 按时完成率\n")
    summary_lines.append(
        f"- 实测数据：custom 策略在到达率 0.5 请求/秒时按时完成率为 "
        f"{c_low['success_rate_pct']:.2f}%，在 4.0 请求/秒时降至 {c_high['success_rate_pct']:.2f}%。"
        f"随着到达率升高，4 个容量为 1 的节点逐渐饱和，排队时延增加，超过允许时长 12s 的任务无法按时交付，因此完成率下降。\n"
    )

    # ---------- 实验 2：节点数 -> 平均服务时延 ----------
    node_counts = [1, 2, 3, 4, 6, 8]
    rate2 = 1.5
    exp2_rows = []
    exp2_by_mode = {m: [] for m in STRATEGIES}

    for mode in STRATEGIES:
        for nc in node_counts:
            ns = make_nodes(nc)
            reqs = make_requests_arrival_rate(rate2, count=200, slack=12.0)
            res = run_scenario(mode, ns, reqs, offline_plan=[])
            row = {
                "strategy": mode,
                "node_count": nc,
                "requests": res["requests"],
                "success_on_time": res["success_on_time"],
                "success_rate_pct": res["success_rate_pct"],
                "avg_delivery_delay_s": res["avg_delivery_delay_s"],
                "total_cost": res["total_cost"],
                "unit_cost_per_success": res["unit_cost_per_success"],
            }
            exp2_rows.append(row)
            exp2_by_mode[mode].append((nc, res["avg_delivery_delay_s"]))

    write_csv(
        DATA_DIR / "exp2_node_count.csv",
        exp2_rows,
        ["strategy", "node_count", "requests", "success_on_time",
         "success_rate_pct", "avg_delivery_delay_s", "total_cost",
         "unit_cost_per_success"],
    )
    save_line_chart(
        "fig2_nodes_delay",
        "图2 节点数 vs 平均服务时延（到达率1.5，允许时长12s，200请求）",
        "节点数（个）",
        "平均服务时延（秒）",
        node_counts,
        [(m, exp2_by_mode[m]) for m in STRATEGIES],
    )

    n1 = [r for r in exp2_rows if r["strategy"] == "custom" and r["node_count"] == 1][0]
    n8 = [r for r in exp2_rows if r["strategy"] == "custom" and r["node_count"] == 8][0]
    summary_lines.append("## 图2 节点数 vs 平均服务时延\n")
    summary_lines.append(
        f"- 实测数据：custom 策略在 1 个节点时平均服务时延为 {n1['avg_delivery_delay_s']} 秒，"
        f"成功率为 {n1['success_rate_pct']:.2f}%；增加到 8 个节点后平均服务时延降至 "
        f"{n8['avg_delivery_delay_s']} 秒，成功率升至 {n8['success_rate_pct']:.2f}%。"
        f"节点增多提升并发处理能力，等待队列缩短，时延下降；同时需关注成功率变化，避免仅因拒绝难任务而显得时延降低。\n"
    )

    # ---------- 实验 3：故障节点比例 -> 完成率 ----------
    fault_nodes = 4
    offline_counts = [0, 1, 2, 3]
    rate3 = 2.0
    fault_time = 10.0
    exp3_rows = []
    exp3_by_mode = {m: [] for m in STRATEGIES}

    for mode in STRATEGIES:
        for k in offline_counts:
            ns = make_nodes(fault_nodes)
            ratio_pct = round(k / fault_nodes * 100.0, 2)
            offline_ids = [ns[i]["id"] for i in range(k)]
            offline_plan = [(fault_time, offline_ids)] if k > 0 else []
            reqs = make_requests_arrival_rate(rate3, count=200, slack=12.0)
            res = run_scenario(mode, ns, reqs, offline_plan=offline_plan)
            row = {
                "strategy": mode,
                "fault_node_count": k,
                "fault_ratio_pct": ratio_pct,
                "fault_time_s": fault_time,
                "requests": res["requests"],
                "success_on_time": res["success_on_time"],
                "success_rate_pct": res["success_rate_pct"],
                "avg_delivery_delay_s": res["avg_delivery_delay_s"],
                "total_cost": res["total_cost"],
                "unit_cost_per_success": res["unit_cost_per_success"],
                "dispatches": res["dispatches"],
            }
            exp3_rows.append(row)
            exp3_by_mode[mode].append((ratio_pct, res["success_rate_pct"]))

    write_csv(
        DATA_DIR / "exp3_failure_ratio.csv",
        exp3_rows,
        ["strategy", "fault_node_count", "fault_ratio_pct", "fault_time_s",
         "requests", "success_on_time", "success_rate_pct",
         "avg_delivery_delay_s", "total_cost", "unit_cost_per_success", "dispatches"],
    )
    save_line_chart(
        "fig3_failure_completion",
        "图3 故障节点比例 vs 完成率（4节点，故障时刻10s，到达率2.0，200请求）",
        "故障节点比例（%）",
        "完成率（%）",
        [round(k / fault_nodes * 100.0, 2) for k in offline_counts],
        [(m, exp3_by_mode[m]) for m in STRATEGIES],
    )

    f0 = [r for r in exp3_rows if r["strategy"] == "custom" and r["fault_node_count"] == 0][0]
    f3 = [r for r in exp3_rows if r["strategy"] == "custom" and r["fault_node_count"] == 3][0]
    summary_lines.append("## 图3 故障节点比例 vs 完成率\n")
    summary_lines.append(
        f"- 实测数据：custom 策略在故障比例 0% 时完成率为 {f0['success_rate_pct']:.2f}%，"
        f"故障比例 75%（3/4 节点在第10秒下线）时完成率变为 {f3['success_rate_pct']:.2f}%，"
        f"总派发次数从 {f0['dispatches']} 变为 {f3['dispatches']}。故障后原执行任务回队列并尝试改路，"
        f"但可用容量减少且可能产生重试费用，导致完成率下降与单位成本变化。\n"
    )

    # ---------- 实验 4：策略 -> 单位成功任务成本 ----------
    rate4 = 2.5
    ns4 = make_nodes(4)
    offline_plan4 = [(10.0, [ns4[0]["id"]])]  # 25% 节点故障
    exp4_rows = []
    exp4_values = []

    for mode in STRATEGIES:
        reqs = make_requests_arrival_rate(rate4, count=200, slack=12.0)
        res = run_scenario(mode, ns4, reqs, offline_plan=offline_plan4)
        exp4_rows.append({
            "strategy": mode,
            "requests": res["requests"],
            "success_on_time": res["success_on_time"],
            "success_rate_pct": res["success_rate_pct"],
            "total_cost": res["total_cost"],
            "unit_cost_per_success": res["unit_cost_per_success"],
            "dispatches": res["dispatches"],
        })
        exp4_values.append(res["unit_cost_per_success"])

    write_csv(
        DATA_DIR / "exp4_strategy_cost.csv",
        exp4_rows,
        ["strategy", "requests", "success_on_time", "success_rate_pct",
         "total_cost", "unit_cost_per_success", "dispatches"],
    )
    save_bar_chart(
        "fig4_strategy_cost",
        "图4 策略名称 vs 单位成功任务成本（到达率2.5，4节点，25%故障）",
        "调度策略",
        "单位成功任务成本（费用/按时成功任务）",
        STRATEGIES,
        exp4_values,
    )

    best = min(
        [r for r in exp4_rows if r["unit_cost_per_success"] is not None],
        key=lambda r: r["unit_cost_per_success"],
    )
    summary_lines.append("## 图4 策略名称 vs 单位成功任务成本\n")
    summary_lines.append(
        f"- 实测数据：在到达率 2.5、4 节点、第10秒 1 个节点下线的混合负载下，"
        f"单位成功任务成本最低的策略为 {best['strategy']}，"
        f"总费用 {best['total_cost']} / 按时成功 {best['success_on_time']} = "
        f"{best['unit_cost_per_success']:.4f}。"
        f"若某策略无成功任务，则记为“无可用数据”。重派发会产生额外费用，因此高故障重试策略的单位成本更高。\n"
    )

    (Path(__file__).resolve().parent / "EXPERIMENT_SUMMARY.md").write_text(
        "\n".join(summary_lines), encoding="utf-8"
    )

    print("实验完成：")
    print(f"- 原始数据：{DATA_DIR}")
    print(f"- 图表目录：{FIG_DIR}")
    print(f"- 总结文档：{Path(__file__).resolve().parent / 'EXPERIMENT_SUMMARY.md'}")
    print(f"- 绘图后端：{'matplotlib PNG' if HAS_MPL else 'SVG（未安装 matplotlib）'}")


if __name__ == "__main__":
    main()