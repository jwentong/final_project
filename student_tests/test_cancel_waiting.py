"""
自测4：取消一个"仍在排队"的任务必须回 cancelled

协议：cancel 释放资源并确认取消；simulate() 里若 cancel 的目标仍在 live 中
而响应没有 cancelled 动作，会抛 ValueError("未处理回执、超时或取消")。
所以排队任务的取消同样必须显式确认。

历史：修复前 cancel 只处理 active 任务，排队任务被静默移除并返回 []，
      仿真器判定为"未处理取消"直接报错；修复后通过。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch  # noqa: E402
from simulator import simulate  # noqa: E402
from public_cases import agent, task, event, request, register  # noqa: E402


def test_cancel_waiting_unit():
    sw = Switch()
    sw.step(register(agent("A", ["math"], capacity=1, delay=2, cost=1)))
    assert sw.step(request(task("x"))) == [["start", "x", "A"]]
    # y 因容量满进入等待队列
    assert sw.step(request(task("y"))) == []

    acts = sw.step(event("cancel", 1, id="y"))
    assert acts == [["cancelled", "y"]], f"排队任务取消必须回 cancelled，实际 {acts}"
    snap = sw.snapshot()
    assert snap["waiting"] == [], "取消后必须从等待队列移除"
    assert "y" not in snap["active"]

    # 已取消的任务再收到 done，必须静默
    assert sw.step(event("done", 2, id="y", agent="A")) == []
    print("  unit: 排队任务取消 -> [cancelled]  PASS")


def test_cancel_waiting_e2e():
    events = [
        register(agent("A", ["math"], capacity=1, delay=2, cost=1), 0),
        request(task("x", deadline=30), 1),
        request(task("y", deadline=30), 2),   # 排队
        event("cancel", 3, id="y"),           # 取消排队任务，仿真器要求返回 cancelled
    ]

    def sender(ev):
        if ev["type"] == "reset":
            sender.sw = Switch()
            return []
        if ev["type"] == "snapshot":
            return sender.sw.snapshot()
        return sender.sw.step(ev)

    # 关键：simulate 内部会对"取消未确认"抛 ValueError
    metrics = simulate(sender, events, mode="static")
    # x 成功、y 被取消：2 个提交里 1 个按时完成
    assert metrics["rate"] == 0.5, f"预期 x 成功、y 取消，实际完成率 {metrics['rate']}"
    assert metrics["cost"] is not None, "应有成功任务"
    print("  e2e: simulate() 未抛 ValueError，x 正常交付  PASS")


def test_cancel_waiting():
    test_cancel_waiting_unit()
    test_cancel_waiting_e2e()
    print("test_cancel_waiting: PASS")


if __name__ == "__main__":
    try:
        test_cancel_waiting()
    except (AssertionError, ValueError) as exc:
        print(f"test_cancel_waiting: FAIL - {exc}")
