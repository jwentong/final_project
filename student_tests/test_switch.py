"""AgentSwitch 自拟边界与调度行为测试集（共 5 项独立场景）。

运行方式（在项目根目录执行）：
    python student_tests/test_switch.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task
from simulator import simulate
from student import Switch


def _run_direct(events, mode="custom"):
    sw = Switch()
    out = []
    for e in events:
        if e["type"] == "snapshot":
            out.append(sw.snapshot())
        else:
            out.append(sw.step(dict(e, mode=mode)))
    return sw, out


def test_01_reregister_capacity_and_recovery_dispatch():
    """测试 1：重复注册扩容保留原占用并唤醒队列，以及故障节点恢复上线后自动调度等待任务。"""
    # 子场景 A：A(cap=1) 忙于 T1，T2 排队；重复注册 A(cap=2) 应保留 T1 且立即派发 T2
    ev_a = [
        register(agent("A", ["math"], capacity=1, delay=4, cost=2), 0),
        request(task("T1", "math", deadline=20), 0),
        request(task("T2", "math", deadline=20), 0),
        register(agent("A", ["math"], capacity=2, delay=4, cost=2), 1),
        event("snapshot", 1),
    ]
    _, out_a = _run_direct(ev_a, mode="static")
    assert out_a[3] == [["start", "T2", "A"]], (
        f"扩容重复注册后未唤醒排队任务 T2，实际返回 {out_a[3]}"
    )
    assert out_a[4] == {"online": ["A"], "waiting": [], "active": {"T1": "A", "T2": "A"}}, (
        f"重复注册扩容后快照异常：{out_a[4]}"
    )

    # 子场景 B：唯一节点 A 下线使 T1 退回等待队列，A 恢复注册上线后应立即重新派发 T1
    ev_b = [
        register(agent("A", ["math"], capacity=1, delay=3, cost=2), 0),
        request(task("T1", "math", deadline=20), 0),
        event("offline", 1, id="A"),
        register(agent("A", ["math"], capacity=1, delay=3, cost=2), 5),
        event("snapshot", 5),
    ]
    _, out_b = _run_direct(ev_b, mode="custom")
    assert out_b[2] == [], f"无备用节点下线应退回等待队列，实际 {out_b[2]}"
    assert out_b[3] == [["start", "T1", "A"]], (
        f"故障节点恢复注册后未自动调度等待任务 T1，实际返回 {out_b[3]}"
    )
    assert out_b[4] == {"online": ["A"], "waiting": [], "active": {"T1": "A"}}


def test_02_custom_tight_deadline_feasibility_and_zero_waste():
    """测试 2：异构节点下 custom 必须为紧截止任务选快节点，且绝不对必超时任务浪费派发成本。"""
    # 子场景 A：慢便宜 B(delay=8, cost=1) 与快贵 A(delay=2, cost=6) 均空闲；
    # T_tight(deadline=6) 只能在 A 上按时完成（0+2 < 6，而 B 0+8 >= 6 必超时）
    ev_a = [
        register(agent("A", ["math"], capacity=1, delay=2, cost=6), 0),
        register(agent("B", ["math"], capacity=1, delay=8, cost=1), 0),
        request(task("T_tight", "math", deadline=6), 0),
    ]
    sw = Switch()
    metrics = simulate(
        lambda e: [] if e["type"] == "reset" else sw.step(e),
        ev_a,
        mode="custom",
    )
    assert metrics["rate"] == 1.0, (
        f"紧截止任务 T_tight 应选择快节点 A 按时完成，实际完成率 {metrics['rate']}"
    )

    # 子场景 B：T_ok(deadline=10) 可由 A(delay=2, cost=3) 完成；
    # T_impossible(deadline=2) 在 t=0 到达时 0+2 >= 2 不可能按时交付，
    # custom 不应派发它以免白白支付 cost=3 拉高单位成功成本。
    ev_b = [
        register(agent("A", ["math"], capacity=2, delay=2, cost=3), 0),
        request(task("T_ok", "math", deadline=10), 0),
        request(task("T_impossible", "math", deadline=2), 0),
    ]
    sw2 = Switch()
    metrics2 = simulate(
        lambda e: [] if e["type"] == "reset" else sw2.step(e),
        ev_b,
        mode="custom",
    )
    assert metrics2["rate"] == 0.5, f"预期 1/2 成功，实际 {metrics2['rate']}"
    assert metrics2["cost"] == 3.0, (
        f"不应向必超时任务 T_impossible 付费派发，预期单位成功成本 3.0，实际 {metrics2['cost']}"
    )


def test_03_same_timestamp_expire_cancel_and_stale_done():
    """测试 3：同刻超时释放并发位唤醒等待任务，取消先终态后调度，且撤销后忽略延迟回执。"""
    ev = [
        register(agent("A", ["math"], capacity=1, delay=5, cost=2), 0),
        request(task("T1", "math", deadline=3), 0),
        request(task("T2", "math", deadline=15), 1),
        request(task("T3", "math", deadline=20), 2),
        # t=3 时 T1 到期，应先返回 expire T1 再立即启动 T2
        event("tick", 3, id="T1"),
        # t=4 时取消正在执行的 T2，应先返回 cancelled T2 再立即启动 T3
        event("cancel", 4, id="T2"),
        # t=5 收到旧 T1 回执、t=8 收到已取消 T2 回执，均应静默忽略
        event("done", 5, id="T1", agent="A"),
        event("done", 8, id="T2", agent="A"),
        # t=9 收到 T3 正常回执
        event("done", 9, id="T3", agent="A"),
        event("snapshot", 9),
    ]
    _, out = _run_direct(ev, mode="static")
    assert out[4] == [["expire", "T1"], ["start", "T2", "A"]], f"超时唤醒顺序错误：{out[4]}"
    assert out[5] == [["cancelled", "T2"], ["start", "T3", "A"]], f"取消唤醒顺序错误：{out[5]}"
    assert out[6] == [] and out[7] == [], f"旧回执未被忽略：{out[6]}, {out[7]}"
    assert out[8] == [["result", "T3"]], f"T3 交付异常：{out[8]}"
    assert out[9] == {"online": ["A"], "waiting": [], "active": {}}


def test_04_dag_parallel_join_and_parent_failure_isolation():
    """测试 4：4 节点并行汇合 DAG（根 -> 双分支 -> 汇合）与分支取消后汇合任务安全隔离。"""
    # 分支 B1 成功、分支 B2 被取消，汇合任务 J 绝不能被提前派发，最终在截止时刻超时
    ev = [
        register(agent("A", ["math"], capacity=2, delay=2, cost=2), 0),
        request(task("R", "math", deadline=20), 0),
        request(task("B1", "math", deadline=20, deps=["R"]), 0),
        request(task("B2", "math", deadline=20, deps=["R"]), 0),
        request(task("J", "math", deadline=10, deps=["B1", "B2"]), 0),
        event("done", 2, id="R", agent="A"),      # 同时唤醒 B1 和 B2
        event("cancel", 3, id="B2"),              # 取消 B2
        event("done", 4, id="B1", agent="A"),     # 仅 B1 完成，J 不能启动
        event("tick", 10, id="J"),                # J 到期超时
        event("snapshot", 10),
    ]
    _, out = _run_direct(ev, mode="static")
    assert out[5] == [["result", "R"], ["start", "B1", "A"], ["start", "B2", "A"]], f"双分支未并行：{out[5]}"
    assert out[6] == [["cancelled", "B2"]]
    assert out[7] == [["result", "B1"]], f"前驱 B2 已取消，汇合任务 J 不得启动：{out[7]}"
    assert out[8] == [["expire", "J"]], f"汇合任务 J 应在 t=10 超时：{out[8]}"
    assert out[9] == {"online": ["A"], "waiting": [], "active": {}}


def test_05_cascading_offline_and_multi_stale_receipts():
    """测试 5：级联节点故障（A 下线改路 B -> B 下线排队 -> C 上线接管）与多份过期回执唯一交付。"""
    ev = [
        register(agent("A", ["math"], capacity=1, delay=5, cost=2), 0),
        register(agent("B", ["math"], capacity=1, delay=5, cost=2), 0),
        request(task("X", "math", deadline=30), 0),        # 派给 A
        event("offline", 1, id="A"),                       # 改路 B
        event("offline", 2, id="B"),                       # 无可用节点，退回 waiting
        register(agent("C", ["math"], capacity=1, delay=4, cost=2), 3),  # C 上线接管 X
        event("done", 5, id="X", agent="A"),               # A 过期回执 -> 忽略
        event("done", 6, id="X", agent="B"),               # B 过期回执 -> 忽略
        event("done", 7, id="X", agent="C"),               # C 有效回执 -> 唯一交付
        event("snapshot", 7),
    ]
    _, out = _run_direct(ev, mode="static")
    assert out[2] == [["start", "X", "A"]]
    assert out[3] == [["start", "X", "B"]]
    assert out[4] == []
    assert out[5] == [["start", "X", "C"]], f"C 新注册后未接管等待任务 X：{out[5]}"
    assert out[6] == [] and out[7] == [], f"旧回执未过滤：{out[6]}, {out[7]}"
    assert out[8] == [["result", "X"]]
    assert out[9] == {"online": ["C"], "waiting": [], "active": {}}


def main():
    tests = [
        test_01_reregister_capacity_and_recovery_dispatch,
        test_02_custom_tight_deadline_feasibility_and_zero_waste,
        test_03_same_timestamp_expire_cancel_and_stale_done,
        test_04_dag_parallel_join_and_parent_failure_isolation,
        test_05_cascading_offline_and_multi_stale_receipts,
    ]
    passed = 0
    for idx, fn in enumerate(tests, 1):
        try:
            fn()
            print(f"[PASS] {idx:02d} {fn.__name__}")
            passed += 1
        except AssertionError as exc:
            print(f"[FAIL] {idx:02d} {fn.__name__}: {exc}")
        except Exception as exc:
            print(f"[ERROR] {idx:02d} {fn.__name__}: {type(exc).__name__}: {exc}")
    print(f"自拟测试通过 {passed}/{len(tests)}")
    sys.exit(0 if passed == len(tests) else 1)


if __name__ == "__main__":
    main()
