"""随机事件序列下逐步核对 docs/SPEC.md 第 5 节的约束。

教师场景里节点只有一种能力，也没有取消和指定节点，这里把它们混在一起。
"""
import heapq
import random
import unittest

from student_tests.helpers import Switch, agent, event, register, request, task

SKILLS = ["math", "code", "search"]
MODES = ["static", "random", "round_robin", "least_load", "custom"]


def random_agent(rng, name):
    return agent(name, rng.sample(SKILLS, rng.randint(1, 2)), rng.randint(1, 3),
                 rng.randint(0, 6), rng.randint(1, 9))


class RandomEvents(unittest.TestCase):
    def play(self, seed, mode):
        rng = random.Random(seed)
        switch, now = Switch(), 0
        nodes, tasks, running, state, receipts = {}, {}, {}, {}, []
        for number in range(200):
            now += rng.choice([0, 0, 1, 2])
            # 先补发时刻已到的回执，旧回执也照发
            while receipts and receipts[0][0] <= now:
                when, _, key, node, valid = heapq.heappop(receipts)
                current = running.get(key) == (node, when)
                self.apply(switch, event("done", when, id=key, agent=node), mode,
                           nodes, tasks, running, state, receipts, current)
            name = f"N{rng.randrange(5)}"
            kind = rng.choices(["register", "offline", "request", "cancel", "tick"], [3, 1, 8, 1, 2])[0]
            if kind == "register":
                e = register(random_agent(rng, name), now)
            elif kind == "offline":
                e = event("offline", now, id=name)
            elif kind == "request":
                deps = rng.sample(sorted(tasks), min(len(tasks), rng.choice([0, 0, 1, 2])))
                e = request(task(f"T{number}", rng.choice(SKILLS), now + rng.randint(1, 25), deps,
                                 rng.choice([None, None, None, name])), now)
            elif kind == "cancel":
                e = event("cancel", now, id=rng.choice(sorted(tasks) or ["none"]))
            else:
                e = event("tick", now)
            self.apply(switch, e, mode, nodes, tasks, running, state, receipts, False)

    def apply(self, switch, e, mode, nodes, tasks, running, state, receipts, valid_receipt):
        now, kind = e["time"], e["type"]
        if kind == "register":
            nodes[e["agent"]["id"]] = e["agent"]
        elif kind == "offline":
            nodes.pop(e["id"], None)
            for key in [k for k, (node, _) in running.items() if node == e["id"]]:
                del running[key]
        elif kind == "request":
            tasks[e["task"]["id"]] = e["task"]
        started = False
        for op, key, *rest in switch.step(dict(e, mode=mode)):
            self.assertNotIn(key, state, "进入终态后不能再有动作")
            if op == "start":
                started = True
                node, t = nodes[rest[0]], tasks[key]
                self.assertNotIn(key, running)
                self.assertIn(t["skill"], node["skills"])
                self.assertIn(t["target"], (None, node["id"]))
                self.assertLess(now, t["deadline"])
                self.assertTrue(all(state.get(d) == "result" for d in t["deps"]))
                load = sum(1 for n, _ in running.values() if n == node["id"])
                self.assertLess(load, node["capacity"])
                running[key] = (node["id"], now + node["delay"])
                heapq.heappush(receipts, (now + node["delay"], len(receipts), key, node["id"], True))
                continue
            self.assertFalse(started, "终态动作要排在派发之前")
            if op == "result":
                self.assertTrue(valid_receipt and key == e["id"])
                self.assertLess(now, tasks[key]["deadline"])
            elif op == "expire":
                self.assertGreaterEqual(now, tasks[key]["deadline"])
            elif op == "reject":
                self.assertNotIn(key, running)
            else:
                self.assertEqual((op, key, kind), ("cancelled", e["id"], "cancel"))
            state[key] = op
            running.pop(key, None)
        snap = switch.snapshot()
        self.assertEqual(snap["online"], sorted(nodes))
        self.assertEqual(snap["active"], {k: n for k, (n, _) in running.items()})
        self.assertEqual(set(snap["waiting"]), set(tasks) - set(state) - set(running))

    def test_constraints_hold_at_every_step(self):
        for mode in MODES:
            for seed in range(60):
                with self.subTest(mode=mode, seed=seed):
                    self.play(seed, mode)


if __name__ == "__main__":
    unittest.main()
