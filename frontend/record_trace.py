"""用教师 simulator 跑一个场景，并用同一个 Switch 录下每个事件的动作与快照，供前端回放。

用法（在项目根目录）：
    python frontend/record_trace.py --group 1 --seed 42 --size 20 --mode custom
    python frontend/record_trace.py --all      # 生成默认三份轨迹：group1/group6/group7

输出：frontend/traces/<name>.json
"""

import argparse
import json
import sys
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parent
ROOT = FRONTEND_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulator import scenario, simulate
from student import Switch

DEFAULT_TRACES = [
    ("group1_seed42.json", 1, 42, 20, "custom"),
    ("group6_seed42.json", 6, 42, 30, "custom"),
    ("group7_seed42.json", 7, 42, 40, "custom"),
]


def node_view(switch):
    return [{
        "id": nid, "skills": sorted(node["skills"]), "capacity": node["capacity"],
        "delay": node["delay"], "cost": node["cost"], "busy": node["busy"],
        "online": node["online"],
    } for nid, node in sorted(switch.nodes.items())]


def record(group, seed, size, mode, out):
    switch = Switch()
    records = []

    def send(event):
        if event["type"] == "reset":
            switch.__init__()
            return []
        actions = switch.step(event)
        records.append({
            "time": event.get("time", 0),
            "event": event,
            "actions": actions,
            "snapshot": switch.snapshot(),
            "nodes": node_view(switch),
        })
        return actions

    metrics = simulate(send, scenario(group, seed, size), mode)
    payload = {
        "group": group, "seed": seed, "size": size, "mode": mode,
        "metrics": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in metrics.items()},
        "events": records,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out} ({len(records)} events, {out.stat().st_size} bytes)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--mode", default="custom")
    parser.add_argument("--out", default="")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    folder = FRONTEND_DIR / "traces"
    if args.all:
        for name, group, seed, size, mode in DEFAULT_TRACES:
            record(group, seed, size, mode, folder / name)
        return
    out = Path(args.out) if args.out else folder / f"group{args.group}_seed{args.seed}.json"
    record(args.group, args.seed, args.size, args.mode, out)


if __name__ == "__main__":
    main()
