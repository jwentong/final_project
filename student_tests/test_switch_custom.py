import sys
import unittest
from pathlib import Path

# 允许直接运行或 unittest discover 时都能导入根目录的 student.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import Switch


def reg(name, skills=None, capacity=1, delay=2, cost=2, time=0, mode="static"):
    return {
        "type": "register",
        "time": time,
        "mode": mode,
        "agent": {
            "id": name,
            "skills": skills if skills is not None else ["math"],
            "capacity": capacity,
            "delay": delay,
            "cost": cost,
        },
    }


def req(tid, skill="math", deadline=20, deps=None, target=None,
        time=0, mode="static"):
    return {
        "type": "request",
        "time": time,
        "mode": mode,
        "task": {
            "id": tid,
            "skill": skill,
            "deadline": deadline,
            "deps": deps or [],
            "target": target,
        },
    }


class SwitchCustomTests(unittest.TestCase):
    def test_fault_reroute_stale_receipt_and_billing(self):
        """故障改路：A 下线改派 B；忽略 A 旧回执；B 回执唯一交付；两次计费。"""
        sw = Switch()
        self.assertEqual(sw.step(reg("A", delay=2, cost=2)), [])
        self.assertEqual(sw.step(reg("B", delay=3, cost=3)), [])

        self.assertEqual(
            sw.step(req("T1", deadline=10)),
            [["start", "T1", "A"]],
        )

        # t=1 A 下线，T1 立即改派给 B
        self.assertEqual(
            sw.step({"type": "offline", "time": 1, "mode": "static", "id": "A"}),
            [["start", "T1", "B"]],
        )

        # t=2 A 的旧回执到达，必须忽略
        self.assertEqual(
            sw.step({"type": "done", "time": 2, "mode": "static",
                     "id": "T1", "agent": "A"}),
            [],
        )
        self.assertEqual(sw.snapshot()["active"], {"T1": "B"})

        # t=4 B 完成，唯一交付
        self.assertEqual(
            sw.step({"type": "done", "time": 4, "mode": "static",
                     "id": "T1", "agent": "B"}),
            [["result", "T1"]],
        )
        self.assertEqual(sw.snapshot()["active"], {})

        # 两次派发费用均计入：2 + 3 = 5
        self.assertEqual(sw.tasks["T1"]["attempts"], 2)
        self.assertEqual(sw.tasks["T1"]["cost_paid"], 5)

    def test_cancel_releases_then_dispatches_waiting(self):
        """取消活动任务：先返回 cancelled，释放容量后立刻派发等待任务。"""
        sw = Switch()
        self.assertEqual(sw.step(reg("A", capacity=1, delay=2, cost=2)), [])

        self.assertEqual(
            sw.step(req("T1", deadline=10, time=0)),
            [["start", "T1", "A"]],
        )
        # A 满载，T2 进入等待队列
        self.assertEqual(
            sw.step(req("T2", deadline=10, time=0)),
            [],
        )
        self.assertEqual(sw.snapshot()["waiting"], ["T2"])

        # t=1 取消 T1：先 cancelled，再 start T2
        actions = sw.step(
            {"type": "cancel", "time": 1, "mode": "static", "id": "T1"}
        )
        self.assertEqual(
            actions,
            [["cancelled", "T1"], ["start", "T2", "A"]],
        )
        self.assertEqual(sw.snapshot()["waiting"], [])
        self.assertEqual(sw.snapshot()["active"], {"T2": "A"})

    def test_parallel_branches_and_join_dependency(self):
        """根任务完成后两条分支并发，两条分支都完成后才执行汇合任务。"""
        sw = Switch()
        self.assertEqual(sw.step(reg("A", capacity=2, delay=2, cost=1)), [])

        self.assertEqual(
            sw.step(req("T1", deadline=20, time=0)),
            [["start", "T1", "A"]],
        )
        self.assertEqual(
            sw.step(req("T2", deadline=20, deps=["T1"], time=0)),
            [],
        )
        self.assertEqual(
            sw.step(req("T3", deadline=20, deps=["T1"], time=0)),
            [],
        )
        self.assertEqual(
            sw.step(req("T4", deadline=20, deps=["T2", "T3"], time=0)),
            [],
        )
        self.assertEqual(sw.snapshot()["waiting"], ["T2", "T3", "T4"])

        # t=2 T1 完成，并发启动 T2、T3；T4 仍等待依赖
        self.assertEqual(
            sw.step({"type": "done", "time": 2, "mode": "static",
                     "id": "T1", "agent": "A"}),
            [["result", "T1"], ["start", "T2", "A"], ["start", "T3", "A"]],
        )

        # t=4 T2 完成，T4 仍缺 T3
        self.assertEqual(
            sw.step({"type": "done", "time": 4, "mode": "static",
                     "id": "T2", "agent": "A"}),
            [["result", "T2"]],
        )

        # t=4 T3 完成，唤醒汇合任务 T4
        self.assertEqual(
            sw.step({"type": "done", "time": 4, "mode": "static",
                     "id": "T3", "agent": "A"}),
            [["result", "T3"], ["start", "T4", "A"]],
        )

        # t=6 T4 完成
        self.assertEqual(
            sw.step({"type": "done", "time": 6, "mode": "static",
                     "id": "T4", "agent": "A"}),
            [["result", "T4"]],
        )
        self.assertEqual(sw.snapshot()["active"], {})


if __name__ == "__main__":
    unittest.main()