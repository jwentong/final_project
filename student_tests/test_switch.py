"""自拟测试：覆盖公开用例之外的协议边界。

运行：
    python student_tests/test_switch.py

测试直接驱动 student.Switch（与评测端同一协议），检查动作与快照。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from student import Switch


def agent(name, skills=None, capacity=1, delay=2, cost=2):
    return {"id": name, "skills": skills or ["math"], "capacity": capacity,
            "delay": delay, "cost": cost}


def task(name, skill="math", deadline=20, deps=None, target=None):
    return {"id": name, "skill": skill, "deadline": deadline,
            "deps": deps or [], "target": target}


def reg(a, time=0):
    return {"type": "register", "time": time, "mode": "static", "agent": a}


def req(t, time=0):
    return {"type": "request", "time": time, "mode": "static", "task": t}


def check(name, condition):
    if condition:
        print(f"PASS  {name}")
    else:
        print(f"FAIL  {name}")
        raise SystemExit(1)


def test_dependency_merge():
    sw = Switch()
    for e in [reg(agent("A")), reg(agent("B"))]:
        sw.step(e)
    assert sw.step(req(task("root"))) == [["start", "root", "A"]]
    assert sw.step(req(task("b1", deps=["root"]))) == []
    assert sw.step(req(task("b2", deps=["root"]))) == []
    assert sw.step(req(task("merge", deps=["b1", "b2"]))) == []
    # 根完成：唤醒两个分支（按 static 最小 ID 依次 A/B）
    actions = sw.step({"type": "done", "time": 2, "mode": "static", "id": "root", "agent": "A"})
    assert actions == [["result", "root"], ["start", "b1", "A"], ["start", "b2", "B"]]
    # 分支 b1 完成，汇合仍未就绪
    assert sw.step({"type": "done", "time": 4, "mode": "static", "id": "b1", "agent": "A"}) == [["result", "b1"]]
    check("依赖与并行汇合", "merge" in sw.snapshot()["waiting"])
    # 分支 b2 完成，汇合立即派发
    assert sw.step({"type": "done", "time": 4, "mode": "static", "id": "b2", "agent": "B"}) == [["result", "b2"], ["start", "merge", "A"]]
    check("汇合任务在前驱全完成后派发", sw.snapshot()["active"] == {"merge": "A"})


def test_offline_reroute_stale_receipt():
    sw = Switch()
    sw.step(reg(agent("A")))
    sw.step(reg(agent("B")))
    assert sw.step(req(task("T1"))) == [["start", "T1", "A"]]
    # A 下线，T1 改派 B
    assert sw.step({"type": "offline", "time": 1, "mode": "static", "id": "A"}) == [["start", "T1", "B"]]
    # A 的旧回执被忽略
    assert sw.step({"type": "done", "time": 2, "mode": "static", "id": "T1", "agent": "A"}) == []
    # B 的有效回执交付一次
    assert sw.step({"type": "done", "time": 3, "mode": "static", "id": "T1", "agent": "B"}) == [["result", "T1"]]
    snap = sw.snapshot()
    check("故障改路与旧回执忽略", snap == {"online": ["B"], "waiting": [], "active": {}})


def test_cancel_release_and_dispatch():
    sw = Switch()
    sw.step(reg(agent("A", capacity=1)))
    assert sw.step(req(task("T1"))) == [["start", "T1", "A"]]
    assert sw.step(req(task("T2"))) == []  # 满载排队
    # 取消 T1：先返回取消动作，再派发已就绪的 T2
    assert sw.step({"type": "cancel", "time": 1, "mode": "static", "id": "T1"}) == [["cancelled", "T1"], ["start", "T2", "A"]]
    check("取消后释放并发位并调度等待任务", sw.snapshot() == {"online": ["A"], "waiting": [], "active": {"T2": "A"}})
    assert sw.step({"type": "done", "time": 3, "mode": "static", "id": "T2", "agent": "A"}) == [["result", "T2"]]


def test_discover_includes_busy_and_repeat_ignored():
    sw = Switch()
    sw.step(reg(agent("A", capacity=1)))
    sw.step(reg(agent("B", ["math"])))
    assert sw.step(req(task("T1"))) == [["start", "T1", "A"]]
    # 忙节点也应出现在发现结果中
    assert sw.step({"type": "discover", "time": 0, "mode": "static", "skill": "math"}) == [["found", ["A", "B"]]]
    # 重复请求不得再次派发
    assert sw.step(req(task("T1"))) == []
    check("发现含忙节点、重复请求忽略", True)


def test_burst_no_protocol_error():
    from simulator import scenario, simulate
    box = {"switch": None}

    def send(event):
        if event["type"] == "reset":
            box["switch"] = Switch()
            return []
        if event["type"] == "snapshot":
            return box["switch"].snapshot()
        return box["switch"].step(event)

    metrics = simulate(send, scenario(4, 42), "custom")
    check("热点突发场景无协议错误", metrics["rate"] > 0)


if __name__ == "__main__":
    test_dependency_merge()
    test_offline_reroute_stale_receipt()
    test_cancel_release_and_dispatch()
    test_discover_includes_busy_and_repeat_ignored()
    test_burst_no_protocol_error()
    print("全部自拟测试通过")
