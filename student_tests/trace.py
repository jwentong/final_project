"""第一阶段定向接续及同名节点恢复检查。"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from student import Switch


def step(kind, time, **fields):
    e = dict(type=kind, time=time, mode="static", **fields)
    actions = s.step(e)
    print(json.dumps(dict(event=e, actions=actions, state=s.snapshot())))
    return actions


a = dict(id="A", skills=["math"], capacity=1, delay=4, cost=2)
t = dict(id="T1", skill="math", deadline=10, target="B", deps=[])
s = Switch()
step("register", 0, agent=dict(a, id="B"))
step("register", 0, agent=a)
assert step("discover", 0, skill="math", target=None) == [["found", ["A", "B"]]]
assert step("request", 1, task=t) == [["start", "T1", "B"]]
assert step("done", 5, agent="B", id="T1") == [["result", "T1"]]
assert step("done", 5, agent="B", id="T1") == []
assert not s.snapshot()["active"]

s = Switch()
step("register", 0, agent=a)
step("request", 1, task=dict(t, target="A"))
step("offline", 2, id="A")
assert step("register", 3, agent=a) == [["start", "T1", "A"]]
assert step("done", 5, agent="A", id="T1") == []
assert step("done", 7, agent="A", id="T1") == [["result", "T1"]]
