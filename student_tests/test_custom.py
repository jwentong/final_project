import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import Switch


def reg(name, skills=None, capacity=1, delay=2, cost=2):
    return {
        "type": "register",
        "time": 0,
        "mode": "custom",
        "agent": {
            "id": name,
            "skills": skills or ["math"],
            "capacity": capacity,
            "delay": delay,
            "cost": cost,
        },
    }


def req(tid, deadline=20, time=0, mode="custom", deps=None, target=None):
    return {
        "type": "request",
        "time": time,
        "mode": mode,
        "task": {
            "id": tid,
            "skill": "math",
            "deadline": deadline,
            "deps": deps or [],
            "target": target,
        },
    }


class CustomStrategyTests(unittest.TestCase):
    def setUp(self):
        self.sw = Switch()

    def test_01_custom_prefers_node_that_can_finish_before_deadline(self):
        """custom 应优先选择能在截止时间前完成的节点。"""
        self.sw.step(reg("A", delay=10, cost=1))
        self.sw.step(reg("B", delay=2, cost=6))
        actions = self.sw.step(req("T1", deadline=5, time=0))
        self.assertEqual(actions, [["start", "T1", "B"]])

    def test_02_custom_prefers_less_loaded_node(self):
        """custom 应在负载更低时选择更空闲的节点，而不是只按 ID。"""
        self.sw.step(reg("A", capacity=2, delay=2, cost=2))
        self.sw.step(reg("B", capacity=2, delay=2, cost=2))

        # 用 static 先把 T1 放到 A，构造 A 已用 1/2、B 空闲 0/2 的状态。
        first = self.sw.step(req("T1", deadline=20, time=0, mode="static"))
        self.assertEqual(first, [["start", "T1", "A"]])

        second = self.sw.step(req("T2", deadline=20, time=0, mode="custom"))
        self.assertEqual(second, [["start", "T2", "B"]])

    def test_03_custom_does_not_dispatch_if_no_node_can_meet_deadline(self):
        """如果没有节点能按时完成，custom 不应盲目派发产生费用。"""
        self.sw.step(reg("A", delay=10, cost=1))
        actions = self.sw.step(req("T1", deadline=5, time=0))
        self.assertEqual(actions, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)