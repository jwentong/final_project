import unittest
from frontend.console import Console
from student import Switch


class HighPriorityTests(unittest.TestCase):
    def test_no_phantom_deadline(self):
        c = Console()
        c.request("math", 24)
        c.next_event()
        self.assertEqual(c.now, 3)
        self.assertIsNone(c.state()["next_event_time"])
        c.next_event()
        self.assertEqual(c.now, 3)
        self.assertAlmostEqual(c.state()["metrics"]["utilization"], 1/6)

    def test_cancel_and_expiry(self):
        c = Console()
        c.cancel(c.request("math", 4))
        c.request("math", 8, target="A01")
        self.assertEqual(c.state()["next_event_time"], 5)
        c.next_event()
        self.assertEqual(c.now, 5)
        c.request("math", 3)
        self.assertIn("截止", c.state()["tasks"][-1]["route"]["rows"][1]["reason"])
        c.next_event()
        self.assertEqual(c.state()["tasks"][-1]["status"], "expired")
        self.assertIsNone(c.state()["next_event_time"])

    def test_failover_snapshots_and_stale_receipt(self):
        c = Console()
        tid = c.request("math", 24)
        original = c.state()["tasks"][0]["attempts"][0]["route"]
        c.advance(1)
        c.offline("A02")
        self.assertEqual(c.state()["next_event_time"], 6)
        c.next_event()
        self.assertEqual(c.now, 6)
        self.assertTrue(any(e["event"]["type"]=="discarded_done" for e in c.logs))
        first, second = c.tasks[tid]["attempts"]
        self.assertEqual(first["route"], original)
        self.assertEqual(second["route"]["rows"][1]["reason"], "离线")
        self.assertEqual(second["route"]["chosen"], "A01")
        self.assertIsNone(c.state()["next_event_time"])

    def test_real_candidate_scores_and_no_policy_drift(self):
        for mode in ("static", "random", "round_robin", "least_load", "custom"):
            c = Console()
            c.set_mode(mode)
            for _ in range(6):
                c.request("math", 24)
            c.advance(24)
            plain = Switch()
            for log in c.logs:
                if log["source"] == "switch":
                    self.assertEqual(plain.step(log["event"]), log["actions"])
            for task in c.tasks.values():
                a = task["attempts"][0]
                r = a["route"]
                self.assertEqual(r["chosen"], a["agent"])
                self.assertEqual(r["mode"], mode)
                self.assertIn("能力不匹配", r["rows"][2]["reason"])
                if mode == "custom":
                    scores = [(sum(n["parts"]), n["id"]) for n in r["rows"] if not n["reason"]]
                    self.assertEqual(min(scores)[1], a["agent"])
            self.assertEqual(c.tasks["T001"]["attempts"][0]["route"]["rows"][0]["busy"], 0)

    def test_multi_dispatch(self):
        c = Console()
        c.capacity("A01", 1)
        for _ in range(3):
            c.request("math", 20, target="A01")
        self.assertIn("满载", c.state()["tasks"][1]["route"]["rows"][0]["reason"])
        c.capacity("A01", 3)
        self.assertEqual([t["attempts"][0]["route"]["rows"][0]["busy"]
                          for t in c.tasks.values()], [0, 1, 2])
        c.request("missing", 10)
        self.assertTrue(all(n["reason"] for n in c.state()["tasks"][-1]["route"]["rows"]))
