import unittest
from student import Switch


def agent(node_id, skills=("math",), capacity=1, delay=2, cost=2):
    return {"id": node_id, "skills": list(skills), "capacity": capacity,
            "delay": delay, "cost": cost}


def task(task_id, skill="math", deadline=20, deps=None, target=None):
    return {"id": task_id, "skill": skill, "deadline": deadline,
            "deps": deps or [], "target": target}


class SwitchTests(unittest.TestCase):
    def test_capacity_queue_and_release(self):
        switch = Switch()
        switch.step({"type": "register", "time": 0,
                     "mode": "custom", "agent": agent("A")})
        self.assertEqual(switch.step({"type": "request", "time": 1,
                                      "mode": "custom", "task": task("T1")}),
                         [["start", "T1", "A"]])
        self.assertEqual(switch.step({"type": "request", "time": 2,
                                      "mode": "custom", "task": task("T2")}),
                         [])
        self.assertEqual(switch.step({"type": "done", "time": 3,
                                      "mode": "custom", "id": "T1", "agent": "A"}),
                         [["result", "T1"], ["start", "T2", "A"]])

    def test_offline_requeues_and_reroutes(self):
        switch = Switch()
        switch.step({"type": "register", "time": 0, "mode": "custom",
                     "agent": agent("A")})
        switch.step({"type": "register", "time": 0, "mode": "custom",
                     "agent": agent("B")})
        switch.step({"type": "request", "time": 1, "mode": "custom",
                     "task": task("T1")})
        self.assertEqual(switch.step({"type": "offline", "time": 2,
                                      "mode": "custom", "id": "A"}),
                         [["start", "T1", "B"]])

    def test_dependency_and_cancel(self):
        switch = Switch()
        switch.step({"type": "register", "time": 0, "mode": "custom",
                     "agent": agent("A")})
        switch.step({"type": "request", "time": 1, "mode": "custom",
                     "task": task("T1")})
        switch.step({"type": "request", "time": 1, "mode": "custom",
                     "task": task("T2", deps=["T1"])})
        self.assertEqual(switch.snapshot()["waiting"], ["T2"])
        self.assertEqual(switch.step({"type": "cancel", "time": 2,
                                      "mode": "custom", "id": "T1"}),
                         [["cancelled", "T1"]])
        self.assertEqual(switch.snapshot()["waiting"], ["T2"])


if __name__ == "__main__":
    unittest.main()
