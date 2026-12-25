"""AgentSwitch 自拟测试。

从项目根目录运行：
    py -3.12 -B -m unittest discover -s student_tests -v
"""

import unittest

from student import Switch


def agent(name, skills=None, capacity=1, delay=2, cost=2):
    return {
        "id": name,
        "skills": skills if skills is not None else ["math"],
        "capacity": capacity,
        "delay": delay,
        "cost": cost,
    }


def task(name, skill="math", deadline=20, deps=None, target=None):
    return {
        "id": name,
        "skill": skill,
        "deadline": deadline,
        "deps": deps or [],
        "target": target,
    }


def event(kind, time=0, mode="custom", **fields):
    return {"type": kind, "time": time, "mode": mode, **fields}


class SwitchTests(unittest.TestCase):
    def test_basic_exchange_and_duplicate_receipt(self):
        switch = Switch()
        self.assertEqual(switch.step(event("register", agent=agent("A"))), [])
        self.assertEqual(switch.step(event("register", agent=agent("B"))), [])
        self.assertEqual(
            switch.step(event("discover", skill="math")),
            [["found", ["A", "B"]]],
        )
        before = switch.snapshot()
        self.assertEqual(
            before,
            {"online": ["A", "B"], "waiting": [], "active": {}},
        )
        self.assertEqual(
            switch.step(
                event(
                    "request",
                    task=task("T1", deadline=20, target="A"),
                )
            ),
            [["start", "T1", "A"]],
        )
        self.assertEqual(switch.snapshot()["active"], {"T1": "A"})
        self.assertEqual(
            switch.step(event("done", time=2, id="T1", agent="A")),
            [["result", "T1"]],
        )
        # 同一任务的第二个回执必须被忽略。
        self.assertEqual(
            switch.step(event("done", time=3, id="T1", agent="A")),
            [],
        )
        after = switch.snapshot()
        self.assertEqual(
            after,
            {"online": ["A", "B"], "waiting": [], "active": {}},
        )
        self.assertEqual(after["active"], {})

    def test_capacity_queue_release_and_cancel(self):
        switch = Switch()
        switch.step(event("register", agent=agent("A", capacity=1)))
        self.assertEqual(
            switch.step(event("request", task=task("x"))),
            [["start", "x", "A"]],
        )
        self.assertEqual(
            switch.step(event("request", task=task("y"))),
            [],
        )
        self.assertEqual(
            switch.snapshot(),
            {"online": ["A"], "waiting": ["y"], "active": {"x": "A"}},
        )
        self.assertEqual(
            switch.step(event("done", time=2, id="x", agent="A")),
            [["result", "x"], ["start", "y", "A"]],
        )
        self.assertEqual(
            switch.step(event("cancel", time=3, id="y")),
            [["cancelled", "y"]],
        )
        self.assertEqual(
            switch.snapshot(),
            {"online": ["A"], "waiting": [], "active": {}},
        )

    def test_offline_reroute_and_stale_receipt_ignored(self):
        switch = Switch()
        switch.step(event("register", agent=agent("A")))
        switch.step(event("register", agent=agent("B")))
        self.assertEqual(
            switch.step(event("request", task=task("x"))),
            [["start", "x", "A"]],
        )
        self.assertEqual(
            switch.step(event("offline", time=1, id="A")),
            [["start", "x", "B"]],
        )
        self.assertEqual(
            switch.step(event("done", time=2, id="x", agent="A")),
            [],
        )
        self.assertEqual(
            switch.step(event("done", time=3, id="x", agent="B")),
            [["result", "x"]],
        )
        self.assertEqual(
            switch.snapshot(),
            {"online": ["B"], "waiting": [], "active": {}},
        )
        self.assertEqual(
            switch.step(event("discover", skill="math")),
            [["found", ["B"]]],
        )

    def test_parallel_dependencies_join_after_both_complete(self):
        switch = Switch()
        switch.step(event("register", mode="static", agent=agent("A")))
        switch.step(event("register", mode="static", agent=agent("B")))
        self.assertEqual(
            switch.step(
                event("request", mode="static", task=task("x"))
            ),
            [["start", "x", "A"]],
        )
        self.assertEqual(
            switch.step(
                event("request", mode="static", task=task("y"))
            ),
            [["start", "y", "B"]],
        )
        self.assertEqual(
            switch.step(
                event(
                    "request",
                    mode="static",
                    task=task("z", deps=["x", "y"]),
                )
            ),
            [],
        )
        self.assertEqual(switch.snapshot()["waiting"], ["z"])
        self.assertEqual(
            switch.step(
                event("done", time=2, mode="static", id="x", agent="A")
            ),
            [["result", "x"]],
        )
        self.assertEqual(switch.snapshot()["waiting"], ["z"])
        self.assertEqual(
            switch.step(
                event("done", time=3, mode="static", id="y", agent="B")
            ),
            [["result", "y"], ["start", "z", "A"]],
        )
        self.assertEqual(
            switch.snapshot(),
            {"online": ["A", "B"], "waiting": [], "active": {"z": "A"}},
        )

    def test_deadline_duplicate_request_and_late_receipt(self):
        switch = Switch()
        switch.step(event("register", agent=agent("A")))
        self.assertEqual(
            switch.step(
                event("request", mode="static", task=task("x", deadline=1))
            ),
            [["start", "x", "A"]],
        )
        self.assertEqual(
            switch.step(event("tick", time=1, mode="static")),
            [["expire", "x"]],
        )
        self.assertEqual(
            switch.step(
                event("done", time=2, mode="static", id="x", agent="A")
            ),
            [],
        )
        self.assertEqual(
            switch.step(
                event(
                    "request",
                    time=2,
                    mode="static",
                    task=task("x", deadline=5),
                )
            ),
            [],
        )
        self.assertEqual(
            switch.snapshot(),
            {"online": ["A"], "waiting": [], "active": {}},
        )

    def test_register_preserves_busy_and_queries_include_busy(self):
        switch = Switch()
        switch.step(event("register", agent=agent("A", capacity=1)))
        self.assertEqual(
            switch.step(event("request", task=task("x"))),
            [["start", "x", "A"]],
        )
        # 重复注册不得释放 x 的占用。
        self.assertEqual(
            switch.step(
                event(
                    "register",
                    time=1,
                    agent=agent("A", capacity=1),
                )
            ),
            [],
        )
        self.assertEqual(
            switch.step(event("discover", time=1, skill="math")),
            [["found", ["A"]]],
        )
        self.assertEqual(
            switch.step(event("request", time=1, task=task("y"))),
            [],
        )
        self.assertEqual(switch.snapshot()["waiting"], ["y"])
        # 容量增大后，新增的并发位应调度等待任务。
        self.assertEqual(
            switch.step(
                event(
                    "register",
                    time=2,
                    agent=agent("A", capacity=2),
                )
            ),
            [["start", "y", "A"]],
        )
        self.assertEqual(
            switch.snapshot(),
            {
                "online": ["A"],
                "waiting": [],
                "active": {"x": "A", "y": "A"},
            },
        )


if __name__ == "__main__":
    unittest.main()
