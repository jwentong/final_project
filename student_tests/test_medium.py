import unittest
from frontend.console import Console, MODES
from frontend.comparison import compare


class MediumTests(unittest.TestCase):
    def test_live_discovery_preserves_history(self):
        c = Console()
        c.discover("math")
        c.offline("A02")
        self.assertEqual(c.state()["latest_discovery"]["nodes"], ["A01"])
        self.assertEqual(c.logs[4]["actions"], [["found", ["A01", "A02"]]])
        c.recover("A02")
        c.discover("math", "A02")
        c.request("math", 15, target="A02")
        self.assertEqual(c.state()["latest_discovery"]["nodes"], ["A02"])
        c.register(dict(c.catalog["A02"], skills=["text"]))
        self.assertEqual(c.state()["latest_discovery"]["nodes"], [])

    def test_workflow_failure(self):
        c = Console()
        c.workflow()
        c.cancel("T001")
        self.assertEqual(c.state()["metrics"]["waiting"], 3)
        for t in c.state()["tasks"][1:]:
            self.assertEqual(t["blocked_by"], {"T001":"cancelled"})
        c.next_event()
        self.assertEqual(c.now, 35)
        self.assertEqual(c.state()["tasks"][-1]["status"], "expired")

    def test_next_dispatch(self):
        c = Console()
        c.request("math", 20, target="A02")
        c.request("math", 20, target="A02")
        c.set_mode("static")
        self.assertEqual(c.switch.snapshot()["waiting"], ["T002"])
        c.next_event()
        self.assertEqual(c.tasks["T001"]["attempts"][0]["route"]["mode"], "custom")
        self.assertEqual(c.tasks["T002"]["attempts"][0]["route"]["mode"], "static")

    def test_comparison_replays_inputs(self):
        c = Console()
        c.workflow()
        c.advance(1)
        c.offline("A02")
        c.capacity("A02", 3)
        c.recover("A02")
        c.cancel("T003")
        before = c.state(True)
        result = compare(c.logs)
        self.assertEqual(before, c.state(True))
        self.assertEqual(result, compare(c.logs))
        self.assertEqual([r["mode"] for r in result["rows"]], list(MODES))
        c.advance(35)
        for key in ("cost","completion_rate","mean_delay","cost_per_success","success"):
            self.assertEqual(result["rows"][-1][key], c.state()["metrics"][key])

    def test_zero_success(self):
        c = Console()
        with self.assertRaises(ValueError):
            compare(c.logs)
        c.request("missing", 10)
        for r in compare(c.logs)["rows"]:
            self.assertIsNone(r["mean_delay"])
            self.assertIsNone(r["cost_per_success"])
            self.assertEqual(r["completion_rate"], 0)
