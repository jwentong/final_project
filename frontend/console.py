"""交互式单步仿真。只有 Switch.step() 决定选路和终态。"""
import argparse
import heapq
import json
from collections import Counter
from itertools import count
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from student import Switch


RULES = {
    "custom": "能按时完成才派发，综合余时、时延、费用、占用率、近期负载和同能力需求",
    "static": "在可用节点中取最小 ID",
    "random": "在可用节点中随机选取，种子 42",
    "round_robin": "按成功派发次数轮询可用节点",
    "least_load": "按占用比例、ID 依次择小",
}
OUTCOMES = {"result": "已交付", "expire": "已过期", "reject": "已拒绝", "cancelled": "已取消"}


def compact(values):
    return "、".join(values) or "无"


class Console:
    def __init__(self, mode="custom", output=print):
        self.switch = Switch()
        self.mode = mode
        self.write = output
        self.time = self.cost = 0
        self.nodes = {}
        self.tasks = {}
        self.outcomes = {}
        self.paths = {}
        self.log = []
        self.timers = []
        self.order = count()
        self.attempts = {}
        self.register("A", ["math"], 1, 4, 2)
        self.register("B", ["math"], 1, 4, 5)

    def schedule(self, when, kind, **fields):
        ticket = next(self.order)
        # 先到期、后回执，同类事件按加入时的序号排序。
        heapq.heappush(self.timers, (when, int(kind == "done"), ticket, kind, fields))
        return ticket

    def advance(self, seconds):
        end = self.time + seconds
        while self.timers and self.timers[0][0] <= end:
            self.time, _, ticket, kind, fields = heapq.heappop(self.timers)
            key = fields["id"]
            if kind == "tick" and key in self.outcomes:
                continue
            if (kind == "done" and self.attempts.get(key) != ticket
                    and self.switch.snapshot()["active"].get(key) == fields["agent"]):
                # 同 ID 恢复后两次回执的协议字段完全相同，仿真侧按派发轮次去重。
                self.write(f"  {self.time:>3}s  {key} 在 {fields['agent']} 的前次回执已失效，计时器丢弃")
                continue
            self.send(kind, **fields)
        self.time = end

    def register(self, key, skills, capacity, delay, cost):
        node = dict(id=key, skills=skills, capacity=capacity, delay=delay, cost=cost)
        self.nodes[key] = node
        self.send("register", agent=node)

    def request(self, skill="math", target=None, budget=12, deps=None):
        key = f"T{len(self.tasks) + 1}"
        task = dict(id=key, skill=skill, deadline=self.time + budget, target=target, deps=deps or [])
        self.tasks[key] = task
        self.paths[key] = []
        self.schedule(task["deadline"], "tick", id=key)
        self.send("request", task=task)
        return key

    def send(self, kind, **fields):
        event = dict(type=kind, time=self.time, mode=self.mode, **fields)
        before = self.switch.snapshot()
        actions = self.switch.step(event)
        after = self.switch.snapshot()
        self.log.append(dict(event=event, actions=actions, snapshot=after))
        detail = json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
        self.write(f"  {self.time:>3}s  {kind} {detail}")
        if not actions:
            self.write("        []  回执无效，未交付" if kind == "done" else "        []")
        busy = Counter(before["active"].values())
        if kind == "offline":
            busy[fields["id"]] = 0
        for action in actions:
            op, key, *args = action
            self.write("        " + json.dumps(action, ensure_ascii=False))
            if op == "found":
                self.write("        在线匹配（含忙节点）  " + compact(key))
            elif op == "start":
                node = self.nodes[args[0]]
                task = self.tasks[key]
                candidates = []
                for name in after["online"]:
                    n = self.nodes[name]
                    if task["target"] in (None, name) and task["skill"] in n["skills"]:
                        candidates.append(f"{name} {busy[name]}/{n['capacity']} "
                                          f"{n['delay']}s 费用{n['cost']}")
                self.write(f"        匹配  {compact(candidates)}    余时 {task['deadline']-self.time}s")
                self.paths[key].append(node["id"])
                busy[node["id"]] += 1
                self.cost += node["cost"]
                self.attempts[key] = self.schedule(
                    self.time + node["delay"], "done", id=key, agent=node["id"])
                self.write(f"        {key} 路径  {' → '.join(self.paths[key])}   费用 +{node['cost']}")
            elif op in OUTCOMES:
                if key in before["active"]:
                    busy[before["active"][key]] -= 1
                self.outcomes[key] = op
        return actions

    def display(self):
        snapshot = self.switch.snapshot()
        active = snapshot["active"]
        delivered = list(self.outcomes.values()).count("result")
        self.write(f"\nAgentSwitch    仿真 {self.time}s    {self.mode}\n选路  {RULES[self.mode]}")
        self.write("请求方 <-> 交换机 <-> 服务节点           已用/容量   执行时延   派发费用")
        for index, (name, node) in enumerate(sorted(self.nodes.items()), 1):
            branch = "└─" if index == len(self.nodes) else "├─"
            online = name in snapshot["online"]
            status = "在线" if online else "离线"
            using = [key for key, owner in active.items() if owner == name]
            self.write(f"              {branch} {name}  {status}  {','.join(node['skills']):<13} "
                       f" {len(using)}/{node['capacity']}         {node['delay']}s        {node['cost']}")
        self.write("执行  " + compact(f"{key} → {name}" for key, name in active.items()))
        self.write("等待  " + compact(snapshot["waiting"]))
        for key in snapshot["waiting"]:
            t = self.tasks[key]
            unmet = [d for d in t["deps"] if self.outcomes.get(d) != "result"]
            matches = [self.nodes[n] for n in snapshot["online"]
                       if t["target"] in (None, n) and t["skill"] in self.nodes[n]["skills"]]
            if unmet:
                reason = "等待前驱 " + compact(unmet)
            elif not matches:
                reason = "等待节点恢复"
            elif self.mode == "custom" and all(self.time + n["delay"] >= t["deadline"] for n in matches):
                reason = "在线节点都赶不上截止时间"
            else:
                reason = "等待合适的空位"
            self.write(f"      {key}  {t['skill']}  目标 {t['target'] or '不限'}  截止 {t['deadline']}s  {reason}")
        recent = list(self.outcomes.items())[-5:]
        self.write("最近  " + compact(f"{key} {OUTCOMES[op]}" for key, op in recent))
        average = f"{self.cost / delivered:.2f}" if delivered else "暂无"
        self.write(f"交付  {delivered}/{len(self.tasks)}    总费用 {self.cost}    每次成功费用 {average}\n")


def replay(output=print):
    app = Console("static", output)
    app.send("discover", skill="math", target=None)
    app.display()
    app.advance(1)
    app.request(budget=9)
    app.display()
    app.advance(2)
    app.send("offline", id="A")
    app.display()
    app.advance(2)
    app.display()
    app.advance(2)
    app.display()
    return app


def ask(prompt, default=""):
    return input(f"{prompt} [{default or '留空'}]  ").strip() or default


def number(prompt, default, minimum=1):
    while True:
        value = ask(prompt, str(default))
        if value.isdecimal() and len(value) <= 6 and int(value) >= minimum:
            return int(value)
        print(f"请输入 {minimum} 到 999999 之间的整数。")


def words(text):
    return text.replace("，", " ").replace(",", " ").split()


def interactive(mode):
    app = Console(mode)
    while True:
        app.display()
        print("1 发请求    2 推进时间    3 节点下线    4 上线或改配置    5 发现服务")
        print("6 取消任务  7 完整记录    8 下一事件    9 查看独立演示    0 退出")
        cmd = ask("选择", "1")
        if cmd == "0":
            return
        if cmd in ("1", "5"):
            skill = ask("能力", "math")
            target = ask("指定节点，留空自动选路") or None
            if cmd == "5":
                app.send("discover", skill=skill, target=target)
            else:
                budget = number("允许耗时（秒）", 12)
                deps = words(ask("前驱任务，多个用逗号分隔"))
                app.request(skill, target, budget, deps)
        elif cmd == "2":
            app.advance(number("向前推进几秒", 1))
        elif cmd == "3":
            online = app.switch.snapshot()["online"]
            if not online:
                print("当前没有在线节点。")
                continue
            name = ask("下线节点", online[0])
            if name in online:
                app.send("offline", id=name)
            else:
                print("该节点当前未上线。")
        elif cmd == "4":
            name = ask("节点 ID", "A")
            old = app.nodes.get(name, dict(skills=["math"], capacity=1, delay=4, cost=2))
            skills = words(ask("能力，多个用逗号分隔", ",".join(old["skills"])))
            if not skills:
                print("至少需要一个能力。")
                continue
            app.register(name, skills, number("并发容量", old["capacity"]),
                         number("时延（秒）", old["delay"]), number("派发费用", old["cost"], 0))
        elif cmd == "6":
            pending = [key for key in app.tasks if key not in app.outcomes]
            if pending:
                app.send("cancel", id=ask("要取消的任务", pending[0]))
            else:
                print("没有未结束的任务。")
        elif cmd == "7":
            for record in app.log:
                print(json.dumps(record, ensure_ascii=False))
        elif cmd == "8":
            while app.timers and app.timers[0][3] == "tick" and app.timers[0][4]["id"] in app.outcomes:
                heapq.heappop(app.timers)
            if app.timers:
                app.advance(app.timers[0][0] - app.time)
            else:
                print("无待处理事件。")
        elif cmd == "9":
            replay()
            print("回放结束，已回到原会话。")
        else:
            print("请输入菜单里的数字。")


def self_test():
    import unittest

    class ConsoleTests(unittest.TestCase):
        def test_failover(self):
            app = replay(lambda text: None)
            trace = [(r["event"]["time"], r["actions"]) for r in app.log[3:]]
            self.assertEqual(trace, [(1, [["start", "T1", "A"]]), (3, [["start", "T1", "B"]]),
                                     (5, []), (7, [["result", "T1"]])])
            self.assertEqual(app.log[-2]["snapshot"]["active"], {"T1": "B"})
            self.assertEqual(app.switch.snapshot(), dict(active={}, waiting=[], online=["B"]))
            self.assertEqual(app.cost, 7)

        def test_queue_and_cancel(self):
            for mode in RULES:
                with self.subTest(mode=mode):
                    app = Console(mode, lambda text: None)
                    app.request(target="A")
                    app.request(target="A")
                    self.assertEqual(app.switch.snapshot()["waiting"], ["T2"])
                    self.assertEqual(app.send("discover", skill="math", target=None), [["found", ["A", "B"]]])
                    self.assertEqual(app.send("cancel", id="T1"), [["cancelled", "T1"], ["start", "T2", "A"]])
                    app.advance(5)
                    self.assertEqual(app.outcomes, {"T1": "cancelled", "T2": "result"})
                    self.assertEqual(app.cost, 4)

        def test_deadline(self):
            app = Console("static", lambda text: None)
            app.request(budget=4)
            app.advance(4)
            self.assertEqual(app.outcomes, {"T1": "expire"})
            self.assertEqual([r["event"]["type"] for r in app.log[-2:]], ["tick", "done"])

        def test_restore_same_target(self):
            app = Console("static", lambda text: None)
            app.request(target="A")
            app.advance(1)
            app.send("offline", id="A")
            app.advance(1)
            app.register("A", ["math"], 1, 4, 2)
            app.advance(2)
            self.assertEqual(app.switch.snapshot()["active"], {"T1": "A"})
            app.advance(2)
            self.assertEqual(app.outcomes, {"T1": "result"})

        def test_fork_join(self):
            app = Console("static", lambda text: None)
            root = app.request()
            left = app.request(deps=[root])
            right = app.request(deps=[root])
            final = app.request(deps=[left, right], budget=13)
            app.advance(4)
            self.assertEqual(app.switch.snapshot()["active"], {left: "A", right: "B"})
            app.advance(4)
            self.assertEqual(app.switch.snapshot()["active"], {final: "A"})
            app.advance(4)
            self.assertEqual(list(app.outcomes.values()), ["result"] * 4)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ConsoleTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentSwitch 终端操作台")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--demo", action="store_true", help="按 static 演示故障改路")
    options.add_argument("--self-test", action="store_true", help="执行操作台自检")
    options.add_argument("--mode", choices=RULES, default="custom", help="交互会话的选路策略")
    args = parser.parse_args()
    if args.demo:
        replay()
    elif args.self_test:
        self_test()
    else:
        try:
            interactive(args.mode)
        except (EOFError, KeyboardInterrupt):
            print("\n会话已结束。")
