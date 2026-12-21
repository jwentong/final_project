"""独立编排事件。只通过 step、snapshot 观察交换机。"""
import unittest
from student import Switch


class Switching(unittest.TestCase):
    def setUp(self):
        self.s = Switch()
        self.mode = "static"

    def send(self, kind, t=0, **kw):
        return self.s.step(dict(type=kind, time=t, mode=self.mode, **kw))

    def node(self, name, t=0, cap=1, delay=4, skills=("math",), cost=2):
        return self.send("register", t, agent=dict(id=name, skills=list(skills),
                         capacity=cap, delay=delay, cost=cost))

    def job(self, name, t=0, end=20, target=None, deps=()):
        return self.send("request", t, task=dict(id=name, skill="math",
                         deadline=end, deps=list(deps), target=target))

    def test_cancel_skips_unready(self):
        self.node("A")
        self.job("run")
        self.job("blocked", deps=["run"])
        self.job("ready")
        self.assertEqual(self.send("cancel", 1, id="run"),
                         [["cancelled", "run"], ["start", "ready", "A"]])
        self.assertEqual(self.s.snapshot()["waiting"], ["blocked"])
        self.assertEqual(self.send("done", 4, id="run", agent="A"), [])
        self.assertEqual(self.send("tick", 20),
                         [["expire", "blocked"], ["expire", "ready"]])

    def test_failover_stale_then_duplicate(self):
        self.node("A")
        self.node("B")
        self.job("T1", 1, 10)
        self.assertEqual(self.send("offline", 3, id="A"), [["start", "T1", "B"]])
        self.assertEqual(self.send("done", 5, id="T1", agent="A"), [])
        self.assertEqual(self.s.snapshot()["active"], {"T1": "B"})
        self.assertEqual(self.send("done", 7, id="T1", agent="B"), [["result", "T1"]])
        self.assertEqual(self.send("done", 8, id="T1", agent="B"), [])
        self.assertEqual(self.job("T1", 9), [])
        self.assertFalse(self.s.snapshot()["active"])

    def test_deadline_beats_done(self):
        self.node("A")
        self.job("x", end=4)
        self.job("y", end=4)
        self.job("z")
        self.assertEqual(self.send("done", 4, id="x", agent="A"),
                         [["expire", "x"], ["expire", "y"], ["start", "z", "A"]])
        self.assertEqual(self.send("tick", 4, id="y"), [])

    def test_target_recovery_and_old_same_id(self):
        self.node("A")
        self.node("B")
        self.job("x", target="A")
        self.assertEqual(self.send("offline", 1, id="A"), [])
        self.assertEqual(self.node("A", 2), [["start", "x", "A"]])
        self.assertEqual(self.send("done", 4, id="x", agent="A"), [])
        self.assertEqual(self.send("done", 6, id="x", agent="A"), [["result", "x"]])

    def test_capacity_change_and_discovery(self):
        self.node("B", cap=2)
        self.job("x")
        self.job("y")
        self.node("B", 1, cap=1, skills=("math", "code"))
        self.assertEqual(self.send("discover", 1, skill="code", target=None), [["found", ["B"]]])
        self.assertEqual(self.job("z", 1), [])
        self.assertEqual(self.send("cancel", 2, id="x"), [["cancelled", "x"]])
        self.assertEqual(self.send("done", 4, id="y", agent="B"),
                         [["result", "y"], ["start", "z", "B"]])

    def test_wrap_join_and_snapshot_isolation(self):
        self.node("P", cap=2)
        self.job("root")
        self.job("join", deps=["left", "right"])
        for name in ("left", "right"):
            self.job(name, deps=["root"])
        self.assertEqual(self.send("done", 4, id="root", agent="P"),
                         [["result", "root"], ["start", "left", "P"], ["start", "right", "P"]])
        self.s.snapshot()["active"].clear()
        self.assertEqual(self.send("done", 8, id="right", agent="P"), [["result", "right"]])
        self.assertEqual(self.send("done", 8, id="left", agent="P"),
                         [["result", "left"], ["start", "join", "P"]])

    def test_custom_avoids_impossible_start(self):
        self.mode = "custom"
        self.node("A", delay=5)
        self.assertEqual(self.job("x", end=5), [])
        self.assertEqual(self.node("B", 1, delay=2, cost=8), [["start", "x", "B"]])
        self.assertEqual(self.send("done", 3, id="x", agent="B"), [["result", "x"]])

    def test_discovery_update_and_no_route(self):
        self.node("N")
        self.job("x")
        self.node("N", 1, skills=("code",))
        self.assertEqual(self.send("discover", 1, skill="math", target=None), [["found", []]])
        self.assertEqual(self.job("y", 1), [["reject", "y"]])
        self.assertEqual(self.send("done", 4, id="x", agent="N"), [["result", "x"]])

    def test_fractional_deadline_rounding(self):
        self.mode = "custom"
        self.node("N", delay=3)
        now = 31 + 1 / 6
        deadline = now + 3
        self.assertGreater(deadline - now, 3)
        self.assertEqual(self.job("fraction", now, deadline), [])
        self.assertEqual(self.send("tick", deadline), [["expire", "fraction"]])
