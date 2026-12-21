"""
自测5：节点恢复上线后，必须重新调度残留的等待任务

背景：offline 会把原执行中的任务退回等待队列。若该技能只有这一个节点，
      任务只能等节点重新 register；register 若不触发调度，任务会一直躺到超时。

历史：修复前 register 只更新节点能力，不唤醒等待队列，任务 x 未被重新派发；
      修复后 register 完成后追加一次调度，通过。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch  # noqa: E402
from public_cases import agent, task, event, request, register  # noqa: E402


def test_reregister_wakes_queue():
    sw = Switch()
    node = agent("A", ["math"], capacity=1, delay=2, cost=1)
    sw.step(register(node, 0))
    assert sw.step(request(task("x", deadline=200), 0)) == [["start", "x", "A"]]

    # 唯一节点下线：任务退回等待队列
    assert sw.step(event("offline", 5, id="A")) == []
    snap = sw.snapshot()
    assert snap["online"] == [] and snap["waiting"] == ["x"], snap

    # 节点恢复：必须把 x 重新派发
    acts = sw.step(register(node, 25))
    assert ["start", "x", "A"] in acts, f"节点恢复后未唤醒等待任务，实际 {acts}"
    assert sw.snapshot()["active"] == {"x": "A"}

    print("test_reregister_wakes_queue: PASS")


if __name__ == "__main__":
    try:
        test_reregister_wakes_queue()
    except AssertionError as exc:
        print(f"test_reregister_wakes_queue: FAIL - {exc}")
