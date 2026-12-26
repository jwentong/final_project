# -*- coding: utf-8 -*-
"""student_tests：AgentSwitch 的 6 个自拟单元测试。

运行（在 final_project 目录下）：
    python -m unittest discover -s student_tests -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from student import Switch


def A(**kw):
    d = dict(id="A", skills=["math"], capacity=1, delay=2, cost=3)
    d.update(kw)
    return d


def B(**kw):
    d = dict(id="B", skills=["math"], capacity=1, delay=3, cost=5)
    d.update(kw)
    return d


def req(tid="x", skill="math", deadline=10, deps=None, target=None, time=0, mode="static"):
    return {"type": "request", "time": time, "mode": mode,
            "task": {"id": tid, "skill": skill, "deadline": deadline,
                     "deps": deps or [], "target": target}}


def reg(agent, time=0, mode="static"):
    return {"type": "register", "time": time, "mode": mode, "agent": agent}


def off(node, time=1, mode="static"):
    return {"type": "offline", "time": time, "mode": mode, "id": node}


def done(tid, agent, time=2, mode="static"):
    return {"type": "done", "time": time, "mode": mode, "id": tid, "agent": agent}


def tick(time, mode="static", id=None):
    e = {"type": "tick", "time": time, "mode": mode}
    if id is not None:
        e["id"] = id
    return e


class SwitchTest(unittest.TestCase):

    def test_01_normal_delivery_once(self):
        """一次请求→start→done→result 交付一次；重复回执无动作。"""
        s = Switch()
        self.assertEqual(s.step(reg(A())), [])
        self.assertEqual(s.step(req("x", deadline=10)), [["start", "x", "A"]])
        self.assertEqual(s.snapshot()["active"], {"x": "A"})
        self.assertEqual(s.step(done("x", "A", 2)), [["result", "x"]])
        self.assertEqual(s.step(done("x", "A", 3)), [])   # 已结束：忽略
        self.assertEqual(s.snapshot(),
                         {"online": ["A"], "waiting": [], "active": {}})

    def test_02_offline_redispatch_and_stale_receipt(self):
        """执行节点下线：任务改派；旧节点的迟到回执被忽略。"""
        s = Switch()
        s.step(reg(A())); s.step(reg(B()))
        self.assertEqual(s.step(req("x", deadline=20)), [["start", "x", "A"]])
        self.assertEqual(s.step(off("A", 1)), [["start", "x", "B"]])
        self.assertEqual(s.snapshot()["active"], {"x": "B"})
        self.assertEqual(s.step(done("x", "A", 2)), [])   # 旧回执：忽略
        self.assertEqual(s.step(done("x", "B", 3)), [["result", "x"]])
        self.assertEqual(s.snapshot()["active"], {})

    def test_03_cancel_running_and_waiting(self):
        """取消运行中的任务释放并发位，随后调度等待任务；取消等待任务。"""
        s = Switch()
        s.step(reg(A(), 0))
        self.assertEqual(s.step(req("x", deadline=20)), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", deadline=20)), [])   # 满载，排队
        self.assertEqual(s.step(req("z", deadline=20)), [])
        self.assertEqual(s.snapshot()["waiting"], ["y", "z"])
        self.assertEqual(s.step({"type": "cancel", "time": 1, "mode": "static", "id": "y"}),
                         [["cancelled", "y"]])
        self.assertEqual(s.snapshot()["waiting"], ["z"])
        # 取消运行中的 x → 释放容量并调度 z
        self.assertEqual(s.step({"type": "cancel", "time": 1, "mode": "static", "id": "x"}),
                         [["cancelled", "x"], ["start", "z", "A"]])
        self.assertEqual(s.step(done("x", "A", 2)), [])
        self.assertNotIn("x", s.snapshot()["active"])

    def test_04_tick_expires_and_schedules(self):
        """tick 到期先返回 expire，再调度已就绪的等待任务。"""
        s = Switch()
        s.step(reg(A(), 0))
        self.assertEqual(s.step(req("x", deadline=1)), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", deadline=20)), [])   # 排队
        self.assertEqual(s.step(tick(1, id="x")), [["expire", "x"], ["start", "y", "A"]])

    def test_05_dependency_join(self):
        """前驱未完成时等待；完成时先 result 再 start 已就绪任务。"""
        s = Switch()
        s.step(reg(A(), 0)); s.step(reg(B(), 0))
        self.assertEqual(s.step(req("x", deadline=20)), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", deps=["x"], deadline=20)), [])
        self.assertEqual(s.step(done("x", "A", 2)), [["result", "x"], ["start", "y", "A"]])
        self.assertEqual(s.step(done("y", "A", 4)), [["result", "y"]])

    def test_06_custom_skips_infeasible_start(self):
        """custom 策略：预计无法在截止前完成的节点不派发（留给 tick 过期）。"""
        s = Switch()
        s.step(reg(A(delay=10), 0))
        r = s.step(req("x", deadline=5, time=0, mode="custom"))
        self.assertEqual(r, [])
        self.assertEqual(s.snapshot()["waiting"], ["x"])
        self.assertEqual(s.step(tick(5, mode="custom", id="x")), [["expire", "x"]])

    def test_07_discover_sorted_and_includes_busy(self):
        s = Switch()
        s.step(reg(B())); s.step(reg(A()))
        self.assertEqual(s.step({"type": "discover", "time": 0, "mode": "static",
                                 "skill": "math", "target": None}),
                         [["found", ["A", "B"]]])
        s.step(req("x", deadline=20))          # A 忙
        self.assertEqual(s.step({"type": "discover", "time": 0, "mode": "static",
                                 "skill": "math", "target": None}),
                         [["found", ["A", "B"]]])
        self.assertEqual(s.step({"type": "discover", "time": 0, "mode": "static",
                                 "skill": "math", "target": "B"}),
                         [["found", ["B"]]])

    def test_08_duplicate_request_ignored(self):
        s = Switch()
        s.step(reg(A()))
        self.assertEqual(s.step(req("x", deadline=20)), [["start", "x", "A"]])
        self.assertEqual(s.step(req("x", deadline=20)), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
