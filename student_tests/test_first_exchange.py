"""第一阶段验收：注册 A、B，查询 math，向指定节点发出 T1，只交付一次。"""
import unittest

from student_tests.helpers import agent, event, register, request, run, task


class FirstExchange(unittest.TestCase):
    def test_t1_is_delivered_once_and_released(self):
        receipt = event("done", 3, id="T1", agent="B")
        switch, out = run([
            register(agent("A")), register(agent("B")),
            event("discover", 0, skill="math", target=None),
            request(task("T1", target="B"), 1),
        ])
        self.assertEqual(out, [[], [], [["found", ["A", "B"]]], [["start", "T1", "B"]]])
        self.assertEqual(switch.snapshot(),
                         {"online": ["A", "B"], "waiting": [], "active": {"T1": "B"}})

        self.assertEqual(switch.step(dict(receipt, mode="static")), [["result", "T1"]])
        self.assertEqual(switch.step(dict(receipt, mode="static")), [], "同一回执再来一次不能重复交付")
        self.assertEqual(switch.snapshot(), {"online": ["A", "B"], "waiting": [], "active": {}})


if __name__ == "__main__":
    unittest.main()
