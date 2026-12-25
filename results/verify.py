"""仅按保存的原始事件复核结果，不导入交换机或仿真器。"""
from collections import Counter, defaultdict
import csv
import gzip
import json
from math import isclose
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def rows(name):
    with (ROOT / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def check():
    runs = rows("runs.csv")
    totals = defaultdict(Counter)
    inputs, jobs, seen = {}, {}, set()
    with gzip.open(ROOT / "events.jsonl.gz", "rt", encoding="utf-8") as f:
        for row, line in zip(runs, f, strict=True):
            data = json.loads(line)
            key = tuple(row[k] for k in ("axis", "x", "seed", "mode"))
            assert key == tuple(str(data[k]) for k in ("axis", "x", "seed", "mode"))
            assert key not in seen
            seen.add(key)
            submitted, nodes, live, ends = {}, {}, {}, set()
            counters = Counter()
            started = set()
            business, tasks = [], []
            for e, actions in data["trace"]:
                now, kind = e["time"], e["type"]
                assert e["mode"] == row["mode"]
                if kind in ("request", "register", "offline"):
                    business.append({k: v for k, v in e.items() if k != "mode"})
                if kind == "request":
                    t = e["task"]
                    submitted[t["id"]] = (now, t["deadline"])
                    tasks.append((t["id"], t["skill"], t["deadline"] - now))
                    assert now == (len(tasks)-1)//12 * 12 / int(row["arrival_rps"])
                elif kind == "offline":
                    assert now == 13
                    del nodes[e["id"]]
                    live = {k:v for k,v in live.items() if v[0] != e["id"]}
                elif kind == "register":
                    a = e["agent"]
                    nodes[a["id"]] = a
                for op, job, *args in actions:
                    assert job not in ends
                    arrival, deadline = submitted[job]
                    if op == "start":
                        a = nodes[args[0]]
                        assert job not in live and now < deadline
                        live[job] = (a["id"], now + a["delay"])
                        counters.update(starts=1, retries=int(job in started), bill=a["cost"])
                        started.add(job)
                    else:
                        if op == "result":
                            assert kind == "done" and e["id"] == job and now < deadline
                            assert live[job] == (e["agent"], now)
                            counters.update(success=1, seconds=now-arrival)
                        elif op == "expire":
                            assert now >= deadline
                        else:
                            assert op == "reject" and job not in live
                        live.pop(job, None)
                        ends.add(job)
            assert not live and ends == submitted.keys()
            assert len(nodes) == int(row["nodes"]) - int(row["offline"])
            assert tasks == jobs.setdefault(key[2], tasks)
            assert business == inputs.setdefault(key[:3], business)
            counters["requests"] = len(submitted)
            for field in ("requests", "success", "bill", "seconds", "retries", "starts"):
                assert float(row[field]) == counters[field]
            assert isclose(float(row["rate"]), counters["success"]/len(submitted))
            totals[key[0], key[1], key[3]].update(counters)

    summary = rows("summary.csv")
    for row in summary:
        c = totals.pop((row["axis"], row["x"], row["mode"]))
        for field in c:
            assert c[field] == float(row[field])
        assert isclose(float(row["rate_pct"]), 100*c["success"]/c["requests"])
        for field, numerator in [("mean_s", "seconds"), ("unit_cost", "bill")]:
            if c["success"]:
                assert isclose(float(row[field]), c[numerator]/c["success"])
            else:
                assert not row[field]
    assert not totals and len(seen) == 228 and len(summary) == 76
    print(f"OK: {len(seen)} runs, {len(inputs)} matched input sets, {len(summary)} aggregates")


if __name__ == "__main__":
    check()
