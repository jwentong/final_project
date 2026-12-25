"""两个相继到达的请求，检验局部评分能否为紧急任务预留资源。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from results.experiment import run

events = [
    dict(type="register", time=0, agent=dict(id="A", skills=["math"], capacity=1, delay=6, cost=2)),
    dict(type="register", time=0, agent=dict(id="B", skills=["math"], capacity=1, delay=2, cost=8)),
    dict(type="request", time=0, task=dict(id="long", skill="math", target=None, deps=[], deadline=16)),
    dict(type="request", time=1, task=dict(id="urgent", skill="math", target=None, deps=[], deadline=4)),
]

if __name__ == "__main__":
    for mode, expected in [("custom", 1), ("round_robin", 2)]:
        trace = []
        metrics = run(events, mode, trace)
        for event, actions in trace:
            print(mode, event, actions)
        print(metrics)
        assert metrics["success"] == expected
    # 同刻到达即只有一秒可用，两台都无法按时完成。
    impossible = dict(events[2], task=dict(events[2]["task"], deadline=1))
    values = run(events[:2] + [impossible], "custom")
    assert values["cost"] is None and values["mean_s"] is None
    print("No success:", values)
