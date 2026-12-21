"""Paired, deterministic experiments using the unmodified course simulator."""
import argparse
import csv
import gzip
import io
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from public_cases import agent, event, register, request, task
from simulator import simulate
from student import Switch


SEEDS = (42, 73, 101)
MODES = ("random", "round_robin", "least_load", "custom")
SKILLS = ("math", "code", "text", "vision")
PROFILES = ((4, 8), (6, 6), (8, 4), (10, 3), (14, 2))
COUNT, OFFLINE_TIME = 480, 20
FIELDS = ("experiment x mode seed requests success rate_pct latency_sum mean_delay "
          "total_cost cost_per_success starts retries expired rejected blocked_pct "
          "normalized_latency fairness utilization throughput").split()
TASK_FIELDS = ("case_id mode task skill arrival deadline terminal end delay "
               "starts cost path").split()
FAIL_FIELDS = "case_id seed failure_pct offline_time node skill".split()


def comparisons():
    """Map chart labels to unique (rate, node count, failure percentage) triples."""
    for rate in (2, 4, 6, 8, 10):
        yield "arrival", rate, (rate, 20, 0)
    for n in (12, 16, 20, 24, 28):
        yield "nodes", n, (6, n, 0)
    for pct in (0, 20, 40, 60, 80):
        yield "failure", pct, (6, 20, pct)
    yield "cost", None, (6, 20, 20)


def build_case(seed, rate, n, pct):
    # The workload is drawn before the time transformation. Failure order uses
    # a second random stream so adding nodes cannot change request attributes.
    rng = random.Random(seed)
    specs = [(rng.choice(SKILLS), rng.randint(12, 36)) for _ in range(COUNT)]
    events = []
    for i in range(n):
        rack, skill = divmod(i, len(SKILLS))
        delay, cost = PROFILES[(rack + skill) % len(PROFILES)]
        node = agent(f"N{i:02}", [SKILLS[skill]], capacity=2, delay=delay, cost=cost)
        events.append(register(node))

    racks = list(range(n // len(SKILLS)))
    random.Random(seed + 1000).shuffle(racks)
    for rack in racks[:len(racks) * pct // 100]:
        for j in range(len(SKILLS)):
            events.append(event("offline", OFFLINE_TIME, id=f"N{rack*len(SKILLS)+j:02}"))
    for i, (skill, budget) in enumerate(specs):
        arrival = i // rate
        events.append(request(task(f"T{i:03}", skill, arrival + budget), arrival))
    # Stable order at t=20: simultaneous outages precede new external calls.
    events.sort(key=lambda item: item["time"])
    return {"case_id": f"s{seed}_r{rate}_n{n}_f{pct}", "seed": seed,
            "rate": rate, "n": n, "pct": pct, "events": events}


def verify_pairing(cases):
    """Fail fast on an accidental change to other experimental variables."""
    baseline = [e for e in cases[6, 20, 0]["events"] if e["type"] == "request"]
    maximum = [e for e in cases[6, 28, 0]["events"] if e["type"] == "register"]
    prior = set()
    for (rate, n, pct), case in cases.items():
        events = case["events"]
        nodes = [e for e in events if e["type"] == "register"]
        requests = [e for e in events if e["type"] == "request"]
        offline = {e["id"] for e in events if e["type"] == "offline"}
        assert nodes == maximum[:n] and len(offline) * 100 == n * pct
        if pct:
            assert prior.issubset(offline)
            prior = offline
        for i, (old, new) in enumerate(zip(baseline, requests, strict=True)):
            shift = new["time"] - old["time"]
            assert new["time"] == i // rate
            assert new["task"] == dict(old["task"], deadline=old["task"]["deadline"] + shift)


class Recorder:
    """Pass through each event; observe actual actions without changing them."""

    def __init__(self):
        self.switch = Switch()
        self.nodes = {}
        self.tasks = {}

    def __call__(self, e):
        kind = e["type"]
        if kind == "reset":
            # Each simulation gets its own fresh Recorder and Switch.
            assert not self.tasks and not self.nodes
            return []
        now = e["time"]
        if kind == "register":
            a = e["agent"]
            self.nodes[a["id"]] = a
        elif kind == "offline":
            del self.nodes[e["id"]]
        elif kind == "request":
            t = e["task"]
            self.tasks[t["id"]] = dict(skill=t["skill"], arrival=now,
                                       deadline=t["deadline"], path=[], cost=0)
        actions = self.switch.step(e)
        for op, k, *args in actions:
            row = self.tasks[k]
            assert "terminal" not in row
            if op == "start":
                node, = args
                row["cost"] += self.nodes[node]["cost"]
                row["path"].append(f"{now}@{node}")
            else:
                assert op in {"result", "reject", "expire"}
                row.update(terminal=op, end=now, starts=len(row["path"]),
                           delay=now-row["arrival"] if op == "result" else None)
        return actions


def ratios(row):
    n, done = row["requests"], row["success"]
    row.update(rate_pct=100 * done / n, blocked_pct=100 * row["rejected"] / n,
               mean_delay=row["latency_sum"] / done if done else None,
               cost_per_success=row["total_cost"] / done if done else None)
    return row


def run(case, mode, writer):
    recorder = Recorder()
    metrics = simulate(recorder, case["events"], mode)
    snap = recorder.switch.snapshot()
    assert not snap["waiting"] and not snap["active"]
    assert snap["online"] == sorted(recorder.nodes)
    rows = recorder.tasks
    done = [r for r in rows.values() if r["terminal"] == "result"]
    assert all(r["arrival"] <= r["end"] < r["deadline"] for r in done)
    normalized = sum(r["delay"]/(r["deadline"]-r["arrival"]) for r in done)
    result = ratios(dict(
        seed=case["seed"], mode=mode, requests=len(rows), success=len(done),
        latency_sum=sum(r["delay"] for r in done),
        total_cost=sum(r["cost"] for r in rows.values()),
        starts=sum(r["starts"] for r in rows.values()),
        retries=sum(max(0, r["starts"] - 1) for r in rows.values()),
        expired=sum(r["terminal"] == "expire" for r in rows.values()),
        rejected=sum(r["terminal"] == "reject" for r in rows.values()),
        normalized_latency=(normalized + len(rows) - len(done)) / len(rows),
        fairness=metrics["fairness"], utilization=metrics["utilization"],
        throughput=metrics["throughput"]))
    assert len(rows) == COUNT == len(done) + result["expired"] + result["rejected"]
    for name, value in (("rate", result["rate_pct"]/100), ("latency", result["normalized_latency"]),
                        ("blocked", result["blocked_pct"]/100), ("cost", result["cost_per_success"])):
        expected = metrics[name]
        if expected is None or value is None:
            assert expected is value
        else:
            assert math.isclose(expected, value, abs_tol=1e-12), (name, value, expected)
    for key, row in rows.items():
        writer.writerow(dict(row, case_id=case["case_id"], mode=mode, task=key,
                             path=">".join(row["path"])))
    return result


def aggregate(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["experiment"], row["x"], row["mode"]].append(row)
    for (exp, x, mode), group in grouped.items():
        assert [r["seed"] for r in group] == list(SEEDS)
        result = dict(experiment=exp, x=x, mode=mode, seed="all")
        for name in ("requests", "success", "latency_sum", "total_cost",
                     "starts", "retries", "expired", "rejected"):
            result[name] = sum(r[name] for r in group)
        for name in ("normalized_latency", "fairness", "utilization", "throughput"):
            result[name] = statistics.fmean(r[name] for r in group)
        yield ratios(result)


def table(columns, rows=()):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf, writer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="recompute without writing")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to keep all validation assertions enabled.")
    raw, tw = table(TASK_FIELDS)
    failures, fw = table(FAIL_FIELDS)
    inputs, rows = [], []
    points = list(comparisons())
    for seed in SEEDS:
        cases = {key: build_case(seed, *key) for key in dict.fromkeys(k for _, _, k in points)}
        verify_pairing(cases)
        observed = {}
        for key, case in cases.items():
            inputs.append(json.dumps(case, separators=(",", ":")) + "\n")
            skills = {e["agent"]["id"]: e["agent"]["skills"][0]
                      for e in case["events"] if e["type"] == "register"}
            for e in case["events"]:
                if e["type"] == "offline":
                    fw.writerow(dict(case_id=case["case_id"], seed=seed, failure_pct=case["pct"],
                                     offline_time=e["time"], node=e["id"], skill=skills[e["id"]]))
            for mode in MODES:
                observed[key, mode] = run(case, mode, tw)
        for exp, x, key in points:
            for mode in MODES:
                rows.append(dict(observed[key, mode], experiment=exp, x=mode if x is None else x))
        print(f"seed {seed} verified {len(observed)} independent simulations")
    outputs = {"inputs.jsonl.gz": "".join(inputs), "tasks.csv.gz": raw.getvalue(),
               "failures.csv": failures.getvalue(), "runs.csv": table(FIELDS, rows)[0].getvalue(),
               "summary.csv": table(FIELDS, aggregate(rows))[0].getvalue()}
    for filename, text in outputs.items():
        path = HERE / filename
        data = text.encode("utf-8")
        if args.check:
            existing = path.read_bytes()
            if filename.endswith(".gz"):
                existing = gzip.decompress(existing)
            if data != existing:
                raise ValueError(f"Mismatch in {filename}")
        else:
            path.write_bytes(gzip.compress(data, compresslevel=6, mtime=0)
                             if filename.endswith(".gz") else data)
    print(f"{len(inputs)} unique inputs, {len(inputs) * len(MODES)} simulations, "
          f"{len(rows)} chart rows. Checks passed.")


if __name__ == "__main__":
    main()
