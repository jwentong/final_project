"""从压缩原始记录独立汇总，既不导入 student，也不导入 simulate。"""
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path

here = Path(__file__).resolve().parent
rows = list(csv.DictReader((here / "summary.csv").open(encoding="utf8")))
groups = defaultdict(dict)
with gzip.open(here / "raw.jsonl.gz", "rt", encoding="utf8") as stream:
    for row, line in zip(rows, stream, strict=True):
        data = json.loads(line)
        assert all(str(v if v is not None else "") == row[k] for k, v in data["summary"].items())
        inputs, costs, jobs, ended, delays, loads, runs = [], {}, {}, set(), [], {}, Counter()
        total = 0
        for e, actions in data["trace"]:
            now, kind = e["time"], e["type"]
            if kind in ("request", "register", "offline"):
                inputs.append({k: v for k, v in e.items() if k != "mode"})
            if kind == "request":
                t = e["task"]
                jobs[t["id"]] = now, t["deadline"]
            elif kind == "register":
                a = e["agent"]
                costs[a["id"]] = a["cost"]
            elif kind == "offline":
                loads = {k: v for k, v in loads.items() if v != e["id"]}
            for op, k, *args in actions:
                assert k in jobs and k not in ended
                if op == "start":
                    assert k not in loads
                    loads[k] = args[0]
                    runs[k] += 1
                    total += costs[args[0]]
                else:
                    if op == "result":
                        assert kind == "done" and e["id"] == k and loads[k] == e["agent"]
                        assert now < jobs[k][1]
                        delays.append(now - jobs[k][0])
                    elif op == "expire":
                        assert now >= jobs[k][1]
                    else:
                        assert op == "reject"
                    loads.pop(k, None)
                    ended.add(k)
        n = len(delays)
        assert not loads and ended == set(jobs) and len(jobs) == int(row["requests"])
        assert n == int(row["success"]) and total == int(row["bill"])
        assert math.isclose(n / len(jobs), float(row["rate"]))
        assert sum(runs.values()) == int(row["starts"])
        if n:
            assert math.isclose(sum(delays) / n, float(row["mean_s"]))
            assert math.isclose(total / n, float(row["cost"]))
        else:
            assert not row["mean_s"] and not row["cost"]
        key = row["axis"], row["x"]
        groups[key][row["mode"]] = inputs
        if key[0] == "offline" and row["mode"] == "custom":
            print(f'{key[1]}% offline: starts={sum(runs.values())}, retries={sum(runs.values())-len(runs)}')
assert len(groups) == 23 and len(rows) == 92
for group in groups.values():
    assert len(group) == 4 and all(seq == group["custom"] for seq in group.values())
print("PASS: 23 identical-input comparisons / 92 traces / 44160 requests")
