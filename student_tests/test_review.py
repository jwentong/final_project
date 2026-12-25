import unittest
from student import Switch
from frontend.console import Console


class ReviewTests(unittest.TestCase):
    def test_same_node_restart(self):
        sw = Switch()
        def send(kind, t, **fields):
            return sw.step(dict(type=kind, time=t, mode="static", **fields))
        a = dict(id="A", skills=["math"], capacity=1, delay=5, cost=2)
        send("register", 0, agent=a)
        send("request", 0, task=dict(id="x", skill="math", deadline=20, deps=[], target="A"))
        send("offline", 1, id="A")
        self.assertEqual(send("register", 2, agent=a), [["start", "x", "A"]])
        self.assertEqual(send("done", 5, id="x", agent="A"), [])
        self.assertEqual(sw.snapshot()["active"], {"x": "A"})
        self.assertEqual(send("done", 7, id="x", agent="A"), [["result", "x"]])

    def test_capacity_decrease_preserves_sessions(self):
        c = Console()
        for nid in ("A02", "A03", "A04"):
            c.offline(nid)
        for _ in range(3):
            c.request("math", 30)
        c.capacity("A01", 1)
        c.advance(2)
        self.assertEqual(c.state()["metrics"]["utilization"], 1)
        self.assertEqual(len(c.switch.snapshot()["waiting"]), 1)
        c.advance(8)
        self.assertEqual(c.state()["metrics"]["success"], 3)

    def test_ppt_failover(self):
        c = Console()
        for nid in list(c.catalog):
            c.offline(nid)
        for nid in "AB":
            c.register(dict(id=nid, skills=["math"], capacity=1, delay=2, cost=2))
        c.request("math", 20, task_id="x")
        c.advance(1)
        c.offline("A")
        c.advance(1)
        self.assertEqual(c.switch.snapshot()["active"], {"x": "B"})
        c.advance(1)
        self.assertEqual(c.state()["metrics"]["cost"], 4)
        self.assertEqual(c.state()["metrics"]["success"], 1)
        self.assertEqual(c.switch.snapshot(), dict(online=["B"], active={}, waiting=[]))
