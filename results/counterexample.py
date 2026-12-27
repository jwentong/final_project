# -*- coding: utf-8 -*-
"""custom 的实测反例：宽期限根任务 + 两个紧期限后继的小型 DAG。

运行（项目根目录）：python results/counterexample.py
不调整分数或结论；原始事件、每个动作和由教师 simulator 计算的指标均保存。
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from channel import Channel             # noqa: E402
from public_cases import agent, register, request, task  # noqa: E402
from simulator import simulate           # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def build_events():
    # 编号顺序影响 least_load 的同负载平局选择；三个节点能力相同而速度/费用不同。
    nodes = [agent("A0", ["math"], capacity=1, delay=1, cost=10),   # 快而贵
             agent("A1", ["math"], capacity=1, delay=3, cost=5),    # 折中
             agent("A2", ["math"], capacity=3, delay=8, cost=1)]    # 慢而省
    events = [register(a) for a in nodes]
    # 根允许40秒；两条分支均依赖根，只允许6秒，且必须严格早于截止时刻完成。
    events.append(request(task("root", "math", deadline=40), 0))
    events.append(request(task("branch1", "math", deadline=6, deps=["root"]), 0))
    events.append(request(task("branch2", "math", deadline=6, deps=["root"]), 0))
    return events


class Tracer:
    def __init__(self):
        self.channel = Channel()
        self.log = []

    def __call__(self, event):
        actions = self.channel(event)
        self.log.append({"event": event, "actions": actions})
        return actions

    def close(self):
        self.channel.close()


def main():
    events = build_events()
    rows = []
    traces = {}
    for mode in ("random", "round_robin", "least_load", "custom"):
        tracer = Tracer()
        try:
            m = simulate(tracer, events, mode, False)
        finally:
            tracer.close()
        traces[mode] = tracer.log
        row = dict(mode=mode)
        row.update(m)
        row["P"] = (0.40 * m["rate"] + 0.25 * (1 - m["latency"])
                    + m["rate"] * (0.20 * min(1, 4 / m["cost"]) + 0.15 * m["fairness"]))
        rows.append(row)
        print(mode, m, "P=", round(row["P"], 6), flush=True)
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / "counterexample_raw.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (DATA / "counterexample_traces.json").write_text(
        json.dumps({"events_input": events, "mode_logs": traces}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print("保存", path.relative_to(ROOT), "和 counterexample_traces.json")


if __name__ == "__main__":
    main()
