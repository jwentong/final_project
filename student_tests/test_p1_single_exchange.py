"""自拟测试：单次交换、目标节点和会话归属，不依赖公开测试样例。"""

import unittest

from student import Switch


def send(sw, kind, time=0, mode="static", **fields):
    return sw.step({"type": kind, "time": time, "mode": mode, **fields})


def node(node_id, skills, capacity=1, delay=3, cost=5):
    return {"id": node_id, "skills": skills, "capacity": capacity,
            "delay": delay, "cost": cost}


def job(task_id, skill, deadline=30, target=None, deps=()):
    return {"id": task_id, "skill": skill, "deadline": deadline,
            "target": target, "deps": list(deps)}


class SingleExchangeTest(unittest.TestCase):
    def test_targeted_exchange_and_result_ownership(self):
        sw = Switch()
        self.assertEqual(send(sw, "register", agent=node("west", ["calc"])), [])
        self.assertEqual(send(sw, "register", agent=node("east", ["calc", "text"])), [])
        self.assertEqual(send(sw, "discover", skill="calc", target=None),
                         [["found", ["east", "west"]]])
        self.assertEqual(send(sw, "discover", skill="calc", target="west"),
                         [["found", ["west"]]])
        self.assertEqual(send(sw, "request", 1, task=job("work-11", "calc", target="west")),
                         [["start", "work-11", "west"]])
        self.assertEqual(sw.snapshot(), {"online": ["east", "west"], "waiting": [],
                                         "active": {"work-11": "west"}})
        self.assertEqual(send(sw, "discover", 1, skill="calc", target=None),
                         [["found", ["east", "west"]]])
        self.assertEqual(send(sw, "done", 2, id="work-11", agent="east"), [])
        self.assertEqual(sw.snapshot()["active"], {"work-11": "west"})
        self.assertEqual(send(sw, "done", 4, id="work-11", agent="west"),
                         [["result", "work-11"]])
        self.assertEqual(send(sw, "done", 5, id="work-11", agent="west"), [])
        self.assertEqual(sw.snapshot()["active"], {})
        self.assertEqual(send(sw, "request", 6, task=job("work-11", "calc")), [])

    def test_update_preserves_existing_occupancy(self):
        sw = Switch()
        send(sw, "register", agent=node("one", ["calc"]))
        self.assertEqual(send(sw, "request", 1, task=job("p", "calc")),
                         [["start", "p", "one"]])
        self.assertEqual(send(sw, "register", 2, agent=node("one", ["code"])), [])
        self.assertEqual(send(sw, "discover", 2, skill="calc", target=None), [["found", []]])
        self.assertEqual(send(sw, "request", 3, task=job("q", "code")), [])
        self.assertEqual(sw.snapshot(), {"online": ["one"], "waiting": ["q"],
                                         "active": {"p": "one"}})


if __name__ == "__main__":
    unittest.main()
