"""独立构造业务事件，逐步断言外部可见动作与状态。"""
import unittest

from student import Switch


class Exchange(unittest.TestCase):
    def setUp(self):
        self.switch = Switch()
        self.mode = "static"

    def send(self, kind, time=0, **fields):
        return self.switch.step(dict(type=kind, time=time, mode=self.mode, **fields))

    def register(self, name="A", time=0, skills=("math",), capacity=1, delay=4, cost=2):
        return self.send("register", time, agent=dict(id=name, skills=list(skills),
                         capacity=capacity, delay=delay, cost=cost))

    def request(self, name, time=0, deadline=20, deps=(), target=None, skill="math"):
        return self.send("request", time, task=dict(id=name, skill=skill,
                         deadline=deadline, deps=list(deps), target=target))

    def test_target_once(self):
        self.register("B")
        self.register()
        self.assertEqual(self.send("discover", skill="math", target=None), [["found", ["A", "B"]]])
        self.assertEqual(self.request("one", target="B"), [["start", "one", "B"]])
        view = self.switch.snapshot()
        view["active"].clear()
        self.assertEqual(self.send("done", 4, id="one", agent="B"), [["result", "one"]])
        self.assertEqual(self.send("done", 5, id="one", agent="B"), [])
        self.assertEqual(self.request("one", 6), [])
        self.assertEqual(self.switch.snapshot()["active"], {})

    def test_expire_batch_before_refill(self):
        self.register()
        self.request("a", deadline=4)
        self.request("b", deadline=4)
        self.request("c")
        self.assertEqual(self.send("done", 4, id="a", agent="A"),
                         [["expire", "a"], ["expire", "b"], ["start", "c", "A"]])
        self.assertEqual(self.send("tick", 4, id="b"), [])

    def test_cancel_skip_dependency(self):
        self.register()
        self.request("root")
        self.request("child", deps=["root"])
        self.request("other")
        self.assertEqual(self.send("cancel", 1, id="root"),
                         [["cancelled", "root"], ["start", "other", "A"]])
        self.assertEqual(self.switch.snapshot()["waiting"], ["child"])
        self.assertEqual(self.send("cancel", 2, id="child"), [["cancelled", "child"]])
        self.assertEqual(self.send("cancel", 3, id="child"), [])

    def test_busy_update(self):
        self.register()
        self.request("a")
        self.register(skills=["code"])
        self.assertEqual(self.send("discover", skill="code", target=None), [["found", ["A"]]])
        self.assertEqual(self.request("b", skill="code"), [])
        self.assertEqual(self.request("c"), [["reject", "c"]])
        self.assertEqual(self.send("done", 4, id="a", agent="A"),
                         [["result", "a"], ["start", "b", "A"]])

    def test_recover_same_id(self):
        self.register()
        self.register("B")
        self.request("job", target="A")
        self.assertEqual(self.send("offline", 1, id="A"), [])
        self.assertEqual(self.register("A", 2), [["start", "job", "A"]])
        self.assertEqual(self.send("done", 4, id="job", agent="A"), [])
        self.assertEqual(self.send("done", 6, id="job", agent="A"), [["result", "job"]])

    def test_diamond(self):
        self.register(capacity=2)
        self.request("r")
        self.request("join", deps=["l", "h"])
        for name in ("l", "h"):
            self.request(name, deps=["r"])
        self.assertEqual(self.send("done", 4, id="r", agent="A"),
                         [["result", "r"], ["start", "l", "A"], ["start", "h", "A"]])
        self.assertEqual(self.send("done", 8, id="l", agent="A"), [["result", "l"]])
        self.assertEqual(self.send("done", 8, id="h", agent="A"),
                         [["result", "h"], ["start", "join", "A"]])

    def test_custom_strict_deadline(self):
        self.mode = "custom"
        self.register(delay=5, cost=1)
        self.register("B", delay=3, cost=9)
        self.assertEqual(self.request("urgent", deadline=5), [["start", "urgent", "B"]])
        self.assertEqual(self.request("next", deadline=5), [])
        self.assertEqual(self.send("tick", 5), [["expire", "urgent"], ["expire", "next"]])
