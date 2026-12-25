"""按 SCORING.md 的公式给各策略打分，写入 results/score.json。

用法：python results/score_custom.py
种子 1000–1019 用于确定策略规则，5000–5019 没有参与，用来检查规则是否只对见过的数据有效。
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simulator import scenario, simulate  # noqa: E402
from student import Switch  # noqa: E402

MODES = ["static", "random", "round_robin", "least_load", "custom"]
SEEDS = {"tuning": range(1000, 1020), "check": range(5000, 5020)}


def direct():
    """同一进程内调用 Switch，动作与经过 worker.py 时相同。"""
    box = {}

    def send(e):
        if e["type"] == "reset":
            box["switch"] = Switch()
            return []
        return box["switch"].step(e)
    return send


def points(m):
    """单组得分，返回 (P, 1.5 + 2.25P)。"""
    if not m["cost"]:
        return 0.0, 0.0
    p = (0.40 * m["rate"] + 0.25 * (1 - m["latency"])
         + m["rate"] * (0.20 * min(1, 4 / m["cost"]) + 0.15 * m["fairness"]))
    return p, 1.5 + 2.25 * p


def run(job):
    name, mode, group, seed = job
    m = simulate(direct(), scenario(group, seed), mode)
    return dict(set=name, mode=mode, group=group, seed=seed, P=points(m)[0], points=points(m)[1], **m)


def main():
    jobs = [(name, mode, g, s) for name, seeds in SEEDS.items()
            for mode in MODES for g in range(1, 9) for s in seeds]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(run, jobs, chunksize=4))
    (ROOT / "results" / "score.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    for name in SEEDS:
        print(f"\n[{name}] 各类平均 P，末列为 8 类合计（满分 30）")
        for mode in MODES:
            means = []
            for g in range(1, 9):
                part = [r for r in rows if (r["set"], r["mode"], r["group"]) == (name, mode, g)]
                means.append((sum(r["P"] for r in part) / len(part),
                              sum(r["points"] for r in part) / len(part)))
            print(f"{mode:12}" + " ".join(f"{p:.3f}" for p, _ in means)
                  + f"  {sum(x for _, x in means):.2f}")


if __name__ == "__main__":
    main()
