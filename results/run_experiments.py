# -*- coding: utf-8 -*-
"""AgentSwitch 对照实验：生成四张图所需数据与图表。

运行：python results/run_experiments.py
输出：results/experiment_data.json 与 results/*.png
仅依赖 Python 标准库 + PIL（用于画图）。可用 Pillow，见前端/图表说明。
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import Switch
from simulator import scenario, simulate
from public_cases import agent, task, register, request, event


# ---------------- 进程内交换机 ----------------
class DirectSwitch:
    def __init__(self):
        self.sw = None
        self.arrival = {}
        self.delivery = {}

    def __call__(self, e):
        if e["type"] == "reset":
            self.sw = Switch()
            self.arrival, self.delivery = {}, {}
            return []
        if e["type"] == "request":
            self.arrival[e["task"]["id"]] = e["time"]
        if e["type"] == "snapshot":
            return self.sw.snapshot()
        actions = self.sw.step(e)
        if e["type"] == "done":
            for a in actions:
                if a[0] == "result":
                    self.delivery[a[1]] = e["time"]
        return actions

    def service_latency(self):
        ds = [self.delivery[t] - self.arrival[t]
              for t in self.delivery if t in self.arrival]
        return sum(ds) / len(ds) if ds else None


def run(events, mode):
    ds = DirectSwitch()
    metrics = simulate(ds, events, mode)
    metrics["service_latency"] = ds.service_latency()
    return metrics


# ---------------- 画图（PIL） ----------------
def draw_chart(path, title, xlabel, ylabel, series, xticks=None, ylim=None,
               yfmt="{:.2f}", kind="line", bar_groups=None):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("缺少 Pillow，跳过画图:", path)
        return
    FONT = r"C:\Windows\Fonts\msyh.ttc"
    W, H = 900, 520
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    def F(sz):
        return ImageFont.truetype(FONT, sz)

    x0, x1 = 110, 850
    y0, y1 = 440, 70
    d.line([x0, y0, x1, y0], fill="black", width=2)
    d.line([x0, y0, x0, y1], fill="black", width=2)

    if kind == "line":
        allx = sorted({p[0] for s in series for p in s["points"]})
        ally = [p[1] for s in series for p in s["points"]]
        if ylim:
            lo, hi = ylim
        else:
            lo, hi = min(ally), max(ally)
            pad = (hi - lo) * 0.1 or 1
            lo, hi = lo - pad, hi + pad
        def X(v):
            if len(allx) == 1:
                return (x0 + x1) / 2
            return x0 + (v - allx[0]) / (allx[-1] - allx[0]) * (x1 - x0)
        def Y(v):
            return y0 - (v - lo) / (hi - lo) * (y0 - y1)
        for tk in range(5):
            v = lo + (hi - lo) * tk / 4
            y = Y(v)
            d.line([x0 - 4, y, x0, y], fill="black", width=1)
            d.text((x0 - 48, y - 9), yfmt.format(v), font=F(14), fill="black")
        for sx in allx:
            d.text((X(sx) - 14, y0 + 8), xticks(sx) if xticks else str(sx), font=F(14), fill="black")
        for s in series:
            pts = [(X(p[0]), Y(p[1])) for p in s["points"]]
            for a, b in zip(pts, pts[1:]):
                d.line([a, b], fill=s["color"], width=3)
            for p in pts:
                d.ellipse([p[0]-5, p[1]-5, p[0]+5, p[1]+5], fill=s["color"])
        ly = 76
        for s in series:
            d.line([x1-200, ly, x1-170, ly], fill=s["color"], width=3)
            d.text((x1-162, ly-10), s["label"], font=F(15), fill="black")
            ly += 30
    else:  # bar
        n = len(bar_groups)
        gw = (x1 - x0) / n
        lo, hi = 0, max(max(p[1] for p in s["points"]) for s in series) * 1.15
        for tk in range(6):
            v = lo + (hi - lo) * tk / 5
            y = y0 - (v - lo) / (hi - lo) * (y0 - y1)
            d.line([x0 - 4, y, x0, y], fill="black", width=1)
            d.text((x0 - 48, y - 9), yfmt.format(v), font=F(14), fill="black")
        bw = gw * 0.16
        for gi, name in enumerate(bar_groups):
            cx = x0 + gw * gi + gw / 2
            d.text((cx - gw*0.18, y0 + 8), name, font=F(14), fill="black")
            for si, s in enumerate(series):
                v = s["points"][gi][1]
                h = v / hi * (y0 - y1)
                bx = cx - gw*0.3 + si * bw
                d.rectangle([bx, y0 - h, bx + bw - 3, y0], fill=s["color"])
        ly = 76
        for s in series:
            d.rectangle([x1-200, ly-12, x1-174, ly], fill=s["color"])
            d.text((x1-162, ly-10), s["label"], font=F(15), fill="black")
            ly += 30

    d.text((x0, y1 - 28), title, font=F(17), fill="black")
    d.text((x0 + 300, y0 + 32), xlabel, font=F(15), fill="black")
    d.text((30, (y0 + y1) // 2), ylabel, font=F(15), fill="black")
    img.save(path, dpi=(150, 150))


# ---------------- 实验 ----------------
def make_scenario(n_nodes, n_req, seed, off_frac=0.0, deadline=(10, 30),
                  rate=None):
    rng = random.Random(seed)
    skills = ["s0", "s1", "s2"]
    nodes = [agent(f"A{i}", [skills[i % 3]], rng.randint(1, 4),
                   rng.randint(1, 12), rng.randint(1, 10)) for i in range(n_nodes)]
    events = [register(a) for a in nodes]
    t = 0.0
    for i in range(n_req):
        t += rng.expovariate(rate if rate else n_nodes / 12)
        skill = skills[0] if rng.random() < 0.5 else rng.choice(skills)
        events.append(request(task(f"T{i}", skill, int(t) + rng.randint(*deadline)), int(t)))
    if off_frac > 0:
        for a in rng.sample(nodes, int(n_nodes * off_frac)):
            when = rng.randint(1, max(1, int(t)))
            events.append(event("offline", when, id=a["id"]))
    return events


def exp1_arrival():
    rates = [1, 2, 3, 4, 6, 8]
    custom, least = [], []
    for rate in rates:
        ev = make_scenario(10, 200, 42, deadline=(10, 30), rate=rate)
        custom.append(run(ev, "custom")["rate"])
        least.append(run(ev, "least_load")["rate"])
    return {"rates": rates, "custom": custom, "least_load": least}


def exp2_nodes():
    node_counts = [5, 10, 20, 40, 60]
    lat, rate = [], []
    for n in node_counts:
        m = run(make_scenario(n, 200, 42, deadline=(10, 30), rate=2.0), "custom")
        lat.append(m["service_latency"] or 0)
        rate.append(m["rate"])
    return {"nodes": node_counts, "latency": lat, "rate": rate}


def exp3_fault():
    fracs = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    rate = []
    for f in fracs:
        m = run(make_scenario(20, 400, 7, off_frac=f, deadline=(8, 20), rate=3.0), "custom")
        rate.append(m["rate"])
    return {"fracs": [f * 100 for f in fracs], "rate": rate}


def exp4_cost():
    ev = make_scenario(20, 500, 42, deadline=(10, 30))
    modes = ["static", "random", "round_robin", "least_load", "custom"]
    costs = []
    for mode in modes:
        m = run(ev, mode)
        costs.append(m["cost"] if m["cost"] is not None else 0)
    return {"modes": modes, "cost": costs}


def main():
    out = Path(__file__).resolve().parent
    data = {
        "exp1_arrival": exp1_arrival(),
        "exp2_nodes": exp2_nodes(),
        "exp3_fault": exp3_fault(),
        "exp4_cost": exp4_cost(),
    }
    (out / "experiment_data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # 图1 到达率-完成率
    draw_chart(
        str(out / "fig1_arrival_rate.png"),
        "到达率与按时完成率", "到达率（请求/秒）", "按时完成率",
        [{"label": "custom", "color": "#1F4E79",
          "points": list(zip(data["exp1_arrival"]["rates"], data["exp1_arrival"]["custom"]))},
         {"label": "least_load", "color": "#BF9000",
          "points": list(zip(data["exp1_arrival"]["rates"], data["exp1_arrival"]["least_load"]))}],
        xticks=lambda v: f"{v:.1f}", ylim=(0, 1.05), yfmt="{:.2f}")

    # 图2 节点数-时延
    draw_chart(
        str(out / "fig2_nodes_latency.png"),
        "节点数量与平均服务时延", "节点数（个）", "平均服务时延（秒）",
        [{"label": "custom", "color": "#1F4E79",
          "points": list(zip(data["exp2_nodes"]["nodes"], data["exp2_nodes"]["latency"]))}],
        yfmt="{:.2f}")

    # 图3 故障比例-完成率
    draw_chart(
        str(out / "fig3_fault_rate.png"),
        "故障节点比例与完成率", "故障节点比例（%）", "按时完成率",
        [{"label": "custom", "color": "#1F4E79",
          "points": list(zip(data["exp3_fault"]["fracs"], data["exp3_fault"]["rate"]))}],
        ylim=(0, 1.05), yfmt="{:.2f}")

    # 图4 策略-成本
    draw_chart(
        str(out / "fig4_cost.png"),
        "各策略单位成功任务成本", "策略", "单位成功任务成本",
        [{"label": "成本", "color": "#C00000",
          "points": list(enumerate(data["exp4_cost"]["cost"]))}],
        bar_groups=data["exp4_cost"]["modes"], kind="bar", yfmt="{:.2f}")

    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
