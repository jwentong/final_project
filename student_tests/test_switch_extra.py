"""独立于公开用例的边界测试。仅使用 unittest 和项目接口。"""
import unittest

from student import Switch


def reg(name, time=0, **kw):
    """register 事件；kw 透传技能、容量、时延与成本。"""
    a = {"id": name, "skills": kw.pop("skills", ["math"]),
         "capacity": kw.pop("capacity", 1), "delay": kw.pop("delay", 2),
         "cost": kw.pop("cost", 2)}
    return {"type": "register", "time": time, "mode": "static", "agent": a}


def req(name, time=0, skill="math", deadline=20, deps=None, target=None):
    return {"type": "request", "time": time, "mode": "static",
            "task": {"id": name, "skill": skill, "deadline": deadline,
                     "deps": deps or [], "target": target}}


def ev(kind, time, **kw):
    return {"type": kind, "time": time, "mode": "static", **kw}


class ExtraBoundaryTests(unittest.TestCase):
    def test_01_cancel_running_releases_capacity_and_starts_waiter(self):
        s = Switch()
        self.assertEqual(s.step(reg("A")), [])
        self.assertEqual(s.step(req("x")), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", time=1)), [])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": ["y"], "active": {"x": "A"}})
        # 取消先返回终态，再在同一动作列表中把容量交给等待者。
        self.assertEqual(s.step(ev("cancel", 1, id="x")),
                         [["cancelled", "x"], ["start", "y", "A"]])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {"y": "A"}})
        # 被取消任务的迟到回执不能释放 y 的并发位，也不能重复交付。
        self.assertEqual(s.step(ev("done", 2, id="x", agent="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {"y": "A"}})
        self.assertEqual(s.step(ev("cancel", 2, id="x")), [])
        self.assertEqual(s.step(ev("done", 3, id="y", agent="A")), [["result", "y"]])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {}})
        self.assertEqual(s.step(ev("done", 4, id="y", agent="A")), [])

    def test_02_old_receipt_does_not_release_new_agent_for_waiting_task(self):
        s = Switch()
        s.step(reg("A"))
        s.step(reg("B"))
        self.assertEqual(s.step(req("x")), [["start", "x", "A"]])
        self.assertEqual(s.step(ev("offline", 1, id="A")), [["start", "x", "B"]])
        self.assertEqual(s.step(req("y", time=1, deadline=10)), [])
        # A 的旧回执到达时，B 的满载状态必须保持，y 不可被提前派发。
        self.assertEqual(s.step(ev("done", 2, id="x", agent="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": ["y"], "active": {"x": "B"}})
        self.assertEqual(s.step(ev("done", 3, id="x", agent="B")),
                         [["result", "x"], ["start", "y", "B"]])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": [], "active": {"y": "B"}})

    def test_03_deadline_tie_expires_first_then_frees_slot_once(self):
        s = Switch()
        s.step(reg("A", delay=5, capacity=1))
        self.assertEqual(s.step(req("x", deadline=5)), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", time=1, deadline=12)), [])
        # x 的开始时刻加时延恰等于 deadline，不可交付；超时先释放并唤醒 y。
        self.assertEqual(s.step(ev("tick", 5, id="x")),
                         [["expire", "x"], ["start", "y", "A"]])
        self.assertEqual(s.step(ev("done", 5, id="x", agent="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {"y": "A"}})
        self.assertEqual(s.step(ev("tick", 5, id="x")), [])
        self.assertEqual(s.step(ev("done", 10, id="y", agent="A")), [["result", "y"]])

    def test_04_failed_branch_never_releases_unsatisfied_join(self):
        s = Switch()
        s.step(reg("A", delay=2, capacity=1))
        s.step(reg("B", delay=2, capacity=1))
        self.assertEqual(s.step(req("x", deadline=10)), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y", deadline=2)), [["start", "y", "B"]])
        self.assertEqual(s.step(req("z", deps=["x", "y"], deadline=4)), [])
        self.assertEqual(s.snapshot(), {"online": ["A", "B"], "waiting": ["z"], "active": {"x": "A", "y": "B"}})
        self.assertEqual(s.step(ev("tick", 2, id="y")), [["expire", "y"]])
        # y 失败而 x 成功，汇合任务仍缺一个成功前驱，不能使用空出的 B。
        self.assertEqual(s.step(ev("done", 2, id="x", agent="A")), [["result", "x"]])
        self.assertEqual(s.snapshot(), {"online": ["A", "B"], "waiting": ["z"], "active": {}})
        # 在时刻 4，即使先到的是旧回执，z 也已经到期；随后同一时刻的 tick 不重复。
        self.assertEqual(s.step(ev("done", 4, id="y", agent="B")), [["expire", "z"]])
        self.assertEqual(s.step(ev("tick", 4, id="z")), [])
        self.assertEqual(s.snapshot(), {"online": ["A", "B"], "waiting": [], "active": {}})

    def test_05_failover_requeues_by_original_arrival_order(self):
        s = Switch()
        s.step(reg("A", capacity=2, delay=3))
        s.step(reg("B", capacity=1, delay=1))
        self.assertEqual(s.step(req("x")), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y")), [["start", "y", "A"]])
        # B 先被更早的短任务 w 占用，z 到达时两个节点均满载。
        self.assertEqual(s.step(req("w")), [["start", "w", "B"]])
        self.assertEqual(s.step(req("z")), [])
        self.assertEqual(s.snapshot(), {"online": ["A", "B"], "waiting": ["z"],
                                       "active": {"x": "A", "y": "A", "w": "B"}})
        # A 在 w 完成前下线，使 x、y 退回等待；此刻 B 仍被 w 占用，不产生 start。
        self.assertEqual(s.step(ev("offline", 0.5, id="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": ["x", "y", "z"],
                                       "active": {"w": "B"}})
        # A 的旧回执在 B 仍忙时到达，不得释放 B 或唤醒任何等待者。
        self.assertEqual(s.step(ev("done", 0.75, id="y", agent="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": ["x", "y", "z"],
                                       "active": {"w": "B"}})
        # B 释放一个空位：x、y 是更早到达的退回任务，应先于后来排队的 z。
        self.assertEqual(s.step(ev("done", 1, id="w", agent="B")),
                         [["result", "w"], ["start", "x", "B"]])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": ["y", "z"], "active": {"x": "B"}})
        self.assertEqual(s.step(ev("done", 2, id="x", agent="B")),
                         [["result", "x"], ["start", "y", "B"]])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": ["z"], "active": {"y": "B"}})
        self.assertEqual(s.step(ev("done", 3, id="y", agent="B")),
                         [["result", "y"], ["start", "z", "B"]])

    def test_06_reregister_keeps_running_and_new_capacity_is_usable(self):
        s = Switch()
        s.step(reg("A", capacity=1, delay=4))
        self.assertEqual(s.step(req("x")), [["start", "x", "A"]])
        self.assertEqual(s.step(req("y")), [])
        # 同一编号增加容量：x 的占用保留，新空位立刻服务等待的 y。
        self.assertEqual(s.step(reg("A", time=1, capacity=2, delay=3)),
                         [["start", "y", "A"]])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {"x": "A", "y": "A"}})
        # 再改为只支持 code；已开始的数学任务不中断，但新数学任务无匹配。
        self.assertEqual(s.step(reg("A", time=2, skills=["code"], capacity=2, delay=3)), [])
        self.assertEqual(s.snapshot(),
                         {"online": ["A"], "waiting": [], "active": {"x": "A", "y": "A"}})
        self.assertEqual(s.step(ev("discover", 2, skill="math", target=None)), [["found", []]])
        self.assertEqual(s.step(req("z", time=2)), [["reject", "z"]])
        self.assertEqual(s.step(ev("done", 4, id="x", agent="A")), [["result", "x"]])
        self.assertEqual(s.snapshot(), {"online": ["A"], "waiting": [], "active": {"y": "A"}})

    def test_07_targeted_task_waits_only_for_named_busy_node(self):
        s = Switch()
        s.step(reg("A"))
        s.step(reg("B"))
        self.assertEqual(s.step(req("x", target="A")), [["start", "x", "A"]])
        # A 忙而 B 空闲，指定 A 的 y 应等待而不是改投 B。
        self.assertEqual(s.step(req("y", time=1, target="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["A", "B"], "waiting": ["y"], "active": {"x": "A"}})
        self.assertEqual(s.step(ev("done", 2, id="x", agent="A")),
                         [["result", "x"], ["start", "y", "A"]])
        # 新到且目标不在线属于无路由，立即拒绝。
        self.assertEqual(s.step(ev("offline", 2, id="A")), [])
        self.assertEqual(s.snapshot(), {"online": ["B"], "waiting": ["y"], "active": {}})
        self.assertEqual(s.step(req("z", time=3, target="A")), [["reject", "z"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
