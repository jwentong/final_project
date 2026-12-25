"""对比同一节点组的历史占用、紧迫程度和依赖关系。"""
import unittest
from student import Switch


class Custom(unittest.TestCase):
    def setUp(self):
        self.s = Switch()
        for node in ("A","B"):
            self.send("register",0,agent=dict(id=node, skills=["math"], capacity=1,
                                            delay=2, cost=2))

    def send(self,kind,time,**body):
        return self.s.step(dict(type=kind, time=time, mode="custom", **body))

    def ask(self,k,now,deadline=60,deps=()):
        return self.send("request",now,task=dict(id=k, skill="math", target=None,
                         deps=list(deps), deadline=deadline))

    def test_history_with_equal_idle_nodes(self):
        self.assertEqual(self.ask("x",0), [["start","x","A"]])
        self.send("done",2,id="x",agent="A")
        self.assertEqual(self.ask("y",3), [["start","y","B"]])

    def test_urgent_vs_relaxed(self):
        # 对每个预算使用相同起点，避免历史负载改变第二次选择。
        for deadline, expected in [(60, "B"), (6, "A")]:
            self.s = Switch()
            for name, delay, cost in [("A", 2, 6), ("B", 5, 2)]:
                self.send("register",0,agent=dict(id=name,skills=["math"],capacity=1,
                                                  delay=delay,cost=cost))
            self.assertEqual(self.ask("x",0,deadline), [["start","x",expected]])

    def test_root_split_join(self):
        self.ask("root",0)
        self.ask("left",0,deps=["root"])
        self.ask("right",0,deps=["root"])
        self.ask("join",0,deps=["left","right"])
        actions=self.send("done",2,id="root",agent="A")
        self.assertEqual(actions,[["result","root"],["start","left","B"],["start","right","A"]])
        self.assertEqual(self.send("done",4,id="left",agent="B"),[["result","left"]])
        self.assertEqual(self.send("done",4,id="right",agent="A"),
                         [["result","right"],["start","join","B"]])
        self.assertEqual(self.send("done",6,id="join",agent="B"),[["result","join"]])
        self.assertFalse(self.s.snapshot()["active"])
