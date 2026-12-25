"""P3 开发集比较/独立验证，不修改教师仿真器、不读取私有评测。

从项目根目录运行:
    python results/p3_policy_study.py --phase development
    python results/p3_policy_study.py --phase validation --selected <开发集获选候选>
候选权重和种子在实验前固定。每个场景用全新 Switch，传入同一公开事件序列。
"""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simulator import scenario, simulate
from student import Switch

# 所有能力组规模取自 SCORING.md；开发和验证使用互不重叠的公开随机种子。
SIZES = (100, 2000, 400, 400, 500, 300, 400, 600)
DEV_SEEDS = (101, 202, 303)
VAL_SEEDS = (404, 505, 606, 707)
# (时限归一化时延, 成本/4, 当前占用率, 历史派发工作量代理)
CANDIDATES = {
    "deadline_load": (0.0, 0.0, 1.0, 0.0),
    "deadline_fast": (1.0, 0.0, 0.0, 0.0),
    "deadline_cheap": (0.0, 1.0, 0.0, 0.0),
    "balanced_a": (2.0, 0.18, 0.10, 0.25),
    "balanced_b": (1.5, 0.18, 0.10, 0.25),
    "fair_a": (1.5, 0.14, 0.10, 0.45),
    "speed_cost": (2.0, 0.25, 0.08, 0.15),
}
METRICS = ("rate","latency","cost","fairness","blocked","throughput","utilization")
FIELDS = ("phase","scenario","seed","size","policy","w_delay","w_cost","w_load","w_fair",
          *METRICS,"p","score","max_step_ms","max_action_bytes","status")


def score(m):
    """按 SCORING.md 换算公开样例的模拟得分，不代表私有评测分数。"""
    r, l, c, j = (m[k] for k in ("rate", "latency", "cost", "fairness"))
    if not r or c is None:
        return 0.0, 0.0
    p = 0.40*r + 0.25*(1-l) + r*(0.20*min(1, 4/c) + 0.15*j)
    return p, 1.5 + 2.25*p


def experiment(events, policy, weights=None):
    sw = None
    max_step_ms = 0.0
    max_action_bytes = 0

    def send(event):
        nonlocal sw, max_step_ms, max_action_bytes
        if event["type"] == "reset":
            sw = Switch()
            if weights is not None:
                sw.CUSTOM_WEIGHTS = weights
            return []
        t0 = perf_counter()
        actions = sw.step(event)
        max_step_ms = max(max_step_ms, (perf_counter()-t0)*1000)
        max_action_bytes = max(max_action_bytes, len(json.dumps(actions).encode("utf-8")))
        return actions

    metrics = simulate(send, events, mode=policy)
    p, s = score(metrics)
    return dict(metrics, p=p, score=s, max_step_ms=max_step_ms,
                max_action_bytes=max_action_bytes, status="ok")


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        sink = csv.DictWriter(f, fieldnames=fields)
        sink.writeheader()
        sink.writerows(rows)


def summarize(rows, labels):
    out = []
    for label in labels:
        group = [r for r in rows if r["policy"] == label]
        # 每类相同种子数，8×全组均值等于逐类平均后相加。
        means = {k: statistics.mean(r[k] for r in group if r[k] is not None)
                 if any(r[k] is not None for r in group) else None
                 for k in METRICS}
        out.append(dict(policy=label, runs=len(group), **means,
                        score30=8*statistics.mean(r["score"] for r in group),
                        max_step_ms=max(r["max_step_ms"] for r in group),
                        max_action_bytes=max(r["max_action_bytes"] for r in group)))
    return sorted(out, key=lambda r: (-r["score30"], r["policy"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("development","validation"), required=True)
    parser.add_argument("--selected", choices=tuple(CANDIDATES))
    args = parser.parse_args()
    if args.phase == "development":
        seeds = DEV_SEEDS
        policies = {"least_load": ("least_load", None),
                    **{name: ("custom", value) for name, value in CANDIDATES.items()}}
    else:
        if args.selected is None:
            parser.error("validation requires --selected")
        if tuple(Switch.CUSTOM_WEIGHTS) != CANDIDATES[args.selected]:
            parser.error("先在 student.py 固定开发集选中的权重；验证集不可用于选权重。")
        seeds = VAL_SEEDS
        policies = {"random": ("random", None), "round_robin": ("round_robin", None),
                    "least_load": ("least_load", None), "custom": ("custom", None)}

    rows = []
    for g, size in enumerate(SIZES, 1):
        for seed in seeds:
            events = scenario(g, seed, size)
            for name, (policy, weights) in policies.items():
                metrics = experiment(events, policy, weights)
                w = weights or (Switch.CUSTOM_WEIGHTS if name == "custom" else (None,)*4)
                rows.append(dict(phase=args.phase, scenario=g, seed=seed, size=size, policy=name,
                                 **dict(zip(("w_delay","w_cost","w_load","w_fair"), w)), **metrics))
        print(f"{args.phase}: H{g} complete ({len(rows)} runs)", flush=True)

    folder = ROOT/"results"/"p3"
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder/f"{args.phase}_raw.csv", rows, FIELDS)
    summary = summarize(rows, policies.keys())
    write_csv(folder/f"{args.phase}_summary.csv", summary, list(summary[0]))
    for row in summary:
        print(f"{row['policy']:>15}: R={100*row['rate']:.3f}% L={row['latency']:.4f} "
              f"C={row['cost']:.3f} J={row['fairness']:.4f} "
              f"simulated={row['score30']:.4f}/30", flush=True)


if __name__ == "__main__":
    main()
