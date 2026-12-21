"""前驱失败后，后继任务永远等不到条件，应当沿依赖关系逐个拒绝。"""
import unittest

from student_tests.helpers import agent, event, register, request, run, task

CHAIN = [
    register(agent("A", delay=5)),
    request(task("root", deadline=30), 0),
    request(task("left", deadline=40, deps=["root"]), 0),
    request(task("join", deadline=50, deps=["left"]), 0),
]


class Dependency(unittest.TestCase):
    def test_cancelled_root_rejects_all_descendants(self):
        switch, out = run(CHAIN + [event("cancel", 1, id="root")])
        self.assertEqual(out[-1], [["cancelled", "root"], ["reject", "left"], ["reject", "join"]])
        self.assertEqual(switch.snapshot(), {"online": ["A"], "waiting": [], "active": {}})

    def test_request_after_failed_predecessor_is_rejected(self):
        _, out = run(CHAIN + [
            event("cancel", 1, id="root"),
            request(task("late", deadline=60, deps=["root"]), 2),
        ])
        self.assertEqual(out[-1], [["reject", "late"]])

    def test_terminal_actions_come_before_new_dispatch(self):
        """取消占着唯一并发位的任务，释放后排队的任务马上派发。"""
        _, out = run([
            register(agent("A", delay=5)),
            request(task("root"), 0),
            request(task("child", deps=["root"]), 0),
            request(task("other"), 0),
            event("cancel", 1, id="root"),
        ])
        self.assertEqual(out[-1], [["cancelled", "root"], ["reject", "child"], ["start", "other", "A"]])


if __name__ == "__main__":
    unittest.main()
