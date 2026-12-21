"""
自测2：分支汇合（join）任务必须等全部前驱完成

历史：早期版本用"或"判断前驱，部分前驱完成就放行后继，本用例失败；
改为逐个前驱检查 delivered 后才通过。

状态：回归用例，当前实现通过。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch  # noqa: E402


def reg(aid, skills=("calc",), cap=2, delay=2, cost=1, time=0):
    return {"type": "register", "time": time, "mode": "static",
            "agent": {"id": aid, "skills": list(skills), "capacity": cap,
                      "delay": delay, "cost": cost}}


def req(tid, skill="calc", deadline=20, deps=(), target=None, time=0):
    return {"type": "request", "time": time, "mode": "static",
            "task": {"id": tid, "skill": skill, "deadline": deadline,
                     "deps": list(deps), "target": target}}


def done(tid, aid="A", time=0):
    return {"type": "done", "time": time, "mode": "static", "id": tid, "agent": aid}


def test_join_deps():
    sw = Switch()
    sw.step(reg("A", cap=2))  # 容量 2，两个前驱可以并行
    assert sw.step(req("t1")) == [["start", "t1", "A"]]
    assert sw.step(req("t2")) == [["start", "t2", "A"]]
    # 汇合任务依赖两个前驱
    assert sw.step(req("t_join", deps=["t1", "t2"])) == [], "前驱未完成不得派发"

    snap = sw.snapshot()
    assert "t_join" in snap["waiting"], "汇合任务应停在等待队列"
    assert "t_join" not in snap["active"]

    # 只完成一个前驱：汇合任务仍不得调度
    assert sw.step(done("t1")) == [["result", "t1"]], "部分前驱完成不得调度后继"
    snap = sw.snapshot()
    assert "t_join" in snap["waiting"] and "t_join" not in snap["active"]

    # 第二个前驱完成：先交付回执，再调度汇合任务
    acts = sw.step(done("t2"))
    assert acts[0] == ["result", "t2"], "终态动作必须先返回"
    assert ["start", "t_join", "A"] in acts, "全部前驱完成后必须调度汇合任务"
    assert sw.snapshot()["active"] == {"t_join": "A"}

    print("test_join_deps: PASS")


if __name__ == "__main__":
    test_join_deps()
