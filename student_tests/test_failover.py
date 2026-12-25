"""任务书图 2：同一初始状态下的正常路径与故障路径。"""
import unittest

from student_tests.helpers import agent, event, register, request, run, task

START = [register(agent("A", delay=4)), register(agent("B", delay=4)),
         request(task("T1", deadline=10), 1)]


class Failover(unittest.TestCase):
    def test_normal_path(self):
        switch, out = run(START + [event("done", 5, id="T1", agent="A")])
        self.assertEqual(out[2:], [[["start", "T1", "A"]], [["result", "T1"]]])
        self.assertEqual(switch.snapshot()["active"], {})

    def test_failure_path(self):
        switch, out = run(START + [
            event("offline", 3, id="A"),
            event("done", 5, id="T1", agent="A"),
            event("done", 7, id="T1", agent="B"),
        ])
        self.assertEqual(out[2:], [
            [["start", "T1", "A"]],
            [["start", "T1", "B"]],
            [],
            [["result", "T1"]],
        ])
        self.assertEqual(switch.snapshot(), {"online": ["B"], "waiting": [], "active": {}})


if __name__ == "__main__":
    unittest.main()
