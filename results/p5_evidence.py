"""从 P5 原始日志复算 PPT 第 18 页指标。运行 python results/p5_evidence.py。"""
import csv
import gzip
import json
from itertools import groupby
from pathlib import Path

DATA = Path(__file__).resolve().parent / "p5"


def measure(records):
    prices, active, waiting, last_fee = {}, {}, set(), {}
    interrupted, recovered, successful = set(), set(), set()
    peak = area = total = delivered_cost = retries = previous = 0
    first = None
    for record in records:
        event = record["event"]
        kind = event["type"]
        if kind == "reset":
            continue
        now = event["time"]
        dt = now - previous
        assert dt >= 0
        if dt and waiting:
            if first is None:
                first = previous
            peak = max(peak, len(waiting))
            area += len(waiting) * dt
        previous = now
        if kind == "register":
            node = event["agent"]
            prices[node["id"]] = node["cost"]
        elif kind == "request":
            waiting.add(event["task"]["id"])
        elif kind == "offline":
            for task, owner in list(active.items()):
                if owner == event["id"]:
                    del active[task]
                    interrupted.add(task)
                    waiting.add(task)
        for op, task, *args in record["actions"]:
            if op == "start":
                waiting.remove(task)
                active[task] = args[0]
                retries += int(task in last_fee)
                last_fee[task] = prices[args[0]]
                total += last_fee[task]
            else:
                waiting.discard(task)
                if op == "result":
                    assert active[task] == event["agent"]
                    successful.add(task)
                    delivered_cost += last_fee[task]
                    if task in interrupted:
                        recovered.add(task)
                active.pop(task, None)
    assert not waiting and not active
    count = len(successful)
    return dict(first_wait_s=first, peak_waiting=peak, queue_task_seconds=area,
                interrupted_tasks=len(interrupted), retry_starts=retries,
                recovered_success=len(recovered), success=count, total_cost=total,
                delivered_attempt_cost=delivered_cost, wasted_cost=total-delivered_cost,
                extra_per_success=(total-delivered_cost)/count if count else None)


def main():
    with (DATA/"runs.csv").open(encoding="utf-8-sig") as f:
        runs = {r["run_id"]: r for r in csv.DictReader(f)}
    rows = []
    with gzip.open(DATA/"event_trace.jsonl.gz", "rt", encoding="utf-8") as f:
        for key, records in groupby(map(json.loads, f), lambda r: r["run_id"]):
            run = runs.pop(key)
            stats = measure(records)
            for field in ("total_cost", "success"):
                assert stats[field] == int(run[field])
            rows.append(dict(run_id=key, **stats))
    assert not runs
    with (DATA/"ppt_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("Checked runs:", len(rows))


if __name__ == "__main__":
    main()
