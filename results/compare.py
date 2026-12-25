"""在项目根目录执行 python -m results.compare。只使用标准库和课程仓库模块。"""
import argparse
import csv
import json
import random
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from channel import Channel
from public_cases import agent, event, register, request, task
from simulator import scenario, simulate

ROOT = Path(__file__).resolve().parent
MODES = ("random", "round_robin", "least_load", "custom")
SEED = 42
SIZE = 600
RATES = (1, 2, 3, 4, 5, 6, 8, 10)
COUNTS = (12, 24, 36, 48, 60)
FAILURES = (0, 3, 6, 9, 12, 15, 18)
BASE_NODES, BASE_RATE, FAULT_TIME = 24, 5, 30
SKILLS = ("math", "text", "image", "search")
# 每个区块包含 4 种能力，每种能力有以下 3 类节点。元组为容量、时延、费用。
PROFILES = ((2, 9, 2), (1, 5, 4), (1, 3, 8))


def make_nodes(count):
    nodes = []
    for _ in range(count // (len(SKILLS) * len(PROFILES))):
        for skill in SKILLS:
            for capacity, delay, cost in PROFILES:
                nodes.append(agent(f"A{len(nodes):02}", [skill], capacity, delay, cost))
    return nodes


def workload():
    """固定一批到达时间、能力与允许时长。基准窗口为 600 秒，时间精度为毫秒。"""
    rng = random.Random(SEED)
    times = sorted(rng.sample(range(SIZE * 1000), SIZE))
    return [(t, rng.choice(SKILLS), rng.randint(6, 24)) for t in times]


def cases():
    jobs = workload()
    nodes = make_nodes(BASE_NODES)
    # 先固定抽样顺序，再依次取前 k 个，故障集合随比例增加而扩展。
    order = random.Random(SEED).sample([a["id"] for a in nodes], BASE_NODES)

    def inputs(rate=BASE_RATE, count=BASE_NODES, failures=0):
        data = [register(a) for a in make_nodes(count)]
        data.extend(event("offline", FAULT_TIME, id=i) for i in order[:failures])
        for i, (ms, skill, ttl) in enumerate(jobs):
            now = ms // (1000 * rate)
            data.append(request(task(f"T{i}", skill, now + ttl), now))
        return sorted(data, key=lambda e: e["time"])

    for rate in RATES:
        yield "arrival", rate, inputs(rate=rate)
    for n in COUNTS:
        yield "nodes", n, inputs(count=n)
    for k in FAILURES:
        yield "fault", 100 * k / BASE_NODES, inputs(failures=k)
    # 复用教师的混合业务场景，包含前驱约束、下线与恢复。
    yield "cost", 8, scenario(8, SEED, SIZE)


def run(events, mode, channel):
    """旁路记录动作，由原版仿真器检查合法性并推进时间。每次 simulate 都先 reset。"""
    jobs, prices = {}, {}

    def record(e):
        actions = channel(e)
        if e["type"] == "reset":
            return actions
        now = e["time"]
        if e["type"] == "register":
            a = e["agent"]
            prices[a["id"]] = a["cost"]
        if e["type"] == "request":
            t = e["task"]
            jobs[t["id"]] = dict(task=t["id"], skill=t["skill"], arrival_s=now,
                                 deadline_s=t["deadline"], attempts=[], fee=0)
        for op, tid, *args in actions:
            row = jobs[tid]
            if op == "start":
                node = args[0]
                row["attempts"].append(f"{now}@{node}")
                row["fee"] += prices[node]
            else:
                seconds = now - row["arrival_s"] if op == "result" else None
                row.update(status=op, end_s=now, latency_s=seconds)
        return actions

    metrics = simulate(record, events, mode)
    details = list(jobs.values())
    for row in details:
        row["attempts"] = "|".join(row["attempts"])
    ok = [r for r in details if r["status"] == "result"]
    n, success = len(details), len(ok)
    total = sum(r["fee"] for r in details)
    unit = total / success if success else None
    seconds = sum(r["latency_s"] for r in ok) / success if success else None
    if n != SIZE or success / n != metrics["rate"] or unit != metrics["cost"]:
        raise ValueError("逐任务统计与教师仿真器不一致")
    summary = dict(requests=n, success=success, rate_pct=100 * success / n,
                   mean_latency_s=seconds, total_cost=total, unit_cost=unit,
                   expired=sum(r["status"] == "expire" for r in details),
                   rejected=sum(r["status"] == "reject" for r in details),
                   normalized_latency=metrics["latency"], fairness=metrics["fairness"])
    return summary, details


def save_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def experiment(folder):
    from .charts import draw
    data = folder / "data"
    data.mkdir(exist_ok=True)
    summaries, inputs = [], {}
    params = dict(seed=SEED, requests=SIZE, modes=MODES, rates_per_s=RATES,
                  node_counts=COUNTS, offline_counts=FAILURES, fault_time_s=FAULT_TIME,
                  base_nodes=BASE_NODES, base_rate_per_s=BASE_RATE, cost_group=8,
                  profiles_capacity_delay_cost=PROFILES, skills=SKILLS, ttl_range_s=[6, 24])
    # 一个实验点内的四种策略使用同一个 events 列表。通道只向交换机发送当前事件。
    with closing(Channel()) as channel:
        for name, value, events in cases():
            key = f"{name}_{value:g}"
            print(f"{key:16}", end=" ", flush=True)
            inputs[key] = events
            rows = []
            for mode in MODES:
                stats, jobs = run(events, mode, channel)
                summaries.append(dict(case=key, experiment=name, x=value, mode=mode, **stats))
                rows.extend(dict(mode=mode, **job) for job in jobs)
                print(f"{mode} {stats['success']}/{SIZE}", end="  ", flush=True)
            print()
            save_csv(data / f"{key}.csv", rows)
    save_csv(data / "summary.csv", summaries)
    with (data / "parameters.json").open("w", encoding="utf-8", newline="\n") as f:
        json.dump(params, f, ensure_ascii=False, indent=2)
        f.write("\n")
    # 每行一个事件，便于查找故障时刻和原始请求。
    with (data / "inputs.json").open("w", encoding="utf-8", newline="\n") as f:
        groups = []
        for key, events in inputs.items():
            lines = ",\n".join("    " + json.dumps(e, ensure_ascii=False) for e in events)
            groups.append(f'  "{key}": [\n{lines}\n  ]')
        f.write("{\n" + ",\n".join(groups) + "\n}\n")
    draw(summaries, folder / "figures", MODES)
    print(f"完成 {len(inputs)} 个实验点、{len(summaries)} 次仿真，已核对成功率和单位成功成本。")


def main():
    parser = argparse.ArgumentParser(description="在项目根目录运行四组调度策略实验")
    parser.add_argument("--check", action="store_true", help="在临时目录重新仿真并比对原始数据及图表")
    if not parser.parse_args().check:
        experiment(ROOT)
        print("汇总表 results/data/summary.csv，图表 results/figures/")
        return
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        experiment(folder)
        different = []
        for fresh in folder.glob("*/*"):
            saved = ROOT / fresh.relative_to(folder)
            if not saved.is_file() or saved.read_text("utf-8") != fresh.read_text("utf-8"):
                different.append(str(saved.relative_to(ROOT)))
        if different:
            raise SystemExit("以下文件缺失或复现结果不一致，原文件已保留：" + "、".join(different))
        print("复现通过：输入、参数、逐任务记录、汇总表和 4 张图均一致。")


if __name__ == "__main__":
    main()
