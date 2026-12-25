"""
自测1：超时优先级（expire > result）

协议要求：同一时刻依次处理超时、完成、其他输入。
仿真器把 tick 事件以更高优先级入队，所以 Switch 在 deadline 到达时必须先返回 expire，
并且对随后到达的过期回执（done）保持静默、不得抛异常。

状态：回归用例，当前实现通过。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch  # noqa: E402


def reg(aid, skills=("math",), cap=1, delay=2, cost=1, time=0):
    return {"type": "register", "time": time, "mode": "static",
            "agent": {"id": aid, "skills": list(skills), "capacity": cap,
                      "delay": delay, "cost": cost}}


def req(tid, skill="math", deadline=20, deps=(), target=None, time=0):
    return {"type": "request", "time": time, "mode": "static",
            "task": {"id": tid, "skill": skill, "deadline": deadline,
                     "deps": list(deps), "target": target}}


def tick(t, tid=None):
    e = {"type": "tick", "time": t, "mode": "static"}
    if tid is not None:
        e["id"] = tid
    return e


def test_expire_priority():
    sw = Switch()
    assert sw.step(reg("A")) == [], "注册不应产生动作"
    # deadline=1，delay=2：任务必然在完成前超时
    assert sw.step(req("x", deadline=1)) == [["start", "x", "A"]]

    # 未到截止时间，tick 不应释放
    assert sw.step(tick(0)) == [], "未到期不得超时"
    assert sw.snapshot()["active"] == {"x": "A"}

    # 到期瞬间：先超时
    assert sw.step(tick(1)) == [["expire", "x"]], "到期必须返回 expire"
    assert sw.snapshot()["active"] == {}, "超时后必须释放并发位"

    # 同一时刻的过期回执必须被丢弃（不重复交付、不抛异常）
    assert sw.step({"type": "done", "time": 1, "mode": "static",
                    "id": "x", "agent": "A"}) == [], "过期回执必须静默丢弃"

    print("test_expire_priority: PASS")


if __name__ == "__main__":
    test_expire_priority()
