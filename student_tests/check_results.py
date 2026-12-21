"""Rebuild metrics from raw task paths without using the simulator or experiment.py."""
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path


BASE = Path(__file__).resolve().parents[1] / "results"


def read_tasks():
    with gzip.open(BASE/"inputs.jsonl.gz", "rt", encoding="utf-8") as stream:
        cases = {case["case_id"]: case for case in map(json.loads, stream)}
    data = defaultdict(list)
    with gzip.open(BASE/"tasks.csv.gz", "rt", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            data[row["case_id"], row["mode"]].append(row)
    assert len(data) == 156
    for (case_id, _), group in data.items():
        events = cases[case_id]["events"]
        prices = {e["agent"]["id"]: e["agent"]["cost"]
                  for e in events if e["type"] == "register"}
        assert len({r["task"] for r in group}) == len(group) == 480
        for row in group:
            starts = row["path"].split(">") if row["path"] else []
            assert len(starts) == int(row["starts"])
            assert sum(prices[s.split("@")[1]] for s in starts) == int(row["cost"])
            if row["terminal"] == "result":
                assert int(row["arrival"]) <= int(row["end"]) < int(row["deadline"])
                assert int(row["delay"]) == int(row["end"]) - int(row["arrival"])
            else:
                assert row["terminal"] == "expire" and row["end"] == row["deadline"]
    return data


def verify(data, filename, row_count):
    with (BASE/filename).open(encoding="utf-8") as f:
        summary = list(csv.DictReader(f))
    assert len(summary) == row_count
    for row in summary:
        mode, exp, x = row["mode"], row["experiment"], row["x"]
        rate = x if exp == "arrival" else 6
        nodes = x if exp == "nodes" else 20
        pct = x if exp == "failure" else (20 if exp == "cost" else 0)
        seeds = (42, 73, 101) if row["seed"] == "all" else (row["seed"],)
        tasks = [r for seed in seeds
                 for r in data[f"s{seed}_r{rate}_n{nodes}_f{pct}", mode]]
        passed = [r for r in tasks if r["terminal"] == "result"]
        failed = [r for r in tasks if r["terminal"] == "expire"]
        total_cost = sum(int(r["cost"]) for r in tasks)
        total_time = sum(int(r["delay"]) for r in passed)
        checks = dict(requests=len(tasks), success=len(passed),
                      rate_pct=100*len(passed)/len(tasks), latency_sum=total_time,
                      mean_delay=total_time/len(passed) if passed else None,
                      total_cost=total_cost,
                      cost_per_success=total_cost/len(passed) if passed else None,
                      starts=sum(int(r["starts"]) for r in tasks),
                      retries=sum(max(0, int(r["starts"])-1) for r in tasks),
                      expired=len(failed), rejected=0)
        for key, value in checks.items():
            if value is None:
                assert not row[key]
            else:
                assert math.isclose(float(row[key]), value, abs_tol=1e-10), (key, value, row[key])
        if row["seed"] == "all" and (exp == "cost" or (exp == "arrival" and x == "10")):
            wasted = sum(int(r["cost"]) for r in failed)
            never = sum(int(r["starts"]) == 0 for r in failed)
            print(exp, mode, "success", len(passed), "expired", len(failed),
                  "never_started", never, "cost_success", total_cost-wasted,
                  "cost_expired", wasted)
    print(filename, len(summary), "rows verified")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    records = read_tasks()
    print("paths verified", sum(map(len, records.values())))
    verify(records, "runs.csv", 192)
    verify(records, "summary.csv", 64)
