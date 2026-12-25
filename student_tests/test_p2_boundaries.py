"""自拟边界用例：队列唤醒、资源归还、依赖、时限及故障改路。"""

import unittest

from student import Switch
from student_tests.test_p1_single_exchange import send, job, node


class BoundaryTest(unittest.TestCase):
    def test_cancel_releases_and_skips_blocked_predecessor(self):
        sw = Switch()
        send(sw, "register", agent=node("relay", ["transcode"]))
        self.assertEqual(send(sw, "request", 1, task=job("running", "transcode")),
                         [["start", "running", "relay"]])
        self.assertEqual(send(sw, "request", 2, task=job("blocked", "transcode",
                                                        deps=["not-yet-submitted"])), [])
        self.assertEqual(send(sw, "request", 3, task=job("ready", "transcode")), [])
        self.assertEqual(send(sw, "cancel", 4, id="running"),
                         [["cancelled", "running"], ["start", "ready", "relay"]])
        self.assertEqual(sw.snapshot()["waiting"], ["blocked"])
        self.assertEqual(send(sw, "done", 5, id="running", agent="relay"), [])
        self.assertEqual(send(sw, "done", 7, id="ready", agent="relay"),
                         [["result", "ready"]])
        self.assertEqual(send(sw, "cancel", 8, id="blocked"), [["cancelled", "blocked"]])
        self.assertEqual(sw.snapshot(), {"online": ["relay"], "waiting": [], "active": {}})

    def test_deadline_priority_expire_all_and_redispatch(self):
        sw = Switch()
        send(sw, "register", agent=node("n", ["vision"], delay=5))
        self.assertEqual(send(sw, "request", 1, task=job("first", "vision", deadline=6)),
                         [["start", "first", "n"]])
        send(sw, "request", 2, task=job("also-expired", "vision", deadline=6))
        send(sw, "request", 3, task=job("newer", "vision", deadline=20))
        # 不额外发 tick，直接在 deadline 输入 done，验证到期优先。
        self.assertEqual(send(sw, "done", 6, id="first", agent="n"),
                         [["expire", "first"], ["expire", "also-expired"],
                          ["start", "newer", "n"]])
        self.assertEqual(send(sw, "tick", 6, id="also-expired"), [])
        self.assertEqual(send(sw, "done", 11, id="newer", agent="n"),
                         [["result", "newer"]])
        self.assertEqual(sw.snapshot()["active"], {})

    def test_offline_waits_until_new_route_then_ignores_old_result(self):
        sw = Switch()
        send(sw, "register", agent=node("original", ["search"], delay=5))
        self.assertEqual(send(sw, "request", 1, task=job("lookup", "search")),
                         [["start", "lookup", "original"]])
        self.assertEqual(send(sw, "offline", 2, id="original"), [])
        self.assertEqual(sw.snapshot(), {"online": [], "waiting": ["lookup"], "active": {}})
        self.assertEqual(send(sw, "register", 3, agent=node("replacement", ["search"], delay=5)),
                         [["start", "lookup", "replacement"]])
        self.assertEqual(send(sw, "done", 6, id="lookup", agent="original"), [])
        self.assertEqual(sw.snapshot()["active"], {"lookup": "replacement"})
        self.assertEqual(send(sw, "done", 8, id="lookup", agent="replacement"),
                         [["result", "lookup"]])
        self.assertEqual(send(sw, "done", 9, id="lookup", agent="replacement"), [])

    def test_register_increases_capacity_and_wakes_waiter(self):
        sw = Switch()
        send(sw, "register", agent=node("shared", ["parse"]))
        send(sw, "request", 1, task=job("left", "parse"))
        send(sw, "request", 2, task=job("right", "parse"))
        self.assertEqual(send(sw, "register", 3, agent=node("shared", ["parse"], capacity=2)),
                         [["start", "right", "shared"]])
        self.assertEqual(sw.snapshot()["active"], {"left": "shared", "right": "shared"})
        self.assertEqual(sw.snapshot()["waiting"], [])

    def test_parallel_dependency_join(self):
        sw = Switch()
        send(sw, "register", agent=node("worker", ["process"], capacity=2, delay=2))
        send(sw, "request", 0, task=job("root-flow", "process"))
        send(sw, "request", 1, task=job("split-a", "process", deps=["root-flow"]))
        send(sw, "request", 1, task=job("split-b", "process", deps=["root-flow"]))
        send(sw, "request", 1, task=job("join-flow", "process", deps=["split-a", "split-b"]))
        self.assertEqual(send(sw, "done", 2, id="root-flow", agent="worker"),
                         [["result", "root-flow"], ["start", "split-a", "worker"],
                          ["start", "split-b", "worker"]])
        self.assertEqual(send(sw, "done", 4, id="split-a", agent="worker"),
                         [["result", "split-a"]])
        self.assertEqual(send(sw, "done", 4, id="split-b", agent="worker"),
                         [["result", "split-b"], ["start", "join-flow", "worker"]])
        self.assertEqual(send(sw, "done", 6, id="join-flow", agent="worker"),
                         [["result", "join-flow"]])
        self.assertEqual(sw.snapshot()["active"], {})
        self.assertEqual(sw.snapshot()["waiting"], [])


if __name__ == "__main__":
    unittest.main()
