import unittest

from student import Switch


def agent(agent_id="A", capacity=1):
    return {
        "id": agent_id,
        "skills": ["math"],
        "capacity": capacity,
        "delay": 2,
        "cost": 3,
    }


def task(task_id, deps=None, deadline=20):
    return {
        "id": task_id,
        "skill": "math",
        "deadline": deadline,
        "deps": deps or [],
        "target": None,
    }


def event(kind, time=0, **fields):
    return dict(type=kind, time=time, mode="static", **fields)


class SwitchRegressionTests(unittest.TestCase):
    def setUp(self):
        self.switch = Switch()
        self.switch.step(event("register", agent=agent()))

    def test_completion_releases_capacity_and_wakes_fifo_task(self):
        self.assertEqual(
            self.switch.step(event("request", task=task("first"))),
            [["start", "first", "A"]],
        )
        self.assertEqual(self.switch.step(event("request", task=task("next"))), [])
        self.assertEqual(
            self.switch.step(event("done", 2, id="first", agent="A")),
            [["result", "first"], ["start", "next", "A"]],
        )
        self.assertEqual(
            self.switch.snapshot(),
            {"online": ["A"], "waiting": [], "active": {"next": "A"}},
        )

    def test_offline_reroutes_and_old_node_receipt_is_ignored(self):
        self.switch.step(event("register", agent=agent("B")))
        self.switch.step(event("request", task=task("move")))
        self.assertEqual(
            self.switch.step(event("offline", 1, id="A")),
            [["start", "move", "B"]],
        )
        self.assertEqual(
            self.switch.step(event("done", 2, id="move", agent="A")), []
        )
        self.assertEqual(
            self.switch.step(event("done", 2, id="move", agent="B")),
            [["result", "move"]],
        )

    def test_cancel_releases_capacity_and_stale_completion_is_harmless(self):
        self.switch.step(event("request", task=task("cancel-me")))
        self.switch.step(event("request", task=task("waiting")))
        self.assertEqual(
            self.switch.step(event("cancel", 1, id="cancel-me")),
            [["cancelled", "cancel-me"], ["start", "waiting", "A"]],
        )
        self.assertEqual(
            self.switch.step(event("done", 2, id="cancel-me", agent="A")), []
        )

    def test_deadline_tick_expires_running_task_and_releases_capacity(self):
        self.switch.step(event("request", task=task("expires", deadline=1)))
        self.assertEqual(
            self.switch.step(event("tick", 1, id="expires")),
            [["expire", "expires"]],
        )
        self.assertEqual(self.switch.snapshot()["active"], {})
        self.assertEqual(
            self.switch.step(event("request", 1, task=task("replacement"))),
            [["start", "replacement", "A"]],
        )


if __name__ == "__main__":
    unittest.main()
