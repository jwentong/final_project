"""公开生成器下的配对比较，禁止据此推断私有测试成绩。"""
import csv
from pathlib import Path
from statistics import mean
import sys
import hashlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from simulator import simulate, scenario
from student import Switch


class Original(Switch):
    """复现 7083da8 的旧排序，其余协议行为共用。"""
    def _custom(self, pool, remaining, task):
        def rank(a):
            return (a["delay"] + 0.45*a["cost"] + 2*a["busy"]/a["capacity"], a["id"])
        return min((a for a in pool if a["delay"] < remaining), key=rank, default=None)


def score(m):
    r, l, c, j = (m[k] for k in ("rate", "latency", "cost", "fairness"))
    if not r:
        return 0
    p = .40*r + .25*(1-l) + r*(.20*min(1, 4/c) + .15*j)
    return 1.5 + 2.25*p


def evaluate(cls, events):
    sw = cls()
    def send(e):
        return [] if e["type"] == "reset" else sw.step(e)
    metrics = simulate(send, events)
    assert not sw.live
    return dict(score=score(metrics), **metrics)


def main():
    print("student.py SHA256 (LF):", hashlib.sha256((HERE.parent/"student.py").read_text(
        encoding="utf8").encode()).hexdigest())
    rows = []
    for split, start in [("development", 42), ("validation", 20261)]:
        totals = {k: [0.0]*10 for k in ("original","updated")}
        for g in range(1,9):
            group = {k: [] for k in totals}
            for i in range(10):
                events = scenario(g, start+i)
                for model, cls in [("original", Original), ("updated", Switch)]:
                    m = evaluate(cls, events)
                    rows.append(dict(split=split, group=g, seed=start+i, policy=model, **m))
                    totals[model][i] += m["score"]
                    group[model].append(m["score"])
            print(split, g, *(round(mean(v), 5) for v in group.values()), flush=True)
        old, new = totals.values()
        print(split, "means", mean(old), mean(new), "improved", sum(a<b for a,b in zip(old,new)))
    with (HERE/"comparison.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
