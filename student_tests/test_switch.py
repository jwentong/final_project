import unittest

from student import Switch


def reg(name, skills=None, capacity=1, delay=2, cost=2):
    return {"type": "register", "time": 0, "mode": "static",
            "agent": {"id": name, "skills": skills or ["math"], "capacity": capacity, "delay": delay, "cost": cost}}


def req(name, task_id="x", skill="math", deadline=20, deps=None, target=None, time=0, mode="static"):
    return {"type": "request", "time": time, "mode": mode,
            "task": {"id": task_id, "skill": skill, "deadline": deadline,
                     "deps": deps or [], "target": target}}


class SwitchTests(unittest.TestCase):

    def test_queue_and_release(self):
        s = Switch()
        self.assertEqual(s.step(reg("A")), [])
        self.assertEqual(s.step(req("x", "x")), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", "y", time=1)), [])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": ["y"], "active": {"x": "A"}})
        self.assertEqual(s.step({"type": "done", "time": 2, "mode": "static", "id": "x", "agent": "A"}),
                         [["result", "x"], ["start", "y", "A"]])

    def test_offline_requeue_and_stale_done(self):
        s = Switch()
        s.step(reg("A"))
        s.step(reg("B"))
        self.assertEqual(s.step(req("x", "x")), [["start", "x", "A"]])
        self.assertEqual(s.step({"type": "offline", "time": 1, "mode": "static", "id": "A"}),
                         [["start", "x", "B"]])
        self.assertEqual(s.step({"type": "done", "time": 2, "mode": "static", "id": "x", "agent": "A"}), [])
        self.assertEqual(s.step({"type": "done", "time": 3, "mode": "static", "id": "x", "agent": "B"}),
                         [["result", "x"]])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": [], "active": {}})

    def test_deadline_expire(self):
        s = Switch()
        s.step(reg("A", delay=2))
        self.assertEqual(s.step(req("x", "z", deadline=1)), [["start", "z", "A"]])
        self.assertEqual(s.step({"type": "tick", "time": 1, "mode": "static", "id": "z"}),
                         [["expire", "z"]])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {}})

    def test_cancel_frees_slot(self):
        s = Switch()
        s.step(reg("A"))
        s.step(req("x", "x"))
        self.assertEqual(s.step(req("y", "y", time=1)), [])
        self.assertEqual(s.step({"type": "cancel", "time": 1, "mode": "static", "id": "x"}),
                         [["cancelled", "x"], ["start", "y", "A"]])

    def test_custom_skips_infeasible_node(self):
        s = Switch()
        s.step(reg("A", delay=30, cost=1))
        s.step(reg("B", delay=2, cost=5))
        actions = s.step(req("x", "x", deadline=5, mode="custom"))
        self.assertEqual(actions, [["start", "x", "B"]])

    def test_deps_wait_and_skip(self):
        s = Switch()
        s.step(reg("A"))
        s.step(req("x", "x", time=0))
        self.assertEqual(s.step(req("y", "y", deps=["x"], time=1)), [])
        snap = s.snapshot()
        self.assertEqual(snap["waiting"], ["y"])
        self.assertEqual(snap["active"], {"x": "A"})


if __name__ == "__main__":
    unittest.main()
