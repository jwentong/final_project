"""自拟协议测试：覆盖公开用例没有展开的故障、到期与资源边界。"""
import unittest

from student import Switch


def register(node_id, *, skills=None, capacity=1, delay=2, cost=2, time=0):
    return {
        "type": "register",
        "time": time,
        "agent": {
            "id": node_id,
            "skills": skills or ["math"],
            "capacity": capacity,
            "delay": delay,
            "cost": cost,
        },
    }


def request(task_id, *, skill="math", deadline=20, deps=None, target=None, time=0):
    return {
        "type": "request",
        "time": time,
        "task": {
            "id": task_id,
            "skill": skill,
            "deadline": deadline,
            "deps": deps or [],
            "target": target,
        },
    }


def other(kind, time=0, **fields):
    return {"type": kind, "time": time, **fields}


class SwitchEdgeTests(unittest.TestCase):
    def setUp(self):
        self.switch = Switch()

    def send(self, event, mode="static"):
        return self.switch.step(dict(event, mode=mode))

    def test_late_receipt_after_expected_finish_is_accepted(self):
        self.assertEqual(self.send(register("A", delay=2)), [])
        self.assertEqual(self.send(request("T1")), [["start", "T1", "A"]])
        # 公开用例允许回执晚于 start+delay 到达；关联对象仍是当前执行者。
        self.assertEqual(
            self.send(other("done", 3, id="T1", agent="A")),
            [["result", "T1"]],
        )
        self.assertEqual(self.switch.snapshot()["active"], {})

    def test_discover_at_due_time_expires_then_dispatches_waiting(self):
        self.assertEqual(self.send(register("A", delay=5)), [])
        self.assertEqual(
            self.send(request("T1", deadline=5)),
            [["start", "T1", "A"]],
        )
        self.assertEqual(
            self.send(request("T2", deadline=20)),
            [],
        )
        # 没有收到 tick 也必须在时间前进时结算到期；查询之后仍要补派。
        actions = self.send(other("discover", 5, skill="math", target=None))
        self.assertEqual(
            actions,
            [["expire", "T1"], ["found", ["A"]], ["start", "T2", "A"]],
        )
        self.assertEqual(self.switch.snapshot()["active"], {"T2": "A"})

    def test_old_receipt_from_recovered_same_node_is_ignored(self):
        self.assertEqual(self.send(register("A", delay=5)), [])
        self.assertEqual(self.send(request("T1")), [["start", "T1", "A"]])
        self.assertEqual(self.send(other("offline", 2, id="A")), [])
        self.assertEqual(
            self.send(register("A", delay=5, time=3)),
            [["start", "T1", "A"]],
        )
        self.assertEqual(
            self.switch.snapshot()["active"],
            {"T1": "A"},
        )
        # 第一次派发的旧回执早于当前这次的预计完成时刻。
        self.assertEqual(
            self.send(other("done", 5, id="T1", agent="A")),
            [],
        )
        self.assertEqual(
            self.send(other("done", 8, id="T1", agent="A")),
            [["result", "T1"]],
        )
        self.assertEqual(self.send(other("done", 8, id="T1", agent="A")), [])

    def test_reregister_changes_offer_but_keeps_running_finish_and_slots(self):
        self.assertEqual(self.send(register("A", delay=4)), [])
        self.assertEqual(self.send(request("T1")), [["start", "T1", "A"]])
        self.assertEqual(
            self.send(register("A", capacity=2, delay=9, cost=7, time=1)),
            [],
        )
        self.assertEqual(
            self.send(request("T2", time=1, deadline=30)),
            [["start", "T2", "A"]],
        )
        self.assertEqual(self.switch.snapshot()["active"], {"T1": "A", "T2": "A"})
        # T1 仍按原 delay=4 在 t=4 完成，不能被新报价 delay=9 改掉。
        self.assertEqual(
            self.send(other("done", 4, id="T1", agent="A")),
            [["result", "T1"]],
        )
        self.assertEqual(
            self.send(other("done", 10, id="T2", agent="A")),
            [["result", "T2"]],
        )
        self.assertEqual(self.switch.snapshot()["active"], {})

    def test_cancel_returns_terminal_first_then_refills_freed_slot(self):
        self.assertEqual(self.send(register("A")), [])
        self.assertEqual(self.send(request("T1")), [["start", "T1", "A"]])
        self.assertEqual(self.send(request("T2")), [])
        self.assertEqual(
            self.send(other("cancel", 1, id="T1")),
            [["cancelled", "T1"], ["start", "T2", "A"]],
        )
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": [], "active": {"T2": "A"}},
        )

    def test_failed_predecessor_keeps_join_waiting_after_other_branch_succeeds(self):
        self.assertEqual(self.send(register("A", capacity=2, delay=2)), [])
        self.assertEqual(self.send(request("X", deadline=20)), [["start", "X", "A"]])
        self.assertEqual(
            self.send(request("Y", deadline=2)),
            [["start", "Y", "A"]],
        )
        self.assertEqual(
            self.send(request("Z", deadline=30, deps=["X", "Y"])),
            [],
        )
        # t=2 先结算 Y 到期；X 的完成回执是同一时刻的另一条输入。
        self.assertEqual(self.send(other("tick", 2, id="Y")), [["expire", "Y"]])
        self.assertEqual(
            self.send(other("done", 2, id="X", agent="A")),
            [["result", "X"]],
        )
        self.assertEqual(self.switch.snapshot()["waiting"], ["Z"])
        self.assertEqual(self.send(other("tick", 30, id="Z")), [["expire", "Z"]])

    def test_waiting_survives_temporary_total_outage_and_keeps_order(self):
        self.assertEqual(self.send(register("A", delay=5)), [])
        self.assertEqual(self.send(request("T1")), [["start", "T1", "A"]])
        self.assertEqual(self.send(request("T2")), [])
        self.assertEqual(self.send(other("offline", 1, id="A")), [])
        self.assertEqual(self.switch.snapshot()["waiting"], ["T1", "T2"])
        self.assertEqual(
            self.send(register("A", delay=5, time=2)),
            [["start", "T1", "A"]],
        )
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": ["T2"], "active": {"T1": "A"}},
        )

    def test_targeted_task_does_not_move_to_another_matching_node(self):
        self.assertEqual(self.send(register("A")), [])
        self.assertEqual(self.send(register("B", delay=5)), [])
        self.assertEqual(
            self.send(request("T1", target="B")),
            [["start", "T1", "B"]],
        )
        self.assertEqual(self.send(other("offline", 1, id="B")), [])
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": ["T1"], "active": {}},
        )
        self.assertEqual(
            self.send(register("B", delay=5, time=2)),
            [["start", "T1", "B"]],
        )
        self.assertEqual(self.switch.snapshot()["active"], {"T1": "B"})


if __name__ == "__main__":
    unittest.main()
