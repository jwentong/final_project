import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from student import Switch


def agent(name, skills=None, capacity=1, delay=2, cost=2):
    return {"id": name, "skills": skills or ["math"], "capacity": capacity,
            "delay": delay, "cost": cost}


def task(name, skill="math", deadline=20, deps=None, target=None):
    return {"id": name, "skill": skill, "deadline": deadline,
            "deps": deps or [], "target": target}


def ev(kind, time=0, **fields):
    return {"type": kind, "time": time, **fields}


class SwitchTests(unittest.TestCase):
    def run_events(self, events, mode="static"):
        switch = Switch()
        results = []
        for event in events:
            event = dict(event, mode=mode)
            if event["type"] == "snapshot":
                results.append(switch.snapshot())
            else:
                results.append(switch.step(event))
        return results, switch

    def test_tick_without_id_expires_all_due_tasks(self):
        """A tick without id must check every due task (regression: 超时用例)."""
        events = [
            ev("register", 0, agent=agent("A", capacity=2, delay=10)),
            ev("request", 0, task=task("T1", deadline=5)),
            ev("request", 0, task=task("T2", deadline=5)),
            ev("request", 0, task=task("T3", deadline=20)),
            ev("tick", 5),
            ev("snapshot", 5),
        ]
        results, _ = self.run_events(events)
        self.assertEqual(results[1], [["start", "T1", "A"]])
        self.assertEqual(results[2], [["start", "T2", "A"]])
        self.assertEqual(results[3], [])
        self.assertEqual(results[4], [["expire", "T1"], ["expire", "T2"], ["start", "T3", "A"]])
        self.assertEqual(results[5], {"online": ["A"], "waiting": [], "active": {"T3": "A"}})

    def test_stale_receipt_ignored_and_result_delivered_once(self):
        """A receipt from the old agent must not release the new agent."""
        events = [
            ev("register", 0, agent=agent("A", delay=3)),
            ev("register", 0, agent=agent("B", delay=3)),
            ev("request", 0, task=task("x")),
            ev("offline", 1, id="A"),
            ev("done", 2, id="x", agent="A"),
            ev("done", 3, id="x", agent="B"),
            ev("done", 4, id="x", agent="B"),
            ev("snapshot", 4),
        ]
        results, _ = self.run_events(events)
        self.assertEqual(results[2], [["start", "x", "A"]])
        self.assertEqual(results[3], [["start", "x", "B"]])
        self.assertEqual(results[4], [])
        self.assertEqual(results[5], [["result", "x"]])
        self.assertEqual(results[6], [])
        self.assertEqual(results[7], {"online": ["B"], "waiting": [], "active": {}})

    def test_offline_requeues_in_arrival_order_and_redispatches(self):
        events = [
            ev("register", 0, agent=agent("A", capacity=2, delay=5)),
            ev("register", 0, agent=agent("B", capacity=2, delay=5)),
            ev("request", 0, task=task("T1", deadline=30)),
            ev("request", 0, task=task("T2", deadline=30)),
            ev("request", 0, task=task("T3", deadline=30)),
            ev("request", 0, task=task("T4", deadline=30)),
            ev("request", 0, task=task("T5", deadline=30)),
            ev("offline", 1, id="A"),
            ev("snapshot", 1),
            ev("done", 2, id="T3", agent="B"),
            ev("snapshot", 2),
        ]
        results, _ = self.run_events(events)
        self.assertEqual(results[2], [["start", "T1", "A"]])
        self.assertEqual(results[3], [["start", "T2", "A"]])
        self.assertEqual(results[4], [["start", "T3", "B"]])
        self.assertEqual(results[5], [["start", "T4", "B"]])
        self.assertEqual(results[6], [])
        # Requeued tasks keep arrival order ahead of tasks that were already waiting.
        self.assertEqual(results[7], [])
        self.assertEqual(results[8], {"online": ["B"], "waiting": ["T1", "T2", "T5"],
                                      "active": {"T3": "B", "T4": "B"}})
        self.assertEqual(results[9], [["result", "T3"], ["start", "T1", "B"]])
        self.assertEqual(results[10], {"online": ["B"], "waiting": ["T2", "T5"],
                                       "active": {"T1": "B", "T4": "B"}})

    def test_cancel_releases_slot_then_starts_next(self):
        events = [
            ev("register", 0, agent=agent("A", capacity=1, delay=5)),
            ev("request", 0, task=task("T1")),
            ev("request", 0, task=task("T2")),
            ev("cancel", 1, id="T1"),
            ev("cancel", 2, id="T1"),
            ev("snapshot", 2),
            ev("done", 3, id="T2", agent="A"),
            ev("snapshot", 3),
        ]
        results, _ = self.run_events(events)
        self.assertEqual(results[1], [["start", "T1", "A"]])
        self.assertEqual(results[2], [])
        self.assertEqual(results[3], [["cancelled", "T1"], ["start", "T2", "A"]])
        self.assertEqual(results[4], [])
        self.assertEqual(results[5], {"online": ["A"], "waiting": [], "active": {"T2": "A"}})
        self.assertEqual(results[6], [["result", "T2"]])
        self.assertEqual(results[7], {"online": ["A"], "waiting": [], "active": {}})

    def test_dependency_diamond_runs_branches_in_parallel_and_joins(self):
        events = [
            ev("register", 0, agent=agent("A", capacity=1, delay=1)),
            ev("register", 0, agent=agent("B", capacity=1, delay=1)),
            ev("request", 0, task=task("root")),
            ev("request", 0, task=task("left", deps=["root"])),
            ev("request", 0, task=task("right", deps=["root"])),
            ev("request", 0, task=task("join", deps=["left", "right"])),
            ev("snapshot", 0),
            ev("done", 1, id="root", agent="A"),
            ev("snapshot", 1),
            ev("done", 2, id="left", agent="A"),
            ev("done", 2, id="right", agent="B"),
            ev("snapshot", 2),
        ]
        results, _ = self.run_events(events)
        self.assertEqual(results[2], [["start", "root", "A"]])
        self.assertEqual(results[6], {"online": ["A", "B"], "waiting": ["left", "right", "join"],
                                     "active": {"root": "A"}})
        self.assertEqual(results[7], [["result", "root"], ["start", "left", "A"], ["start", "right", "B"]])
        self.assertEqual(results[8], {"online": ["A", "B"], "waiting": ["join"],
                                     "active": {"left": "A", "right": "B"}})
        self.assertEqual(results[9], [["result", "left"]])
        self.assertEqual(results[10], [["result", "right"], ["start", "join", "A"]])
        self.assertEqual(results[11], {"online": ["A", "B"], "waiting": [], "active": {"join": "A"}})

    def test_custom_never_starts_task_that_cannot_finish_before_deadline(self):
        events = [
            ev("register", 0, agent=agent("Slow", delay=10, cost=1)),
            ev("register", 0, agent=agent("Fast", delay=2, cost=9)),
            ev("request", 0, task=task("T1", deadline=5)),
            ev("snapshot", 0),
        ]
        results, _ = self.run_events(events, mode="custom")
        self.assertEqual(results[2], [["start", "T1", "Fast"]])
        self.assertEqual(results[3], {"online": ["Fast", "Slow"], "waiting": [],
                                      "active": {"T1": "Fast"}})

    def test_discover_lists_busy_nodes_and_filters_target(self):
        events = [
            ev("register", 0, agent=agent("A", skills=["math"])),
            ev("register", 0, agent=agent("B", skills=["math", "code"])),
            ev("request", 0, task=task("x")),
            ev("discover", 0, skill="math", target=None),
            ev("discover", 0, skill="code", target=None),
            ev("discover", 0, skill="math", target="B"),
            ev("discover", 0, skill="code", target="A"),
        ]
        results, _ = self.run_events(events)
        self.assertEqual(results[3], [["found", ["A", "B"]]])
        self.assertEqual(results[4], [["found", ["B"]]])
        self.assertEqual(results[5], [["found", ["B"]]])
        self.assertEqual(results[6], [["found", []]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
