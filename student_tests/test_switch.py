import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from channel import Channel  # noqa: E402
from public_cases import agent, event, register, request, task  # noqa: E402


class SwitchTest(unittest.TestCase):
    def setUp(self):
        self.ch = Channel()

    def tearDown(self):
        self.ch.close()

    def reset(self):
        self.ch({"type": "reset"})

    def test_timeout_releases_capacity(self):
        self.reset()
        self.assertEqual(self.ch(register(agent("A"))), [])
        self.assertEqual(self.ch(request(task("x", deadline=2))), [["start", "x", "A"]])
        self.assertEqual(self.ch(event("tick", 2, id="x")), [["expire", "x"]])
        self.assertEqual(self.ch(event("snapshot", 2)),
                         {"online": ["A"], "waiting": [], "active": {}})

    def test_cancel_waiting_task(self):
        self.reset()
        self.ch(register(agent("A")))
        self.assertEqual(self.ch(request(task("x"))), [["start", "x", "A"]])
        self.assertEqual(self.ch(request(task("y"))), [])
        self.assertEqual(self.ch(event("cancel", 1, id="y")), [["cancelled", "y"]])
        self.assertEqual(self.ch(event("snapshot", 1)),
                         {"online": ["A"], "waiting": [], "active": {"x": "A"}})

    def test_recover_reschedules_waiting(self):
        self.reset()
        self.ch(register(agent("A")))
        self.assertEqual(self.ch(request(task("x"))), [["start", "x", "A"]])
        self.assertEqual(self.ch(event("offline", 1, id="A")), [])
        self.assertEqual(self.ch(event("snapshot", 1)),
                         {"online": [], "waiting": ["x"], "active": {}})
        self.assertEqual(self.ch(register(agent("A"), 2)), [["start", "x", "A"]])


if __name__ == "__main__":
    unittest.main()
