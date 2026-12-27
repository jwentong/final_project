import unittest

from student import Switch


def request(task_id, skill="math", deadline=20, deps=None, target=None):
    return {
        "type": "request",
        "time": 0,
        "mode": "custom",
        "task": {
            "id": task_id,
            "skill": skill,
            "deadline": deadline,
            "deps": deps or [],
            "target": target,
        },
    }


class SwitchTests(unittest.TestCase):
    def test_capacity_queue_and_release(self):
        switch = Switch()
        switch.step({"type": "register", "time": 0, "mode": "custom", "agent": {
            "id": "A", "skills": ["math"], "capacity": 1,
            "delay": 2, "cost": 2,
        }})
        self.assertEqual(switch.step(request("T1")), [["start", "T1", "A"]])
        self.assertEqual(switch.step(request("T2")), [])
        self.assertEqual(switch.snapshot()["waiting"], ["T2"])
        self.assertEqual(switch.step({"type": "done", "time": 2, "mode": "custom", "id": "T1", "agent": "A"}),
                         [["result", "T1"], ["start", "T2", "A"]])

    def test_dependency_is_not_started_early(self):
        switch = Switch()
        switch.step({"type": "register", "time": 0, "mode": "custom", "agent": {
            "id": "A", "skills": ["math"], "capacity": 1,
            "delay": 2, "cost": 2,
        }})
        switch.step(request("root"))
        result = switch.step(request("join", deps=["root"]))
        self.assertEqual(result, [])
        self.assertEqual(switch.snapshot()["waiting"], ["join"])

    def test_offline_active_task_is_re_routed(self):
        switch = Switch()
        for node_id in ("A", "B"):
            switch.step({"type": "register", "time": 0, "mode": "custom", "agent": {
                "id": node_id, "skills": ["math"], "capacity": 1,
                "delay": 2, "cost": 2,
            }})
        switch.step(request("T1"))
        result = switch.step({"type": "offline", "time": 1, "mode": "custom", "id": "A"})
        self.assertEqual(result, [["start", "T1", "B"]])
        self.assertEqual(switch.snapshot()["active"], {"T1": "B"})


if __name__ == "__main__":
    unittest.main()
