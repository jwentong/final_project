"""Independent black-box checks. No imports from the public case bank."""
import unittest
from student import Switch


class Session(unittest.TestCase):
    def setUp(self):
        self.s = Switch()
        self.mode = "static"

    def emit(self, time, kind, **data):
        return self.s.step(dict(time=time, type=kind, mode=self.mode, **data))

    def node(self, name, when=0, skill="math", capacity=1, delay=4, cost=2):
        return self.emit(when, "register", agent=dict(
            id=name, skills=[skill], capacity=capacity, delay=delay, cost=cost))

    def send(self, name, when=0, limit=20, target=None, deps=(), skill="math"):
        return self.emit(when, "request", task=dict(
            id=name, skill=skill, deadline=limit, deps=list(deps), target=target))

    def test_cancel_reuses_slot_but_not_id(self):
        self.node("A")
        self.send("first")
        self.send("next")
        self.assertEqual(self.emit(2, "cancel", id="first"),
                         [["cancelled", "first"], ["start", "next", "A"]])
        self.assertEqual(self.send("first", 3), [])
        self.assertEqual(self.emit(4, "done", id="first", agent="A"), [])
        self.assertEqual(self.s.snapshot()["active"], {"next": "A"})

    def test_target_reconnect_rejects_earlier_receipt(self):
        self.node("A")
        self.node("B")
        self.send("m", 1, target="A")
        self.emit(2, "offline", id="A")
        self.assertEqual(self.node("A", 3), [["start", "m", "A"]])
        self.assertEqual(self.emit(5, "done", id="m", agent="A"), [])
        self.assertEqual(self.emit(7, "done", id="m", agent="A"), [["result", "m"]])
        self.assertEqual(self.emit(7, "done", id="m", agent="A"), [])

    def test_shrinking_capacity_keeps_existing_calls(self):
        self.node("A", capacity=2)
        self.send("x")
        self.send("y", 1)
        self.node("A", 2, skill="code", capacity=1)
        self.send("z", 3, skill="code")
        self.assertEqual(self.emit(4, "done", id="x", agent="A"), [["result", "x"]])
        self.assertEqual(self.emit(5, "done", id="y", agent="A"),
                         [["result", "y"], ["start", "z", "A"]])

    def test_two_expiries_before_dispatch(self):
        self.node("A")
        self.send("x", limit=4)
        self.send("y", limit=4)
        self.send("z", 1)
        self.assertEqual(self.emit(4, "tick", id="x"),
                         [["expire", "x"], ["expire", "y"], ["start", "z", "A"]])
        self.assertEqual(self.emit(4, "done", id="x", agent="A"), [])

    def test_blocked_head_and_unsuccessful_parent(self):
        self.node("A")
        self.send("root")
        self.send("child", limit=6, deps=["root"])
        self.send("other")
        self.assertEqual(self.emit(1, "cancel", id="root"),
                         [["cancelled", "root"], ["start", "other", "A"]])
        self.assertEqual(self.emit(5, "done", id="other", agent="A"), [["result", "other"]])
        self.assertEqual(self.emit(6, "tick"), [["expire", "child"]])

    def test_discovery_and_snapshot_are_isolated(self):
        self.node("B")
        self.node("A")
        self.send("x", target="A")
        self.assertEqual(self.emit(1, "discover", skill="math", target=None),
                         [["found", ["A", "B"]]])
        state = self.s.snapshot()
        state["online"].clear()
        state["active"].clear()
        self.assertEqual(self.s.snapshot(), dict(online=["A", "B"], active={"x":"A"}, waiting=[]))

    def test_time_feasibility_and_target(self):
        self.mode = "custom"
        self.node("A", delay=5, cost=1)
        self.node("B", delay=4, cost=9)
        self.assertEqual(self.send("x", limit=5), [["start", "x", "B"]])
        self.assertEqual(self.send("y", limit=5, target="A"), [])
        self.assertEqual(self.emit(4, "done", id="x", agent="B"), [["result", "x"]])
        self.assertEqual(self.emit(5, "tick"), [["expire", "y"]])

    def test_offline_requeues_in_dispatch_order(self):
        self.node("A", capacity=2)
        self.node("B")
        self.send("z")
        self.send("a")
        self.assertEqual(self.emit(1, "offline", id="A"), [["start", "z", "B"]])
        self.assertEqual(self.s.snapshot()["waiting"], ["a"])
        self.assertEqual(self.emit(4, "done", id="z", agent="A"), [])
        self.assertEqual(self.emit(5, "done", id="z", agent="B"),
                         [["result", "z"], ["start", "a", "B"]])


if __name__ == "__main__":
    unittest.main()
