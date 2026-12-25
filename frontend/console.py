"""AgentSwitch 交互终端。仿真时钟只在 advance 时向前走。"""
from collections import Counter
import heapq
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from student import Switch


HELP = """up 节点 能力[,能力] 容量 耗时 费用     down 节点
find 能力 [目标]                     cancel 任务
req 任务 能力 剩余秒数 [目标或-] [前驱,前驱]
advance 秒数     mode 策略     show     log     reset     quit"""
MODES = ("static", "random", "round_robin", "least_load", "custom")


class Console:
    def __init__(self, mode="static"):
        self.switch = Switch()
        self.mode = mode
        self.now = self.bill = self.serial = 0
        self.agents = {}
        self.pending = []
        self.log = []
        self.routes = {}
        self.results = {}
        self.arrival = {}

    def schedule(self, when, kind, **fields):
        self.serial += 1
        heapq.heappush(self.pending, (when, 0 if kind == "tick" else 1,
                                      self.serial, kind, fields))

    def emit(self, kind, **fields):
        e = dict(time=self.now, type=kind, mode=self.mode, **fields)
        if kind == "register":
            a = e["agent"]
            self.agents[a["id"]] = a
        elif kind == "request":
            t = e["task"]
            if t["id"] not in self.arrival:
                self.arrival[t["id"]] = self.now
                self.schedule(t["deadline"], "tick", id=t["id"])
        actions = self.switch.step(e)
        for op, key, *args in actions:
            if op == "start":
                a = self.agents[args[0]]
                self.bill += a["cost"]
                self.routes.setdefault(key, []).append(a["id"])
                # 保留中断任务的回执，便于观察交换机是否正确丢弃。
                self.schedule(self.now + a["delay"], "done", id=key, agent=a["id"])
            elif op != "found":
                self.results[key] = (op, self.now - self.arrival[key])
        self.log.append(dict(event=e, actions=actions, snapshot=self.switch.snapshot(),
                             cost=self.bill))

    def advance(self, seconds):
        end = self.now + seconds
        while self.pending and self.pending[0][0] <= end:
            self.now, _, _, kind, fields = heapq.heappop(self.pending)
            self.emit(kind, **fields)
        self.now = end

    def show(self):
        s = self.switch.snapshot()
        load = Counter(s["active"].values())
        count = sum(op == "result" for op, _ in self.results.values())
        print(f"\n[{self.now}s] {self.mode}  成功 {count}/{len(self.arrival)}  费用 {self.bill}")
        for name, a in sorted(self.agents.items()):
            state = f'{load[name]}/{a["capacity"]}' if name in s["online"] else "离线"
            print(f'请求端 → Switch → {name}  {",".join(a["skills"])}  {state}  '
                  f'{a["delay"]}s / {a["cost"]} 点')
        print("等待", s["waiting"], " 执行", s["active"])
        for key in self.arrival:
            path = " ⇢ ".join(self.routes.get(key, [])) or "未派发"
            status = "执行中" if key in s["active"] else "等待中"
            if key in self.results:
                op, elapsed = self.results[key]
                status = f"{op} ({elapsed}s)"
            print(f"  {key}  Switch → {path}  {status}")

    def command(self, line):
        parts = line.split()
        if not parts:
            return
        op, *args = parts
        if op == "up":
            name, skills, cap, delay, cost = args
            self.emit("register", agent=dict(id=name, skills=skills.split(","),
                      capacity=positive(cap), delay=positive(delay), cost=positive(cost)))
        elif op in ("down", "cancel", "advance", "mode"):
            value, = args
            if op == "advance":
                self.advance(positive(value))
            elif op == "mode":
                if value not in MODES:
                    raise ValueError("可选策略 " + ", ".join(MODES))
                self.mode = value
            else:
                self.emit("offline" if op == "down" else "cancel", id=value)
        elif op == "find" and 1 <= len(args) <= 2:
            self.emit("discover", skill=args[0], target=args[1] if len(args) == 2 else None)
        elif op == "req" and 3 <= len(args) <= 5:
            key, skill, ttl = args[:3]
            target = args[3] if len(args) >= 4 and args[3] != "-" else None
            deps = args[4].split(",") if len(args) == 5 else []
            self.emit("request", task=dict(id=key, skill=skill, target=target,
                      deadline=self.now + positive(ttl), deps=deps))
        elif op == "log":
            for row in self.log:
                print(json.dumps(row, ensure_ascii=False))
        elif op != "show":
            print(HELP)


def positive(value):
    n = int(value)
    if n <= 0:
        raise ValueError("请输入正整数")
    return n


def main():
    ui = Console()
    print(HELP)
    while True:
        try:
            line = input("switch> ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if line == "quit":
            break
        if line == "reset":
            ui = Console()
        start = len(ui.log)
        try:
            if line != "reset":
                ui.command(line)
        except ValueError as exc:
            print("参数有误", exc)
            continue
        for row in ui.log[start:]:
            print(row["event"], "→", row["actions"])
        ui.show()


if __name__ == "__main__":
    main()
