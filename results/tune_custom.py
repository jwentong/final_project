"""T9 custom 策略权重调优与留出种子验证。

用法（在项目根目录）：
    python results/tune_custom.py          # 8 类场景 × 4 个调优种子网格搜索 + 3 个留出种子验证
    python results/tune_custom.py --quick  # 2 个调优种子 + 1 个留出种子，用于冒烟测试

输出：results/raw/tune_custom.json（原始数据，含每组每种的指标、P 值与最优权重）。
评分公式来自 SCORING.md：
    P = 0.40 R + 0.25 (1 - L) + R * [0.20 min(1, 4/C) + 0.15 J]
"""

import argparse
import itertools
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import student
from simulator import scenario, simulate
from student import Switch

GROUPS = tuple(range(1, 9))
GRID = {
    "W1": (0.5, 1.0),
    "W2": (0.05, 0.1, 0.25),
    "W3": (0.5, 1.0),
    "W4": (1.0, 1.5, 2.5),
}
BASELINES = ("static", "random", "round_robin", "least_load")


def run_group(events, mode, weights=None):
    """用教师仿真器驱动一个新的 Switch 实例，返回 simulate 的指标字典。"""
    sw = Switch()

    def send(e):
        if e["type"] == "reset":
            sw.__init__()
            return []
        return sw.step(e)

    old = student.CUSTOM_WEIGHTS
    if weights is not None:
        student.CUSTOM_WEIGHTS = tuple(weights)
    try:
        return simulate(send, [dict(e) for e in events], mode)
    finally:
        student.CUSTOM_WEIGHTS = old


def p_score(metrics):
    R, L, C, J = metrics["rate"], metrics["latency"], metrics["cost"], metrics["fairness"]
    if R <= 0 or C is None:
        return 0.0
    return 0.40 * R + 0.25 * (1 - L) + R * (0.20 * min(1.0, 4.0 / C) + 0.15 * J)


def aggregate(rows):
    """rows: [(group, seed, metrics), ...] -> 汇总指标（组间等权，与隐藏评测各类取均值一致）。"""
    if not rows:
        return {}
    per_group = {}
    for g, _, m in rows:
        per_group.setdefault(str(g), []).append(p_score(m))
    per_group_p = {g: round(sum(v) / len(v), 6) for g, v in sorted(per_group.items())}
    costs = [m["cost"] for _, _, m in rows if m["cost"] is not None]
    n = len(rows)
    return {
        "meanP": round(sum(p_score(m) for _, _, m in rows) / n, 6),
        "meanJ": round(sum(m["fairness"] for _, _, m in rows) / n, 6),
        "meanR": round(sum(m["rate"] for _, _, m in rows) / n, 6),
        "meanL": round(sum(m["latency"] for _, _, m in rows) / n, 6),
        "meanC": round(sum(costs) / len(costs), 6) if costs else None,
        "minGroupP": round(min(per_group_p.values()), 6),
        "perGroupP": per_group_p,
    }


def evaluate(mode, seeds, scen, weights=None):
    rows = []
    for g in GROUPS:
        for s in seeds:
            rows.append((g, s, run_group(scen[(g, s)], mode, weights)))
    return rows


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"],
                                       cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", default=str(ROOT / "results" / "raw" / "tune_custom.json"))
    args = parser.parse_args()

    tune_seeds = [1, 2] if args.quick else [1, 2, 3, 4]
    val_seeds = [42] if args.quick else [7, 13, 42]
    default_weights = tuple(student.CUSTOM_WEIGHTS)
    scen = {(g, s): scenario(g, s) for g in GROUPS for s in tune_seeds + val_seeds}
    started = time.time()

    # 1. 对照策略在调优种子上的表现
    baselines = {mode: aggregate(evaluate(mode, tune_seeds, scen)) for mode in BASELINES}
    print("baselines:", {k: v["meanP"] for k, v in baselines.items()}, flush=True)

    # 2. 网格搜索 custom 权重
    combos = list(itertools.product(GRID["W1"], GRID["W2"], GRID["W3"], GRID["W4"]))
    grid_results = []
    for i, w in enumerate(combos, 1):
        agg = aggregate(evaluate("custom", tune_seeds, scen, w))
        grid_results.append({"weights": list(w), **agg})
        if i % 6 == 0 or i == len(combos):
            print(f"grid {i}/{len(combos)} best so far: "
                  f"{max(r['meanP'] for r in grid_results):.4f} ({time.time() - started:.0f}s)",
                  flush=True)
    grid_results.sort(key=lambda r: (r["meanP"], r["meanJ"]), reverse=True)
    best_weights = tuple(grid_results[0]["weights"])
    print("best:", best_weights, "meanP", grid_results[0]["meanP"], flush=True)

    # 3. 留出种子验证：四种对照策略 + custom 默认权重 + custom 最优权重
    validation = {}
    runs = []
    candidates = [(mode, None) for mode in BASELINES]
    candidates += [("custom_default", default_weights), ("custom_best", best_weights)]
    for name, weights in candidates:
        mode = "custom" if name.startswith("custom") else name
        rows = evaluate(mode, val_seeds, scen, weights)
        validation[name] = aggregate(rows)
        for g, s, m in rows:
            runs.append({
                "group": g, "seed": s, "strategy": name,
                "P": round(p_score(m), 6),
                "metrics": {k: (round(v, 6) if isinstance(v, float) else v)
                            for k, v in m.items()},
            })
    print("validation:", {k: v["meanP"] for k, v in validation.items()}, flush=True)

    payload = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "python": platform.python_version(),
            "git_commit": git_commit(),
            "elapsed_seconds": round(time.time() - started, 1),
            "objective": "mean P over groups 1-8, equal weight per group",
            "formula": "P = 0.40R + 0.25(1-L) + R*(0.20*min(1,4/C) + 0.15J)",
        },
        "tuning": {
            "seeds": tune_seeds,
            "grid": {k: list(v) for k, v in GRID.items()},
            "combinations": len(combos),
            "default_weights": list(default_weights),
            "results": grid_results,
            "baselines": baselines,
        },
        "best_weights": list(best_weights),
        "validation": {
            "seeds": val_seeds,
            "strategies": validation,
            "runs": runs,
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes, {time.time() - started:.0f}s)")


if __name__ == "__main__":
    main()
