import unittest

from frontend.console import OperatorConsole


class OperatorConsoleTests(unittest.TestCase):
    def test_old_same_node_receipt_cannot_complete_retried_task(self):
        console = OperatorConsole(mode="static")
        console.handle(
            {
                "type": "register",
                "agent": {
                    "id": "A",
                    "skills": ["math"],
                    "capacity": 1,
                    "delay": 2,
                    "cost": 3,
                },
            }
        )
        console.handle(
            {
                "type": "request",
                "task": {
                    "id": "task",
                    "skill": "math",
                    "deadline": 10,
                    "deps": [],
                    "target": None,
                },
            }
        )
        console.handle({"type": "offline", "id": "A"})
        console.handle(
            {
                "type": "register",
                "agent": {
                    "id": "A",
                    "skills": ["math"],
                    "capacity": 1,
                    "delay": 2,
                    "cost": 3,
                },
            }
        )

        self.assertEqual(console.advance(2), 1)
        self.assertEqual(console.switch.snapshot()["active"], {})
        self.assertEqual(console.history[-1]["actions"], [["result", "task"]])


if __name__ == "__main__":
    unittest.main()
