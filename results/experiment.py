"""四组对照实验：按同一事件序列比较 random、round_robin、least_load 与 custom。

固定种子 42，调用教师 simulator.simulate 与学生 student.Switch，
输出原始数据 raw_data.json 与四张性能图（需 Pillow，仅实验脚本使用，学生核心不依赖）。
运行：python results/experiment.py
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import simulate  # noqa: E402
from student import Switch  # noqa: E402

SEED = 42
MODES = ("random", "round_robin", "least_load", "custom")
COLORS = {"random": "#3b82f6", "round_robin": "#f59e0b",
          "least_load": "#10b981", "custom": "#ef4444"}
FONT_PATH = "C:/Windows/Fonts/msyh.ttc"


def font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def make_events(n_nodes=8, n_tasks=120, arrival_scale=1.0, offline_ratio=0.0,
                deadline=8, seed=SEED, arrival_rate=None):
    """构造可复现事件序列：到达时间按比例缩放，任务允许时长保持不变。

    arrival_rate 给定时使用固定到达强度（用于隔离节点数变量），否则与节点数成比例。
    """
    rng = random.Random(seed)
    skills = [f"s{i}" for i in range(max(2, n_nodes // 3))]
    nodes = [agent(f"A{i}", [skills[i % len(skills)]],
                   rng.randint(1, 2), rng.randint(2, 8), rng.randint(1, 8))
             for i in range(n_nodes)]
    events = [register(a) for a in nodes]
    if offline_ratio > 0:
        count = round(n_nodes * offline_ratio)
        for a in rng.sample(nodes, count):
            events.append(event("offline", 0, id=a["id"]))
    clock = 0
    arrivals = []
    rate = arrival_rate if arrival_rate is not None else n_nodes / 20
    for i in range(n_tasks):
        clock += int(rng.expovariate(rate))
        t = max(0, int(clock * arrival_scale))
        arrivals.append(t)
        events.append(request(task(f"T{i}", skills[i % len(skills)], t + deadline), t))
    return events, arrivals


def run_one(events, arrivals, mode):
    """运行 simulation，并从事件-动作轨迹计算成功任务的平均交付时延（秒）。"""
    box = {"sw": None}
    start_at, finish_at = {}, {}

    def send(e):
        if e["type"] == "reset":
            box["sw"] = Switch()
            return []
        actions = box["sw"].step(dict(e, mode=mode))
        if e["type"] == "request":
            start_at[e["task"]["id"]] = e["time"]
        elif e["type"] == "done":
            for op, tid, *_ in actions:
                if op == "result" and tid == e["id"]:
                    finish_at[tid] = e["time"]
        return actions

    metrics = simulate(send, events, mode)
    delays = [finish_at[t] - start_at[t] for t in finish_at]
    metrics["avg_delivery_delay"] = round(sum(delays) / len(delays), 3) if delays else None
    metrics["success_count"] = len(delays)
    return metrics


def setup_canvas(title, subtitle, width=1100, height=620):
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    d.text((40, 22), title, fill="#111827", font=font(22))
    d.text((40, 54), subtitle, fill="#6b7280", font=font(13))
    return img, d


def draw_axes(d, box, xticks, xlabel, ylabel, yticks, ylim, yfmt):
    """等距分类横轴 + 整齐刻度纵轴，避免标签重叠或非整数刻度。"""
    left, top, right, bottom = box
    lo, hi = ylim
    d.line([(left, top), (left, bottom), (right, bottom)], fill="#374151", width=2)
    d.text((left - 12, top - 26), ylabel, fill="#111827", font=font(14))
    d.text((right - 150, bottom + 52), xlabel, fill="#111827", font=font(14))
    def px(i):
        return left + i / max(1, len(xticks) - 1) * (right - left)
    def py(y):
        return bottom - (y - lo) / max(1e-6, hi - lo) * (bottom - top)
    for tick in yticks:
        y = py(tick)
        d.line([(left, y), (right, y)], fill="#e5e7eb", width=1)
        label = yfmt(tick)
        d.text((left - 14 - d.textlength(label, font=font(12)), y - 8),
               label, fill="#6b7280", font=font(12))
    f = font(12)
    for i, label in enumerate(xticks):
        x = px(i)
        d.line([(x, bottom), (x, bottom + 5)], fill="#374151", width=1)
        d.text((x - d.textlength(str(label), font=f) / 2, bottom + 12),
               str(label), fill="#6b7280", font=f)
    return px, py


def draw_legend(d, top, left=780):
    for i, mode in enumerate(MODES):
        y = top + i * 24
        d.rectangle([left, y + 4, left + 22, y + 14], fill=COLORS[mode])
        d.text((left + 30, y), mode, fill="#111827", font=font(13))


def draw_line_chart(path, title, subtitle, xticks, xlabel, ylabel,
                    series, yfmt, ylim, yticks, note=None):
    img, d = setup_canvas(title, subtitle)
    px, py = draw_axes(d, (90, 110, 730, 500), xticks, xlabel, ylabel, yticks, ylim, yfmt)
    for mode, vals in series.items():
        pts = [(px(i), py(v)) for i, v in enumerate(vals) if v is not None]
        if len(pts) > 1:
            d.line(pts, fill=COLORS[mode], width=3)
        for x, y in pts:
            d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=COLORS[mode], outline="white", width=1)
    draw_legend(d, 110)
    if note:
        d.text((90, 575), note, fill="#4b5563", font=font(12))
    img.save(path)


def draw_bar_chart(path, title, subtitle, groups, series, ylabel, yfmt, note=None):
    img, d = setup_canvas(title, subtitle)
    left, top, right, bottom = 90, 110, 760, 500
    all_y = [v for vals in series.values() for v in vals if v is not None]
    hi = max(all_y) * 1.2
    yticks = [i * 2 for i in range(int(hi // 2) + 2)]
    ylim = (0, yticks[-1])
    def py(y):
        return bottom - (y - ylim[0]) / max(1e-6, ylim[1] - ylim[0]) * (bottom - top)
    d.line([(left, top), (left, bottom), (right, bottom)], fill="#374151", width=2)
    d.text((left - 12, top - 26), ylabel, fill="#111827", font=font(14))
    for tick in yticks:
        y = py(tick)
        d.line([(left, y), (right, y)], fill="#e5e7eb", width=1)
        label = yfmt(tick)
        d.text((left - 14 - d.textlength(label, font=font(12)), y - 8),
               label, fill="#6b7280", font=font(12))
    gw = (right - left) / len(groups)
    bw = gw / (len(MODES) + 1.5)
    for gi, g in enumerate(groups):
        gx = left + gi * gw
        d.text((gx + gw / 2 - d.textlength(g, font=font(13)) / 2, bottom + 12),
               g, fill="#374151", font=font(13))
        for mi, mode in enumerate(MODES):
            v = series[mode][gi]
            x0 = gx + 10 + mi * bw
            d.text((x0, bottom + 40), mode[:4], fill="#6b7280", font=font(10))
            if v is None:
                d.text((x0, bottom - 24), "无可用数据", fill="#9ca3af", font=font(10))
                continue
            y0 = py(v)
            d.rectangle([x0, y0, x0 + bw - 4, bottom], fill=COLORS[mode])
            d.text((x0 - 4, y0 - 18), f"{v:.2f}", fill="#374151", font=font(11))
    draw_legend(d, 110, 800)
    if note:
        d.text((90, 575), note, fill="#4b5563", font=font(12))
    img.save(path)


def main():
    out = Path(__file__).resolve().parent
    raw = {"seed": SEED, "modes": list(MODES), "experiments": {}}

    # 实验 1：到达率与按时完成率（缩放请求时间，保持允许时长 8 秒不变）
    scales = [2.0, 1.0, 0.4, 0.2, 0.1, 0.05]
    xs1, rates1 = [], {m: [] for m in MODES}
    rows1 = []
    for s in scales:
        events, arrivals = make_events(8, 120, arrival_scale=s, deadline=8)
        span = max(1, arrivals[-1])
        rate_in = 120 / span
        xs1.append(round(rate_in, 2))
        row = {"scale": s, "arrival_rate_per_sec": round(rate_in, 3)}
        for m in MODES:
            met = run_one(events, arrivals, m)
            rates1[m].append(round(met["rate"] * 100, 2))
            row[m] = met
        rows1.append(row)
    raw["experiments"]["arrival_rate"] = rows1
    draw_line_chart(
        out / "fig1_arrival_rate.png",
        "图 4　到达率与按时完成率",
        "8 节点、120 请求、允许时长 8 秒；请求时间按比例缩放，种子 42",
        [f"{x:.2f}" for x in xs1], "到达率（请求/秒）", "按时完成率（%）",
        rates1, lambda v: f"{v:.0f}%", (0, 100), [0, 20, 40, 60, 80, 100],
        note="同一事件序列下比较四种策略；到达率升高时并发竞争与超时增加。")

    # 实验 2：节点数量与平均服务时延（通过事件记录计算交付时间减到达时间）
    counts = [2, 4, 6, 8, 10, 14, 20]
    delays2, success2 = {m: [] for m in MODES}, {m: [] for m in MODES}
    rows2 = []
    for n in counts:
        events, arrivals = make_events(n, 120, arrival_scale=1.0, deadline=8, arrival_rate=1.0)
        row = {"nodes": n}
        for m in MODES:
            met = run_one(events, arrivals, m)
            delays2[m].append(met["avg_delivery_delay"])
            success2[m].append(round(met["rate"] * 100, 2))
            row[m] = met
        rows2.append(row)
    raw["experiments"]["node_count"] = rows2
    draw_line_chart(
        out / "fig2_node_count.png",
        "图 5　节点数量与平均服务时延",
        "120 请求、允许时长 8 秒、到达强度 1 请求/秒；时延 = 交付时刻 − 到达时刻，种子 42",
        counts, "节点数量（个）", "平均服务时延（秒）",
        delays2, lambda v: f"{v:.1f}", (0, 6), [0, 1, 2, 3, 4, 5, 6],
        note="custom 按时完成率：" +
        "、".join(f"{n}节点 {r:.0f}%" for n, r in zip(counts, success2["custom"])))

    # 实验 3：故障比例与完成率（离线节点个数变化，业务请求保持一致）
    ratios = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    rates3 = {m: [] for m in MODES}
    rows3 = []
    for r in ratios:
        events, arrivals = make_events(12, 150, arrival_scale=0.2, offline_ratio=r, deadline=8)
        row = {"offline_ratio": r, "offline_nodes": round(12 * r)}
        for m in MODES:
            met = run_one(events, arrivals, m)
            rates3[m].append(round(met["rate"] * 100, 2))
            row[m] = met
        rows3.append(row)
    raw["experiments"]["offline_ratio"] = rows3
    draw_line_chart(
        out / "fig3_offline_ratio.png",
        "图 6　故障比例与按时完成率",
        "12 节点、150 个相同业务请求、允许时长 8 秒；时刻 0 下线指定比例节点，种子 42",
        [f"{int(r * 100)}%" for r in ratios], "离线节点比例（%）", "按时完成率（%）",
        rates3, lambda v: f"{v:.0f}%", (0, 100), [0, 20, 40, 60, 80, 100],
        note="离线节点不恢复；custom 容量排队与改路减轻热点失效影响。")

    # 实验 4：各策略单位成功任务成本（无成功任务标记无可用数据）
    scene_defs = [
        ("常规", dict(n_nodes=8, n_tasks=120, arrival_scale=1.0, offline_ratio=0.0, deadline=8)),
        ("突发", dict(n_nodes=8, n_tasks=120, arrival_scale=0.1, offline_ratio=0.0, deadline=8)),
        ("高负载故障", dict(n_nodes=8, n_tasks=120, arrival_scale=0.3, offline_ratio=0.4, deadline=8)),
    ]
    cost4 = {m: [] for m in MODES}
    rows4 = []
    for label, cfg in scene_defs:
        events, arrivals = make_events(**cfg)
        row = {"scene": label, "params": cfg}
        for m in MODES:
            met = run_one(events, arrivals, m)
            cost4[m].append(round(met["cost"], 2) if met["cost"] is not None else None)
            row[m] = met
        rows4.append(row)
    raw["experiments"]["unit_cost"] = rows4
    draw_bar_chart(
        out / "fig4_unit_cost.png",
        "图 7　各策略单位成功任务成本",
        "单位成功成本 = 全部派发费用 ÷ 按时成功数；费用单位/成功任务，种子 42",
        [name for name, _ in scene_defs], cost4, "单位成功成本（费用单位/成功任务）",
        lambda v: f"{v:.1f}", note="无成功任务的场景标记为「无可用数据」；失败与重试派发均计入总费用。")

    (out / "raw_data.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    print("四组实验完成，原始数据：results/raw_data.json")
    for name in ("fig1_arrival_rate.png", "fig2_node_count.png",
                 "fig3_offline_ratio.png", "fig4_unit_cost.png"):
        print("  图:", out / name)


if __name__ == "__main__":
    main()
