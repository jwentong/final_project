import unittest

from student import Switch


class TestSwitch(unittest.TestCase):

    def setUp(self):
        # 每个测试使用一个独立的交换机实例
        self.switch = Switch()

    def send(self, event_type, time, **kwargs):
        # 构造事件并交给交换机处理
        event = {
            "type": event_type,
            "time": time,
            "mode": "static",
            **kwargs
        }
        return self.switch.step(event)

    def register(self, agent_id, capacity=1, delay=5):
        # 注册支持 math 能力的节点
        agent = {
            "id": agent_id,
            "skills": ["math"],
            "capacity": capacity,
            "delay": delay,
            "cost": 2
        }

        return self.send("register", 0, agent=agent)

    def request(self, task_id, time, deadline=30):
        # 提交一个无前驱依赖的数学任务
        task = {
            "id": task_id,
            "skill": "math",
            "deadline": deadline,
            "deps": [],
            "target": None
        }

        return self.send("request", time, task=task)

    def test_01_queue_and_release(self):
        """测试一：满载排队与资源释放"""

        # 节点 A 可以同时执行两个任务
        self.register("A", capacity=2, delay=5)

        self.assertEqual(
            self.request("T1", 1),
            [["start", "T1", "A"]]
        )

        self.assertEqual(
            self.request("T2", 2),
            [["start", "T2", "A"]]
        )

        # 节点已满载，后续任务进入等待队列
        self.assertEqual(self.request("T3", 3), [])
        self.assertEqual(self.request("T4", 4), [])

        self.assertEqual(
            self.switch.snapshot(),
            {
                "online": ["A"],
                "waiting": ["T3", "T4"],
                "active": {
                    "T1": "A",
                    "T2": "A"
                }
            }
        )

        # T1 完成后，优先调度 T3
        self.assertEqual(
            self.send("done", 6, id="T1", agent="A"),
            [
                ["result", "T1"],
                ["start", "T3", "A"]
            ]
        )

        self.assertEqual(
            self.switch.snapshot(),
            {
                "online": ["A"],
                "waiting": ["T4"],
                "active": {
                    "T2": "A",
                    "T3": "A"
                }
            }
        )

        # T2 完成后，继续调度 T4
        self.assertEqual(
            self.send("done", 7, id="T2", agent="A"),
            [
                ["result", "T2"],
                ["start", "T4", "A"]
            ]
        )

        self.assertEqual(
            self.switch.snapshot(),
            {
                "online": ["A"],
                "waiting": [],
                "active": {
                    "T3": "A",
                    "T4": "A"
                }
            }
        )

    def test_02_deadline_boundary(self):
        """测试二：截止时间与完成时刻相同"""

        self.register("A", capacity=1, delay=5)

        # T1 在第1秒开始，截止时间为第6秒
        self.assertEqual(
            self.request("T1", 1, deadline=6),
            [["start", "T1", "A"]]
        )

        # T2 在等待队列中
        self.assertEqual(self.request("T2", 2), [])

        # 第6秒优先处理超时事件
        self.assertEqual(
            self.send("tick", 6, id="T1"),
            [
                ["expire", "T1"],
                ["start", "T2", "A"]
            ]
        )

        # 同一时刻收到 T1 的完成回执，应忽略
        self.assertEqual(
            self.send("done", 6, id="T1", agent="A"),
            []
        )

        # T2 的执行状态不受影响
        self.assertEqual(
            self.switch.snapshot(),
            {
                "online": ["A"],
                "waiting": [],
                "active": {
                    "T2": "A"
                }
            }
        )

        # T2 正常完成
        self.assertEqual(
            self.send("done", 11, id="T2", agent="A"),
            [["result", "T2"]]
        )

        self.assertEqual(
            self.switch.snapshot()["active"],
            {}
        )

    def test_03_reroute_and_old_receipt(self):
        """测试三：故障改路与旧回执"""

        self.register("A", capacity=1, delay=4)
        self.register("B", capacity=1, delay=4)

        # static 策略优先选择 ID 较小的 A
        self.assertEqual(
            self.request("T1", 1, deadline=10),
            [["start", "T1", "A"]]
        )

        # A 下线，T1 改派至 B
        self.assertEqual(
            self.send("offline", 3, id="A"),
            [["start", "T1", "B"]]
        )

        # B 忙碌，T2 进入等待队列
        self.assertEqual(self.request("T2", 4), [])

        # A 返回旧回执，交换机应忽略
        self.assertEqual(
            self.send("done", 5, id="T1", agent="A"),
            []
        )

        self.assertEqual(
            self.switch.snapshot(),
            {
                "online": ["B"],
                "waiting": ["T2"],
                "active": {
                    "T1": "B"
                }
            }
        )

        # B 返回有效回执，交付 T1 并调度 T2
        self.assertEqual(
            self.send("done", 7, id="T1", agent="B"),
            [
                ["result", "T1"],
                ["start", "T2", "B"]
            ]
        )

        # 重复回执不得再次交付或释放资源
        self.assertEqual(
            self.send("done", 8, id="T1", agent="B"),
            []
        )

        self.assertEqual(
            self.switch.snapshot(),
            {
                "online": ["B"],
                "waiting": [],
                "active": {
                    "T2": "B"
                }
            }
        )

        # T2 正常完成
        self.assertEqual(
            self.send("done", 11, id="T2", agent="B"),
            [["result", "T2"]]
        )

        self.assertEqual(
            self.switch.snapshot()["active"],
            {}
        )


if __name__ == "__main__":
    unittest.main()