"""自拟测试：协议边界、故障改派与 custom 策略公平性。

运行：python -m unittest discover -s student_tests -v
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task
from simulator import scenario, simulate
from student import Switch


def run(events, mode="static", log=None):
    """用教师仿真器驱动同一个 Switch 实例，可选记录所有 start 动作。"""
    switch = Switch()

    def send(e):
        if e["type"] == "reset":
            switch.__init__()
            return []
        actions = switch.step(e)
        if log is not None:
            log.extend(a for a in actions if a[0] == "start")
        return actions

    return simulate(send, [dict(e) for e in events], mode)


class TestProtocolBoundaries(unittest.TestCase):
    def test_first_stage_exchange_delivers_once(self):
        sw = Switch()

        def step(e):
            return sw.step(dict(e, mode="static"))

        self.assertEqual(step(register(agent("A"))), [])
        self.assertEqual(step(register(agent("B"))), [])
        self.assertEqual(step(event("discover", 1, skill="math")), [["found", ["A", "B"]]])
        self.assertEqual(sw.snapshot(), {"online": ["A", "B"], "waiting": [], "active": {}})
        self.assertEqual(step(request(task("T1", target="B"), 1)), [["start", "T1", "B"]])
        self.assertEqual(step(event("done", 3, id="T1", agent="B")), [["result", "T1"]])
        self.assertEqual(step(event("done", 3, id="T1", agent="B")), [])
        self.assertEqual(sw.snapshot(), {"online": ["A", "B"], "waiting": [], "active": {}})

    def test_fault_reroute_ignores_stale_receipt(self):
        sw = Switch()

        def step(e):
            return sw.step(dict(e, mode="static"))

        step(register(agent("A")))
        step(register(agent("B")))
        self.assertEqual(step(request(task("T1", deadline=10), 1)), [["start", "T1", "A"]])
        self.assertEqual(step(event("offline", 3, id="A")), [["start", "T1", "B"]])
        self.assertEqual(step(event("done", 5, id="T1", agent="A")), [])
        self.assertEqual(step(event("done", 7, id="T1", agent="B")), [["result", "T1"]])
        self.assertEqual(step(event("done", 7, id="T1", agent="B")), [])
        self.assertEqual(sw.snapshot(), {"online": ["B"], "waiting": [], "active": {}})

    def test_cancel_releases_then_dispatches_waiter(self):
        sw = Switch()

        def step(e):
            return sw.step(dict(e, mode="static"))

        step(register(agent("A", capacity=1)))
        self.assertEqual(step(request(task("T1"), 0)), [["start", "T1", "A"]])
        self.assertEqual(step(request(task("T2"), 0)), [])
        self.assertEqual(sw.snapshot()["waiting"], ["T2"])
        self.assertEqual(step(event("cancel", 1, id="T1")), [["cancelled", "T1"], ["start", "T2", "A"]])

    def test_reregister_preserves_occupancy_and_updates_capacity(self):
        sw = Switch()

        def step(e):
            return sw.step(dict(e, mode="static"))

        step(register(agent("A", capacity=1)))
        self.assertEqual(step(request(task("T1"), 0)), [["start", "T1", "A"]])
        self.assertEqual(step(register(agent("A", skills=["math"], capacity=2))), [])
        self.assertEqual(sw.snapshot(), {"online": ["A"], "waiting": [], "active": {"T1": "A"}})
        self.assertEqual(step(request(task("T2"), 1)), [["start", "T2", "A"]])

    def test_finish_at_deadline_expires_instead_of_result(self):
        sw = Switch()

        def step(e):
            return sw.step(dict(e, mode="static"))

        step(register(agent("A", delay=2)))
        self.assertEqual(step(request(task("x", deadline=2), 0)), [["start", "x", "A"]])
        self.assertEqual(step(event("tick", 2, id="x")), [["expire", "x"]])
        self.assertEqual(step(event("done", 2, id="x", agent="A")), [])
        self.assertEqual(sw.snapshot(), {"online": ["A"], "waiting": [], "active": {}})


class TestCustomFairness(unittest.TestCase):
    def test_custom_shares_load_between_heterogeneous_nodes(self):
        events = [register(agent("A", ["math"], 1, 1, 1)), register(agent("B", ["math"], 1, 5, 5))]
        for i, t in enumerate((0, 2, 4, 6, 8)):
            events.append(request(task(f"T{i}", "math", t + 30), t))
        starts = []
        metrics = run(events, "custom", log=starts)
        used = {a[2] for a in starts}
        self.assertEqual(used, {"A", "B"}, "空闲的 B 也应分担负载，而不是全部派给 A")
        self.assertGreaterEqual(metrics["fairness"], 0.9)

    def test_custom_fairness_not_below_baselines(self):
        groups, seed = (1, 2, 7), 1
        means = {}
        for mode in ("random", "round_robin", "least_load", "custom"):
            values = [run(scenario(g, seed), mode)["fairness"] for g in groups]
            means[mode] = sum(values) / len(values)
        best_baseline = max(means[m] for m in ("random", "round_robin", "least_load"))
        self.assertGreaterEqual(
            means["custom"], best_baseline,
            f"custom={means['custom']:.4f} 低于对照策略 {means}")


if __name__ == "__main__":
    unittest.main()
