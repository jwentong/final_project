"""自主调度的独立测试，检查可行性、等待机会和基准行为隔离。"""

import unittest
from student import Switch
from student_tests.test_p1_single_exchange import send, node, job


class CustomPolicyTest(unittest.TestCase):
    def test_custom_avoids_infeasible_cheap_node(self):
        sw = Switch()
        send(sw, "register", mode="custom", agent=node("a-slow", ["render"], delay=9, cost=1))
        send(sw, "register", mode="custom", agent=node("z-fast", ["render"], delay=2, cost=5))
        self.assertEqual(send(sw, "request", 1, mode="custom",
                              task=job("urgent", "render", deadline=6)),
                         [["start", "urgent", "z-fast"]])

    def test_custom_waits_for_fast_node_instead_of_wasting_cost(self):
        sw = Switch()
        send(sw, "register", mode="custom", agent=node("a-fast", ["render"], delay=2))
        send(sw, "register", mode="custom", agent=node("z-slow", ["render"], delay=10))
        send(sw, "request", 0, mode="custom", task=job("first", "render", target="a-fast"))
        self.assertEqual(send(sw, "request", 1, mode="custom",
                              task=job("second", "render", deadline=6)), [])
        self.assertEqual(sw.snapshot()["waiting"], ["second"])
        self.assertEqual(send(sw, "done", 2, mode="custom", id="first", agent="a-fast"),
                         [["result", "first"], ["start", "second", "a-fast"]])

    def test_deadline_equality_not_feasible_but_static_unchanged(self):
        for mode, expected in (
            ("custom", []),
            ("static", [["start", "equal", "worker"]])
        ):
            sw = Switch()
            send(sw, "register", mode=mode, agent=node("worker", ["render"], delay=3))
            self.assertEqual(send(sw, "request", 1, mode=mode,
                                  task=job("equal", "render", deadline=4)), expected)
            self.assertEqual(send(sw, "tick", 4, mode=mode, id="equal"),
                             [["expire", "equal"]])
            self.assertEqual(sw.snapshot()["active"], {})

    def test_target_restriction_preserved(self):
        sw = Switch()
        send(sw, "register", mode="custom", agent=node("a-fast", ["render"], delay=1, cost=1))
        send(sw, "register", mode="custom", agent=node("z-target", ["render"], delay=4, cost=9))
        self.assertEqual(send(sw, "request", 0, mode="custom",
                              task=job("targeted", "render", deadline=20, target="z-target")),
                         [["start", "targeted", "z-target"]])

    def test_custom_repeatable_under_ties(self):
        def run():
            sw = Switch()
            send(sw, "register", mode="custom", agent=node("z", ["render"], delay=2))
            send(sw, "register", mode="custom", agent=node("a", ["render"], delay=2))
            return send(sw, "request", 1, mode="custom", task=job("tie", "render"))
        self.assertEqual(run(), [["start", "tie", "a"]])
        self.assertEqual(run(), run())


if __name__ == "__main__":
    unittest.main()
