"""四组对照实验，写入 results/raw.csv 与 results/summary.csv。

用法：python results/run_experiments.py
每个实验点对 20 个种子（42–61）各跑一次，同一种子下各策略收到完全相同的事件序列。
节点参数的取值范围与教师 simulator.scenario 相同。
"""
import csv
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import simulate  # noqa: E402
from student import Switch  # noqa: E402

MODES = ["static", "random", "round_robin", "least_load", "custom"]
SEEDS = range(42, 62)
SKILLS = 4
REQUESTS = 400
DEFAULT = dict(rate=4.0, nodes=16, failed=0)
RATES = [1, 2, 4, 6, 8, 10, 12]
NODES = [4, 8, 12, 16, 24, 32]
FAILED = [0, 2, 4, 6, 8, 12]            # 16 个节点中故障的个数


def build(seed, rate, nodes, failed):
    """生成一份事件序列。改变任何一个变量时，其余输入保持不变。"""
    rng = random.Random(seed)
    # 总是先生成 32 个节点再取前 n 个，节点数变化时前面的节点不变
    everyone = [agent(f"A{i:02}", [f"s{i % SKILLS}"], rng.randint(1, 4), rng.randint(1, 12), rng.randint(1, 10))
                for i in range(max(NODES))]
    order = rng.sample(range(16), 16)               # 故障先后顺序，比例增大时只增不换
    moments = [rng.uniform(0.2, 0.6) for _ in range(16)]
    used = everyone[:nodes]
    events = [register(a) for a in used]
    clock = 0.0
    for i in range(REQUESTS):
        clock += rng.expovariate(1.0)               # 单位速率的到达间隔，下面按到达率缩放
        now = round(clock / rate, 3)
        window = rng.randint(12, 60)                # 允许时长不随到达率变化
        events.append(request(task(f"T{i}", f"s{rng.randrange(SKILLS)}", round(now + window, 3)), now))
    span = clock / rate
    for i in order[:failed]:
        events.append(event("offline", round(moments[i] * span, 3), id=used[i]["id"]))
    return events


def run(job):
    experiment, x, setting, mode, seed = job
    box, arrived, delays = {}, {}, []

    def send(e):
        if e["type"] == "reset":
            box["switch"] = Switch()
            return []
        if e["type"] == "request":
            arrived[e["task"]["id"]] = e["time"]
        actions = box["switch"].step(e)
        delays.extend(e["time"] - arrived[a[1]] for a in actions if a[0] == "result")
        return actions

    m = simulate(send, build(seed, **setting), mode)
    return dict(experiment=experiment, x=x, mode=mode, seed=seed, **setting,
                on_time=m["rate"], service_delay=statistics.fmean(delays) if delays else "",
                unit_cost=m["cost"] if m["cost"] is not None else "",
                fairness=m["fairness"], blocked=m["blocked"], utilization=m["utilization"])


def main():
    points = ([("arrival", r, dict(DEFAULT, rate=float(r))) for r in RATES]
              + [("nodes", n, dict(DEFAULT, nodes=n)) for n in NODES]
              + [("failure", round(100 * f / 16, 1), dict(DEFAULT, failed=f)) for f in FAILED]
              + [("cost", 0, dict(DEFAULT))])
    jobs = [(name, x, s, mode, seed) for name, x, s in points for mode in MODES for seed in SEEDS]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(run, jobs, chunksize=8))
    write("raw.csv", rows)

    summary = []
    for name, x, _ in points:
        for mode in MODES:
            part = [r for r in rows if (r["experiment"], r["x"], r["mode"]) == (name, x, mode)]
            line = dict(experiment=name, x=x, mode=mode, runs=len(part))
            for key in ("on_time", "service_delay", "unit_cost", "fairness", "blocked", "utilization"):
                values = [r[key] for r in part if r[key] != ""]
                line[key] = round(statistics.fmean(values), 4) if values else ""
                line[key + "_ci95"] = round(1.96 * statistics.stdev(values) / len(values) ** 0.5, 4) if len(values) > 1 else ""
            summary.append(line)
    write("summary.csv", summary)
    for line in summary:
        print(f"{line['experiment']:8} {line['x']:>5} {line['mode']:12} 按时完成 {line['on_time']:.3f}  "
              f"时延 {line['service_delay']:.2f}  单位成本 {line['unit_cost']:.2f}  公平 {line['fairness']:.3f}  拒绝 {line['blocked']:.3f}")


def write(name, rows):
    with open(ROOT / "results" / name, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, rows[0].keys())
        out.writeheader()
        out.writerows(rows)


if __name__ == "__main__":
    main()
