"""AgentSwitch 自拟单元测试。

运行方式（在项目根目录）：
    python -m unittest discover -s student_tests -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402


def agent(name, skills=None, capacity=1, delay=2, cost=2):
    return {"id": name, "skills": list(skills or ["math"]),
            "capacity": capacity, "delay": delay, "cost": cost}


def task(name, skill="math", deadline=20, deps=None, target=None):
    return {"id": name, "skill": skill, "deadline": deadline,
            "deps": list(deps or []), "target": target}


def register(a, time=0):
    return {"type": "register", "time": time, "agent": a}


def request(t, time=0):
    return {"type": "request", "time": time, "task": t}


def done(name, agent_id, time):
    return {"type": "done", "time": time, "id": name, "agent": agent_id}


class SwitchHarness(unittest.TestCase):
    def setUp(self):
        self.sw = Switch()
        self.mode = "static"

    def send(self, event, mode=None):
        payload = dict(event)
        payload["mode"] = mode or self.mode
        return self.sw.step(payload)

    def test_cancel_running_releases_and_dispatches_waiting(self):
        """取消运行中任务：先确认取消，再把释放出的并发位交给等待任务。"""
        self.assertEqual(self.send(register(agent("A", capacity=1))), [])
        self.assertEqual(self.send(request(task("x"))), [["start", "x", "A"]])
        self.assertEqual(self.send(request(task("y"))), [])
        self.assertEqual(self.sw.snapshot()["waiting"], ["y"])
        self.assertEqual(self.send({"type": "cancel", "time": 1, "id": "x"}),
                         [["cancelled", "x"], ["start", "y", "A"]])
        self.assertEqual(self.sw.snapshot(),
                         {"online": ["A"], "waiting": [], "active": {"y": "A"}})
        self.assertEqual(self.send(done("y", "A", 3)), [["result", "y"]])

    def test_offline_requeues_in_order_and_ignores_old_receipt(self):
        """节点离线：原执行任务按原入队序回到等待队列，旧回执一律忽略。"""
        self.send(register(agent("A", capacity=2, delay=2)))
        self.send(register(agent("B", capacity=1, delay=2)))
        self.assertEqual(self.send(request(task("x"))), [["start", "x", "A"]])
        self.assertEqual(self.send(request(task("y"))), [["start", "y", "A"]])
        self.assertEqual(self.send(request(task("z"))), [["start", "z", "B"]])
        self.assertEqual(self.send(request(task("w"))), [])
        # t=1 A 离线，x、y 回到队列并排在更晚到达的 w 之前；B 正忙无法立即接管
        self.assertEqual(self.send({"type": "offline", "time": 1, "id": "A"}), [])
        self.assertEqual(self.sw.snapshot(),
                         {"online": ["B"], "waiting": ["x", "y", "w"],
                          "active": {"z": "B"}})
        # B 完成 z 后按队列顺序改派 x；A 的旧回执被忽略
        self.assertEqual(self.send(done("z", "B", 3)),
                         [["result", "z"], ["start", "x", "B"]])
        self.assertEqual(self.send(done("y", "A", 3)), [])
        self.assertEqual(self.sw.snapshot()["active"], {"x": "B"})

    def test_reregister_preserves_busy_with_new_capacity(self):
        """重复注册缩减容量：已有占用保留，释放一个并发位后仍按新容量限流。"""
        self.send(register(agent("A", capacity=2, delay=2)))
        self.send(request(task("x")))
        self.send(request(task("y")))
        # 重新注册：容量变为 1，正在执行的 x、y 占用保留
        self.assertEqual(self.send(register(agent("A", capacity=1, delay=2), 1)), [])
        self.assertEqual(self.sw.snapshot()["active"], {"x": "A", "y": "A"})
        # x 完成后 busy=1，新容量为 1，仍无空位
        self.assertEqual(self.send(done("x", "A", 2)), [["result", "x"]])
        self.assertEqual(self.send(request(task("z"), 2)), [])
        self.assertEqual(self.sw.snapshot()["waiting"], ["z"])
        # y 完成释放后 z 才可执行
        self.assertEqual(self.send(done("y", "A", 4)),
                         [["result", "y"], ["start", "z", "A"]])

    def test_deadline_tick_precedes_same_time_completion(self):
        """完成时刻等于截止时刻不算按时交付：先过期，随后回执被忽略。"""
        self.send(register(agent("A", delay=2)))
        self.assertEqual(self.send(request(task("x", deadline=2))),
                         [["start", "x", "A"]])
        self.assertEqual(self.send({"type": "tick", "time": 2, "id": "x"}),
                         [["expire", "x"]])
        self.assertEqual(self.send(done("x", "A", 2)), [])
        self.assertEqual(self.sw.snapshot(),
                         {"online": ["A"], "waiting": [], "active": {}})

    def test_custom_prefers_urgent_waiting_task(self):
        """custom 策略在等待队列中温和偏向截止更早的任务，但不打乱快照顺序。"""
        self.mode = "custom"
        self.send(register(agent("A", capacity=1, delay=2)))
        self.send(request(task("x", deadline=20), 0))
        self.send(request(task("y", deadline=20), 0))
        self.send(request(task("z", deadline=10), 1))
        # 快照的 waiting 仍按入队顺序
        self.assertEqual(self.sw.snapshot()["waiting"], ["y", "z"])
        # x 在 t=2 完成释放 A，z 的优先度高于 y，应先派发 z
        actions = self.send(done("x", "A", 2))
        self.assertEqual(actions, [["result", "x"], ["start", "z", "A"]])
        self.assertEqual(self.sw.snapshot()["waiting"], ["y"])

    def test_custom_skips_dispatch_that_cannot_finish_before_deadline(self):
        """custom 策略不把并发位浪费在必然超时的任务上，也不产生无效费用。"""
        self.mode = "custom"
        self.send(register(agent("A", capacity=1, delay=5, cost=3)))
        # 到达时刻 0，截止 3，任何执行都至少到 t=5，不能在截止前完成
        self.assertEqual(self.send(request(task("x", deadline=3), 0)), [])
        self.assertEqual(self.sw.snapshot(),
                         {"online": ["A"], "waiting": ["x"], "active": {}})
        # 等到截止时刻直接过期，期间没有 start 动作
        self.assertEqual(self.send({"type": "tick", "time": 3, "id": "x"}),
                         [["expire", "x"]])
        self.assertEqual(self.sw.snapshot()["waiting"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
