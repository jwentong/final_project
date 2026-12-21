"""custom 不如 least_load 的一个反例。用法：python results/counterexample.py

A 便宜（费用 1），B 贵（费用 10），耗时都是 5 秒，各一个并发位。
T1、T2 同时到达，截止时刻第 12 秒，A 在第 4 秒下线且不再恢复。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import simulate  # noqa: E402
from student import Switch  # noqa: E402

EVENTS = [register(agent("A", delay=5, cost=1)), register(agent("B", delay=5, cost=10)),
          request(task("T1", deadline=12)), request(task("T2", deadline=12)), event("offline", 4, id="A")]

for mode in ("least_load", "custom"):
    switch = Switch()
    print(f"\n{mode}")

    def send(e):
        if e["type"] == "reset":
            return []
        actions = switch.step(e)
        print(f"  第 {e['time']:>2} 秒  {e['type']:8} {actions}")
        return actions

    m = simulate(send, EVENTS, mode)
    print(f"  按时完成率 {m['rate']:.0%}，单位成功成本 {m['cost']:.2f}")
