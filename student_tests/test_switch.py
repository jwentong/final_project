"""AgentSwitch 自拟测试。

运行方式（在仓库根目录）：
    python -m unittest discover -s student_tests -p "test_*.py" -v

测试只依赖学生实现的 student.py，不依赖教师公开用例中的预期动作序列。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import Switch  # noqa: E402


def agent(name, skills=("math",), capacity=1, delay=2, cost=2):
    return {"id": name, "skills": list(skills), "capacity": capacity,
            "delay": delay, "cost": cost}


def task(name, skill="math", deadline=20, deps=None, target=None):
    return {"id": name, "skill": skill, "deadline": deadline,
            "deps": list(deps or []), "target": target}


def event(kind, time=0, mode="static", **fields):
    return {"type": kind, "time": time, "mode": mode, **fields}


class SwitchTests(unittest.TestCase):
    def setUp(self):
        self.switch = Switch()

    def register(self, name, time=0, **kwargs):
        return self.switch.step(event("register", time, agent=agent(name, **kwargs)))

    def request(self, name, time=0, **kwargs):
        return self.switch.step(event("request", time, task=task(name, **kwargs)))

    def done(self, name, node="A", time=0):
        return self.switch.step(event("done", time, id=name, agent=node))

    def test_fault_reassignment_and_unique_delivery(self):
        """节点 A 下线后改派 B；A 的旧回执无效，结果只交付一次。"""
        self.assertEqual(self.register("A", delay=2, cost=6), [])
        self.assertEqual(self.register("B", delay=5, cost=2), [])
        self.assertEqual(self.request("T1", deadline=20), [["start", "T1", "A"]])
        self.assertEqual(
            self.switch.step(event("offline", 1, id="A")),
            [["start", "T1", "B"]],
        )
        self.assertEqual(self.done("T1", node="A", time=2), [])
        self.assertEqual(self.done("T1", node="B", time=6), [["result", "T1"]])
        self.assertEqual(self.done("T1", node="B", time=6), [])
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["B"], "waiting": [], "active": {}},
        )

    def test_dependency_parallel_join(self):
        """根完成后两条分支并发；汇合任务必须等两条分支都成功。"""
        self.assertEqual(self.register("A", delay=2), [])
        self.assertEqual(self.register("B", delay=2), [])
        self.assertEqual(self.request("R", deadline=30), [["start", "R", "A"]])
        self.assertEqual(self.request("L", deadline=30, deps=["R"]), [])
        self.assertEqual(self.request("Q", deadline=30, deps=["R"]), [])
        self.assertEqual(self.request("J", deadline=30, deps=["L", "Q"]), [])
        self.assertEqual(
            self.done("R", "A", 2),
            [["result", "R"], ["start", "L", "A"], ["start", "Q", "B"]],
        )
        self.assertEqual(self.done("L", "A", 4), [["result", "L"]])
        self.assertEqual(
            self.done("Q", "B", 4),
            [["result", "Q"], ["start", "J", "A"]],
        )
        self.assertEqual(self.done("J", "A", 6), [["result", "J"]])
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A", "B"], "waiting": [], "active": {}},
        )

    def test_cancel_release_order_and_requeue(self):
        """取消先返回 cancelled，再派发等待任务；完成后继续释放并调度。"""
        self.assertEqual(self.register("A"), [])
        self.assertEqual(self.request("T1", deadline=20), [["start", "T1", "A"]])
        self.assertEqual(self.request("T2", deadline=20), [])
        self.assertEqual(self.request("T3", deadline=20), [])
        self.assertEqual(
            self.switch.step(event("cancel", 1, id="T1")),
            [["cancelled", "T1"], ["start", "T2", "A"]],
        )
        self.assertEqual(
            self.done("T2", "A", 3),
            [["result", "T2"], ["start", "T3", "A"]],
        )
        self.assertEqual(
            self.switch.step(event("cancel", 3.5, id="T3")),
            [["cancelled", "T3"]],
        )
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": [], "active": {}},
        )

    def test_custom_deadline_filter_and_multi_expire(self):
        """custom 不启动必然超时的任务；tick 一次清理全部到期任务并按序过期。"""
        self.assertEqual(self.register("A", delay=5), [])
        self.assertEqual(
            self.switch.step(event("request", 0, mode="custom",
                                   task=task("X", deadline=4))),
            [],
        )
        self.assertEqual(
            self.switch.step(event("request", 0, mode="custom",
                                   task=task("Y", deadline=4))),
            [],
        )
        self.assertEqual(
            self.switch.step(event("tick", 4, id="X")),
            [["expire", "X"], ["expire", "Y"]],
        )
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": [], "active": {}},
        )

    def test_reregister_preserves_busy_and_capacity(self):
        """重复注册更新容量时保留占用，不能用错误容量再次派发。"""
        self.assertEqual(self.register("A", capacity=2), [])
        self.assertEqual(self.request("T1", deadline=20), [["start", "T1", "A"]])
        self.assertEqual(self.register("A", time=1, capacity=1), [])
        self.assertEqual(self.request("T2", time=1, deadline=20), [])
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": ["T2"], "active": {"T1": "A"}},
        )
        self.assertEqual(
            self.done("T1", "A", 2),
            [["result", "T1"], ["start", "T2", "A"]],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
