"""仅依据原始事件与任务日志复核汇总，不导入交换机或仿真器。"""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path

base = Path(__file__).resolve().parent
inputs = {}
with (base/"inputs.jsonl").open(encoding="utf8") as f:
    for line in f:
        data = json.loads(line)
        events = data["events"]
        nodes = {e["agent"]["id"]:e["agent"] for e in events if e["type"]=="register"}
        tasks = {e["task"]["id"]:e for e in events if e["type"]=="request"}
        offline = {e["id"]:e["time"] for e in events if e["type"]=="offline"}
        inputs[data["point"]] = nodes, tasks, offline

logs = defaultdict(dict)
with (base/"tasks.csv").open(encoding="utf8") as f:
    for row in csv.DictReader(f):
        key = row["point"], row["mode"]
        assert row["task"] not in logs[key]
        logs[key][row["task"]] = row

count = 0
with (base/"summary.csv").open(encoding="utf8") as f:
    for r in csv.DictReader(f):
        nodes, tasks, offline = inputs[r["point"]]
        rows = logs.pop((r["point"], r["mode"]))
        assert rows.keys()==tasks.keys()
        cost, times = 0, []
        retried = rescued = useful = 0
        for k, row in rows.items():
            request = tasks[k]
            task = request["task"]
            arrival, end = float(row["arrival"]), float(row["end"])
            assert arrival == request["time"] and arrival <= end <= task["deadline"]
            paid, finish = 0, None
            for start in filter(None, row["starts"].split("|")):
                node, stamp = start.split("@")
                stamp = float(stamp)
                assert arrival <= stamp <= end and stamp <= offline.get(node, math.inf)
                assert task["skill"] in nodes[node]["skills"]
                paid += nodes[node]["cost"]
                finish = stamp + nodes[node]["delay"]
            retried += "|" in row["starts"]
            assert paid == int(row["paid"])
            cost += paid
            if row["outcome"]=="result":
                assert end == finish and end < task["deadline"]
                times.append(end-arrival)
                useful += nodes[node]["cost"]
                rescued += "|" in row["starts"]
            elif row["outcome"]=="expire":
                assert end == task["deadline"]
            else:
                assert row["outcome"]=="reject"
        n = len(times)
        assert retried == int(r["retried"]) and rescued == int(r["rescued"])
        assert useful == int(r["useful_paid"]) and cost-useful == int(r["lost_paid"])
        assert cost==int(r["paid"]) and n==int(r["success"])
        assert math.isclose(n/len(tasks),float(r["rate"]))
        if n:
            assert math.isclose(sum(times)/n,float(r["mean_seconds"]))
            assert math.isclose(cost/n,float(r["cost"]))
        else:
            assert not r["cost"] and not r["mean_seconds"]
        count += len(tasks)
assert not logs and count == 45600
print("PASS:", len(inputs), "inputs,", count, "records, per-start charges, finish times, retries, successful retries, wasted fees, rate, mean seconds, cost")
