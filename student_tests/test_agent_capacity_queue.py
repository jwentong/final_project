"""
自测3：Agent 满载时排队，释放后自动调度

状态：回归用例，当前实现通过。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch  # noqa: E402


def reg(aid, skills=("work",), cap=1, delay=2, cost=1, time=0):
    return {"type": "register", "time": time, "mode": "static",
            "agent": {"id": aid, "skills": list(skills), "capacity": cap,
                      "delay": delay, "cost": cost}}


def req(tid, skill="work", deadline=20, deps=(), target=None, time=0):
    return {"type": "request", "time": time, "mode": "static",
            "task": {"id": tid, "skill": skill, "deadline": deadline,
                     "deps": list(deps), "target": target}}


def test_capacity_queue():
    sw = Switch()
    sw.step(reg("A1", cap=1))
    assert sw.step(req("t1")) == [["start", "t1", "A1"]]
    # 容量已满：第二个任务必须排队，不能启动
    assert sw.step(req("t2")) == [], "满载不得派发"

    sw.step({"type": "tick", "time": 1, "mode": "static"})
    snap = sw.snapshot()
    assert snap["active"] == {"t1": "A1"}
    assert snap["waiting"] == ["t2"], "等待队列按入队顺序"

    # t1 完成：先回执，再唤醒队列里的 t2
    acts = sw.step({"type": "done", "time": 2, "mode": "static", "id": "t1", "agent": "A1"})
    assert acts == [["result", "t1"], ["start", "t2", "A1"]], f"释放后必须立即调度，实际 {acts}"
    snap = sw.snapshot()
    assert snap["active"] == {"t2": "A1"} and snap["waiting"] == []

    print("test_capacity_queue: PASS")


if __name__ == "__main__":
    test_capacity_queue()
