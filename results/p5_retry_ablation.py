"""使用教师仿真器重放 E3，按相同输入配对比较开启与关闭故障改派。"""
import argparse
import csv
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simulator import simulate
from student import Switch
from p5_experiments import N_TASKS, PARAMS, SEEDS, digest, make_events, write_csv


class WithoutFaultRetry(Switch):
    """保留失效任务等待原截止时刻，并阻止它们占用新的并发位。"""

    def _try_start(self, task_id, now, mode):
        if task_id in self.interrupted:
            return None
        return super()._try_start(task_id, now, mode)


def run(events, switch_type):
    switch = switch_type()
    successes = set()
    interrupted = set()
    statuses = {}
    total_cost = 0
    nodes = {}

    def send(event):
        nonlocal total_cost
        kind = event["type"]
        if kind == "reset":
            return []
        if kind == "register":
            node = event["agent"]
            nodes[node["id"]] = node
        actions = switch.step(event)
        if kind == "offline":
            interrupted.update(switch.interrupted)
        for action, task_id, *args in actions:
            if action == "start":
                if switch_type is WithoutFaultRetry and task_id in interrupted:
                    raise AssertionError(f"关闭改派后任务仍被派发：{task_id}")
                total_cost += nodes[args[0]]["cost"]
            else:
                if task_id in statuses:
                    raise AssertionError(f"任务有多个终态：{task_id}")
                statuses[task_id] = action
                if action == "result":
                    successes.add(task_id)
        return actions

    metrics = simulate(send, events, mode="custom")
    if len(statuses) != N_TASKS:
        raise AssertionError("存在未结束或非预期的任务")
    if not math.isclose(metrics["rate"], len(successes) / N_TASKS):
        raise AssertionError("按时交付数与教师仿真器不一致")
    if successes and not math.isclose(metrics["cost"], total_cost / len(successes)):
        raise AssertionError("单位成功成本与教师仿真器不一致")
    return successes, interrupted, statuses, total_cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "p5_retry_ablation")
    args = parser.parse_args()
    archive = ROOT / "results" / "p5" / "runs.csv"
    with archive.open(encoding="utf-8-sig", newline="") as source:
        refs = {(r["condition"], int(r["seed"])): r for r in csv.DictReader(source)
                if r["experiment"] == "E3" and r["policy"] == "custom"}

    paired = []
    task_rows = []
    for condition, nodes, interval, offline, _ in PARAMS["E3"]:
        for seed in SEEDS:
            events = make_events(seed, nodes, interval, offline)
            event_hash = digest(events)
            ref = refs[condition, seed]
            if event_hash != ref["input_sha256"]:
                raise AssertionError("配对实验输入与 E3 原始输入不一致")
            with_retry, interrupted, outcomes_on, cost_on = run(events, Switch)
            no_retry, interrupted_off, outcomes_off, cost_off = run(events, WithoutFaultRetry)
            if event_hash != digest(events):
                raise AssertionError("仿真过程中输入被修改")
            if len(with_retry) != int(ref["success"]) or not math.isclose(
                cost_on, float(ref["total_cost"])
            ):
                raise AssertionError("开启改派的复测结果与 E3 不一致")
            if not offline and (outcomes_on, cost_on) != (outcomes_off, cost_off):
                raise AssertionError("无故障时两组应该一致")
            if interrupted_off & no_retry:
                raise AssertionError("关闭改派时中断任务不应成功")
            gained = with_retry - no_retry
            lost = no_retry - with_retry
            recovered = with_retry & interrupted
            if not recovered <= gained:
                raise AssertionError("实验组中断后成功的任务必须计入新增成功")
            paired.append(dict(
                condition=condition, offline_nodes=offline, seed=seed, input_sha256=event_hash,
                requests=N_TASKS, interrupted=len(interrupted), recovered=len(recovered),
                success_with_retry=len(with_retry), success_without_retry=len(no_retry),
                only_with_retry=len(gained), only_without_retry=len(lost),
                net_success=len(gained) - len(lost),
                cost_with_retry=cost_on, cost_without_retry=cost_off,
            ))
            for task_id, on in outcomes_on.items():
                task_rows.append(dict(
                    condition=condition, seed=seed, task_id=task_id,
                    interrupted_with_retry=int(task_id in interrupted),
                    interrupted_without_retry=int(task_id in interrupted_off),
                    outcome_with_retry=on, outcome_without_retry=outcomes_off[task_id],
                ))

    summary = []
    keys = ("requests", "interrupted", "recovered", "success_with_retry", "success_without_retry",
            "only_with_retry", "only_without_retry", "net_success", "cost_with_retry", "cost_without_retry")
    for _, _, _, offline, _ in PARAMS["E3"]:
        group = [r for r in paired if r["offline_nodes"] == offline]
        totals = {key: sum(r[key] for r in group) for key in keys}
        summary.append(dict(offline_nodes=offline, seed_pairs=len(group), **totals,
                            net_rate_pp=100 * totals["net_success"] / totals["requests"],
                            net_success_seed_min=min(r["net_success"] for r in group),
                            net_success_seed_max=max(r["net_success"] for r in group)))
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in [("paired_runs", paired), ("task_outcomes", task_rows), ("summary", summary)]:
        write_csv(args.out / f"{name}.csv", data)
    print(f"{len(paired)} pairs, {len(task_rows)} paired task outcomes checked.")
    for row in summary:
        print(row)


if __name__ == "__main__":
    main()
