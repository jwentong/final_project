import unittest
from student import Switch


class Protocol(unittest.TestCase):
    def setUp(self):
        self.s = Switch()
        self.mode = "static"
        self.up("A")

    def send(self, kind, now=0, **fields):
        return self.s.step(dict(type=kind, mode=self.mode, time=now, **fields))

    def up(self, name, now=0, capacity=1, delay=2, cost=2, skills=("math",)):
        return self.send("register", now, agent=dict(id=name, skills=list(skills),
                         capacity=capacity, delay=delay, cost=cost))

    def ask(self, key, now=0, deadline=20, target=None, deps=()):
        return self.send("request", now, task=dict(id=key, skill="math", deadline=deadline,
                         target=target, deps=list(deps)))

    def test_cancel_refill(self):
        self.ask("x")
        self.ask("y")
        self.assertEqual(self.send("cancel", 1, id="x"),
                         [["cancelled", "x"], ["start", "y", "A"]])
        self.assertEqual(self.send("done", 2, id="x", agent="A"), [])
        self.assertEqual(self.s.snapshot()["active"], {"y": "A"})

    def test_deadline_tie(self):
        self.ask("x", deadline=2)
        self.ask("y", deadline=2)
        self.ask("z")
        self.assertEqual(self.send("done", 2, id="x", agent="A"),
                         [["expire", "x"], ["expire", "y"], ["start", "z", "A"]])
        self.assertEqual(self.send("tick", 2), [])

    def test_restore_target(self):
        self.up("B")
        self.ask("x", target="A")
        self.assertEqual(self.send("offline", 1, id="A"), [])
        self.assertEqual(self.s.snapshot()["waiting"], ["x"])
        self.assertEqual(self.up("A", 3), [["start", "x", "A"]])
        self.assertEqual(self.send("done", 5, id="x", agent="A"), [["result", "x"]])
        self.assertEqual(self.ask("x", 6), [])

    def test_busy_discovery_and_update(self):
        self.ask("x")
        self.up("A", skills=("math", "code"))
        self.assertEqual(self.send("discover", skill="code", target=None), [["found", ["A"]]])
        self.assertEqual(self.ask("y"), [])
        self.assertEqual(self.up("A", capacity=2), [["start", "y", "A"]])

    def test_skip_and_join(self):
        self.up("B")
        self.ask("z", deps=["x", "y"])
        self.assertEqual(self.ask("x"), [["start", "x", "A"]])
        self.ask("y")
        self.assertEqual(self.send("done", 2, id="y", agent="B"), [["result", "y"]])
        self.assertEqual(self.send("done", 2, id="x", agent="A"),
                         [["result", "x"], ["start", "z", "A"]])

    def test_custom_strict_finish(self):
        self.mode = "custom"
        self.up("B", delay=1, cost=10)
        self.assertEqual(self.ask("x", deadline=2), [["start", "x", "B"]])
        self.assertEqual(self.ask("y", deadline=1), [])
        self.assertEqual(self.send("tick", 1), [["expire", "y"]])

    def test_snapshots_are_copies(self):
        self.ask("x")
        self.s.snapshot()["active"].clear()
        self.assertEqual(self.s.snapshot()["active"], {"x": "A"})
