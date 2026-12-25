"""进程内评测：直接把事件送给 student.Switch，调用原版 simulator.simulate 并计算 P。

用法：
    python results/evaluate.py                      # 8 类场景 × 默认种子，四种策略
    python results/evaluate.py --group 4 --seeds 1 2 3 --modes custom least_load
评分公式与 SCORING.md 一致：P = 0.40R + 0.25(1-L) + R[0.20 min(1,4/C) + 0.15J]，
无成功任务或协议错误时该组得 0 分，否则 1.5 + 2.25 × P。
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from simulator import scenario, simulate          # noqa: E402
from student import Switch                        # noqa: E402

MODES = ("static", "random", "round_robin", "least_load", "custom")
DEFAULT_SEEDS = (42, 1, 2, 3, 4, 5, 6, 7, 8, 9)


def make_send(params=None):
    """返回 simulate 需要的 send(event)。params 非空时用子类覆盖 Switch 的策略参数。"""
    cls = Switch
    if params:
        cls = type("TunedSwitch", (Switch,), dict(params))
    state = {}

    def send(event):
        if event["type"] == "reset":
            state["sw"] = cls()
            return []
        sw = state["sw"]
        if event["type"] == "snapshot":
            return sw.snapshot()
        return sw.step(event)

    return send


def score(m):
    """由仿真指标计算 P 与该组得分。"""
    if not m or not m.get("rate"):
        return 0.0, 0.0
    p = 0.40 * m["rate"] + 0.25 * (1 - m["latency"]) + m["rate"] * (
        0.20 * (min(1.0, 4.0 / m["cost"]) if m["cost"] else 1.0) + 0.15 * m["fairness"])
    return p, 1.5 + 2.25 * p


def run(group, seed, mode, size=None, params=None):
    """运行一组场景，返回 (metrics, P, 得分, 用时秒)。协议错误时 metrics 含 error 字段。"""
    start = time.perf_counter()
    try:
        m = simulate(make_send(params), scenario(group, seed, size), mode)
    except ValueError as exc:
        return {"error": str(exc)}, 0.0, 0.0, time.perf_counter() - start
    p, s = score(m)
    return m, p, s, time.perf_counter() - start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", type=int, choices=range(1, 9))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS))
    ap.add_argument("--modes", nargs="+", default=list(MODES))
    ap.add_argument("--size", type=int)
    ap.add_argument("--json", help="把原始结果写入该 JSON 文件")
    args = ap.parse_args()
    groups = [args.group] if args.group else range(1, 9)
    rows = []
    for g in groups:
        for mode in args.modes:
            ps, total, errs, worst = [], 0.0, 0, 0.0
            for seed in args.seeds:
                m, p, s, secs = run(g, seed, mode, args.size)
                if "error" in m:
                    errs += 1
                    print(f"H{g} {mode} seed={seed} 协议错误: {m['error']}", file=sys.stderr)
                    continue
                ps.append(p)
                total += s
                worst = max(worst, secs)
                rows.append(dict(group=g, seed=seed, mode=mode, P=p, score=s, secs=secs,
                                 **{k: m[k] for k in ("rate", "latency", "cost", "fairness",
                                                     "blocked", "throughput", "utilization")}))
            n = len(args.seeds)
            mean = sum(ps) / n if n else 0.0
            print(f"H{g} {mode:12s} 均分 {total / n if n else 0:.3f}  P={mean:.4f}  "
                  f"协议错误 {errs}/{n}  单组最长 {worst:.2f}s")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
