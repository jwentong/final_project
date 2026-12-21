"""节点下线又恢复后，同一任务可能再次派回同一节点。

这时上一次执行的旧回执，任务编号和节点编号都对得上，只有时间不对。
"""
import unittest

from student_tests.helpers import agent, event, register, request, run, task


class StaleReceipt(unittest.TestCase):
    def test_old_receipt_from_same_node_is_ignored(self):
        a = agent("A", delay=5)
        switch, out = run([
            register(a),
            request(task("T1", deadline=20), 0),   # 第一次派给 A，应在第 5 秒完成
            event("offline", 2, id="A"),           # 只有 A 一个节点，T1 回到队列
            register(a, 3),                        # A 恢复，第二次派给 A，应在第 8 秒完成
            event("done", 5, id="T1", agent="A"),  # 第一次执行的旧回执
        ])
        self.assertEqual(out[1:4], [[["start", "T1", "A"]], [], [["start", "T1", "A"]]])
        self.assertEqual(out[4], [], "旧回执不能当成第二次执行的结果")
        self.assertEqual(switch.snapshot()["active"], {"T1": "A"})
        self.assertEqual(switch.step(event("done", 8, id="T1", agent="A", mode="static")),
                         [["result", "T1"]])

    def test_receipt_at_deadline_is_not_delivered(self):
        switch, out = run([
            register(agent("A", delay=5)),
            request(task("T1", deadline=5), 0),
            event("done", 5, id="T1", agent="A"),
        ])
        self.assertEqual(out[2], [["expire", "T1"]], "必须在截止时刻之前交付")
        self.assertEqual(switch.snapshot()["active"], {})


if __name__ == "__main__":
    unittest.main()
