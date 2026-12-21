"""拆开平均时延：是同样的任务变慢了，还是多完成了难任务。

用法：python results/latency_check.py
输入与 run_experiments.py 的到达率实验相同，比较 least_load 和 custom。
"""
import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from results.run_experiments import DEFAULT, RATES, SEEDS, build  # noqa: E402
from simulator import simulate  # noqa: E402
from student import Switch  # noqa: E402


def finished(events, mode):
    """返回 {任务: 服务时延}，只含按时完成的任务。"""
    switch, arrived, delay = Switch(), {}, {}

    def send(e):
        if e["type"] == "reset":
            return []
        if e["type"] == "request":
            arrived[e["task"]["id"]] = e["time"]
        actions = switch.step(e)
        delay.update({a[1]: e["time"] - arrived[a[1]] for a in actions if a[0] == "result"})
        return actions

    simulate(send, events, mode)
    return delay


print("到达率  两者都完成的任务: least_load / custom 时延(秒)   仅 custom 完成: 个数/组, 时延(秒)   仅 least_load 完成: 个数/组")
for rate in RATES:
    both_old, both_new, extra, lost = [], [], [], 0
    for seed in SEEDS:
        events = build(seed, **dict(DEFAULT, rate=float(rate)))
        old, new = finished(events, "least_load"), finished(events, "custom")
        both_old += [old[k] for k in old if k in new]
        both_new += [new[k] for k in old if k in new]
        extra += [new[k] for k in new if k not in old]
        lost += sum(k not in new for k in old)
    n = len(SEEDS)
    print(f"{rate:4}    {statistics.fmean(both_old):6.2f} / {statistics.fmean(both_new):6.2f}"
          f"                      {len(extra) / n:5.1f}, {statistics.fmean(extra) if extra else 0:6.2f}"
          f"                      {lost / n:5.1f}")

rows = list(csv.DictReader(open(ROOT / "results" / "raw.csv", encoding="utf-8-sig")))
print("\n同一种子下 custom 与 least_load 逐对比较（20 个种子）")
for name in ("arrival", "nodes", "failure"):
    for x in sorted({float(r["x"]) for r in rows if r["experiment"] == name}):
        pick = {(r["mode"], r["seed"]): r for r in rows if r["experiment"] == name and float(r["x"]) == x}
        diff = {key: [float(pick["custom", str(s)][key]) - float(pick["least_load", str(s)][key]) for s in SEEDS]
                for key in ("on_time", "unit_cost")}
        print(f"{name:8} {x:5}  完成率差 {100 * statistics.fmean(diff['on_time']):+5.1f} 个百分点，"
              f"更高 {sum(d > 0 for d in diff['on_time']):2} 相同 {sum(d == 0 for d in diff['on_time']):2} 更低 {sum(d < 0 for d in diff['on_time']):2}；"
              f"单位成本差 {statistics.fmean(diff['unit_cost']):+.2f}，更低 {sum(d < 0 for d in diff['unit_cost']):2}")
