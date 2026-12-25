"""按 SCORING.md 的隐藏评测公式做自测（进程内驱动 student.Switch）。

运行：python results/self_score.py
输出：
    results/data/self_score.csv          每组 × 种子的 R/L/C/J/P/得分
    results/data/self_score_summary.csv  每组均值与总分
说明：隐藏评测使用固定私有种子且仅用 custom 策略；本脚本使用公开的
simulator.scenario 生成 8 类场景 × 10 个种子（1..10）作为近似。
"""
import csv
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
DATA.mkdir(exist_ok=True)
SEEDS = list(range(1, 11))


class LocalChannel:
    def __init__(self):
        self.switch = None
        self.max_step = 0.0

    def __call__(self, ev):
        if ev["type"] == "reset":
            self.switch = Switch()
            return []
        if ev["type"] == "snapshot":
            return self.switch.snapshot()
        t0 = time.perf_counter()
        out = self.switch.step(ev)
        self.max_step = max(self.max_step, time.perf_counter() - t0)
        return out


def P_of(m):
    R, L, C, J = m["rate"], m["latency"], m["cost"], m["fairness"]
    if C is None or R == 0:
        return None
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1, 4 / C) + 0.15 * J)


def main():
    rows = []
    summary = []
    total = 0.0
    print("按 SCORING.md 隐藏评测公式自测：8 类场景 × 10 种子，mode=custom")
    print(f"{'组':>2} {'R':>7} {'L':>7} {'C':>7} {'J':>7} {'P':>7} {'得分':>7} {'最大单步/ms':>10}")
    for g in range(1, 9):
        group_rows = []
        for sd in SEEDS:
            ch = LocalChannel()
            try:
                m = simulate(ch, scenario(g, sd), "custom")
            except ValueError as exc:
                print(f"  组 {g} 种子 {sd} 协议错误: {exc}")
                rows.append({"group": g, "seed": sd, "error": str(exc), "score": 0.0})
                continue
            P = P_of(m)
            score = 0.0 if P is None else 1.5 + 2.25 * P
            legal = 1.5 if (P is not None and m["rate"] > 0) else 0.0
            row = {"group": g, "seed": sd, "rate": round(m["rate"], 4),
                   "norm_latency": round(m["latency"], 4),
                   "cost_per_success": None if m["cost"] is None else round(m["cost"], 4),
                   "fairness": round(m["fairness"], 4),
                   "P": None if P is None else round(P, 4),
                   "correctness": legal, "score": round(score, 4),
                   "max_step_ms": round(ch.max_step * 1000, 3)}
            rows.append(row)
            group_rows.append(row)
        ok = [r for r in group_rows if r.get("P") is not None]
        if not ok:
            summary.append({"group": g, "mean_R": 0, "mean_L": 1, "mean_C": None,
                            "mean_J": 0, "mean_P": 0, "mean_score": 0,
                            "max_step_ms": 0})
            continue
        mean = lambda k: statistics.mean(r[k] for r in ok if r.get(k) is not None)
        mean_score = statistics.mean(r["score"] for r in ok)
        total += mean_score
        s = {"group": g, "mean_R": round(mean("rate"), 4),
             "mean_L": round(mean("norm_latency"), 4),
             "mean_C": round(mean("cost_per_success"), 4),
             "mean_J": round(mean("fairness"), 4),
             "mean_P": round(mean("P"), 4), "mean_score": round(mean_score, 4),
             "max_step_ms": max(r["max_step_ms"] for r in ok)}
        summary.append(s)
        print(f"{g:>2} {s['mean_R']:>7.3f} {s['mean_L']:>7.3f} {s['mean_C']:>7.3f} "
              f"{s['mean_J']:>7.3f} {s['mean_P']:>7.4f} {s['mean_score']:>7.3f} "
              f"{s['max_step_ms']:>10.2f}")
    print(f"隐藏评测口径自测总分：{total:.2f} / 30.00")

    fields = ["group", "seed", "rate", "norm_latency", "cost_per_success",
              "fairness", "P", "correctness", "score", "max_step_ms"]
    with (DATA / "self_score.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out = dict(r)
            out["cost_per_success"] = "" if out.get("cost_per_success") is None else out["cost_per_success"]
            out["P"] = "" if out.get("P") is None else out["P"]
            w.writerow(out)
    with (DATA / "self_score_summary.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["group", "mean_R", "mean_L", "mean_C",
                                          "mean_J", "mean_P", "mean_score", "max_step_ms"])
        w.writeheader()
        w.writerows(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
