"""AgentSwitch 交互式终端操作台（仅标准库）。

启动：
    python frontend/console.py

在操作台里可以注册节点、发起请求、让节点上下线、推进仿真时钟，并实时查看
拓扑、选路、负载、等待队列与结果。所有状态都来自同一个 Switch 实例的
step()/snapshot()，事件与动作会被完整记录。输入 help 查看命令，输入 demo
可运行一段“单次交换 + 故障改路 + 旧回执忽略”的演示。
"""

import heapq
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from student import Switch


class Console:
    def __init__(self):
        self.switch = Switch()
        self.now = 0
        self.agents = {}
        self.pending = []  # (time, priority, seq, event)
        self.seq = 0
        self.log = []
        self.task_counter = 0

    # ------------------------------------------------------------------ #
    def emit(self, event, note=""):
        """把事件发给 Switch，记录动作，并登记派生事件（完成、到期）。"""
        event = dict(event, mode="custom", time=event.get("time", self.now))
        actions = self.switch.step(event)
        self.log.append((self.now, event, actions, note))
        for action in actions:
            if action[0] == "start":
                _, tid, node = action
                delay = self.switch.nodes[node]["delay"]
                self._schedule(self.now + delay, 0, {"type": "done", "time": self.now + delay,
                                                     "id": tid, "agent": node})
            elif action[0] in ("result", "expire", "cancelled", "reject"):
                pass
        return actions

    def _schedule(self, time, priority, event):
        self.seq += 1
        heapq.heappush(self.pending, (time, priority, self.seq, event))

    def _schedule_tick(self, deadline, tid):
        self._schedule(deadline, -1, {"type": "tick", "time": deadline, "id": tid})

    def advance(self, seconds):
        if seconds <= 0:
            return
        target = self.now + seconds
        while self.pending and self.pending[0][0] <= target:
            time, _, _, event = heapq.heappop(self.pending)
            if self.now != time:
                self.now = time
            self.emit(event, "时钟推进")
        self.now = target

    def run_all(self):
        while self.pending:
            time, _, _, event = heapq.heappop(self.pending)
            if time > self.now:
                self.now = time
            self.emit(event, "时钟推进")

    # ------------------------------------------------------------------ #
    def cmd_add(self, parts):
        if len(parts) < 3:
            print("用法: add <ID> <技能> [容量] [时延] [成本]")
            return
        nid, skill = parts[1], parts[2]
        capacity = int(parts[3]) if len(parts) > 3 else 2
        delay = int(parts[4]) if len(parts) > 4 else 3
        cost = int(parts[5]) if len(parts) > 5 else 5
        agent = {"id": nid, "skills": [skill], "capacity": capacity, "delay": delay, "cost": cost}
        self.agents[nid] = agent
        self.emit({"type": "register", "agent": agent}, f"注册 {nid}")
        print(f"已注册 {nid}: 技能={skill}, 容量={capacity}, 时延={delay}, 成本={cost}")

    def cmd_off(self, parts):
        nid = parts[1]
        self.emit({"type": "offline", "id": nid}, f"下线 {nid}")
        print(f"{nid} 已下线，原执行中任务回到等待队列并尝试改路")

    def cmd_on(self, parts):
        nid = parts[1]
        if nid not in self.agents:
            print(f"没有 {nid} 的注册记录")
            return
        self.emit({"type": "register", "agent": self.agents[nid]}, f"恢复 {nid}")
        print(f"{nid} 已恢复上线")

    def cmd_req(self, parts):
        if len(parts) < 3:
            print("用法: req <任务ID> <技能> [允许时长]")
            return
        tid, skill = parts[1], parts[2]
        slack = int(parts[3]) if len(parts) > 3 else 10
        deadline = self.now + slack
        task = {"id": tid, "skill": skill, "deadline": deadline, "deps": [], "target": None}
        self.emit({"type": "request", "task": task}, f"提交 {tid}")
        self._schedule_tick(deadline, tid)
        print(f"已提交 {tid}: 技能={skill}, 截止={deadline}")

    def cmd_discover(self, parts):
        skill = parts[1]
        actions = self.emit({"type": "discover", "skill": skill}, f"查询 {skill}")
        print(actions)

    # ------------------------------------------------------------------ #
    def show(self):
        snap = self.switch.snapshot()
        print("\n=== 交换机状态 (t=%s) ===" % self.now)
        print("在线节点:")
        if not snap["online"]:
            print("  (无)")
        for nid in snap["online"]:
            node = self.switch.nodes[nid]
            busy = self.switch.load[nid]
            print(f"  {nid}  技能={','.join(node['skills'])}  负载={busy}/{node['capacity']}  "
                  f"时延={node['delay']}  成本={node['cost']}")
        print("等待队列:", snap["waiting"] if snap["waiting"] else "(空)")
        print("执行中任务:", snap["active"] if snap["active"] else "(无)")
        print()

    def show_log(self, n=12):
        print("\n=== 最近事件与动作 ===")
        for time, event, actions, note in self.log[-n:]:
            kind = event["type"]
            detail = ""
            if kind == "register":
                detail = event["agent"]["id"]
            elif kind in ("request", "done", "tick", "offline", "cancel"):
                detail = event.get("id", "")
            elif kind == "discover":
                detail = event.get("skill", "")
            print(f"  t={time:<4} {kind:<9} {detail:<6} -> {actions}  {note}")
        print()

    # ------------------------------------------------------------------ #
    def run_demo(self):
        print("\n=== 演示：一次任务交换与故障改路 ===")
        self.cmd_add(["add", "A", "math", "1", "2", "2"])
        self.cmd_add(["add", "B", "math", "1", "5", "6"])
        self.show()

        print("--- 提交 T1，截止 8 秒，custom 策略先派给更便宜的 A ---")
        self.cmd_req(["req", "T1", "math", "8"])
        self.show()

        print("--- 第 1 秒 A 下线，T1 立即改派给 B ---")
        self.advance(1)
        self.cmd_off(["off", "A"])
        self.show()

        print("--- 推进时钟：A 的旧回执被忽略，B 的回执交付一次 ---")
        self.run_all()
        self.show()
        self.show_log(20)

    # ------------------------------------------------------------------ #
    def repl(self):
        print("AgentSwitch 操作台。输入 help 查看命令，输入 demo 运行演示。")
        while True:
            try:
                line = input(f"t={self.now}> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            if cmd in ("quit", "exit", "q"):
                break
            if cmd == "help":
                self._help()
            elif cmd == "add":
                self.cmd_add(parts)
            elif cmd == "off":
                self.cmd_off(parts)
            elif cmd == "on":
                self.cmd_on(parts)
            elif cmd == "req":
                self.cmd_req(parts)
            elif cmd in ("advance", "adv"):
                self.advance(int(parts[1]) if len(parts) > 1 else 1)
            elif cmd == "run":
                self.run_all()
            elif cmd in ("show", "topo"):
                self.show()
            elif cmd == "discover":
                self.cmd_discover(parts)
            elif cmd in ("log", "history"):
                self.show_log()
            elif cmd == "demo":
                self.run_demo()
            else:
                print("未知命令，输入 help 查看。")

    @staticmethod
    def _help():
        print(
            "命令:\n"
            "  add <ID> <技能> [容量] [时延] [成本]   注册节点\n"
            "  off <ID>                               节点下线\n"
            "  on  <ID>                               节点恢复上线\n"
            "  req <任务ID> <技能> [允许时长]         发起请求（时长相对当前时刻）\n"
            "  discover <技能>                        按能力发现节点\n"
            "  advance <n> | run                      推进时钟 / 跑完所有待办\n"
            "  show | topo                            查看拓扑、负载、队列与执行\n"
            "  log | history                          查看事件与动作日志\n"
            "  demo                                   运行故障改路演示\n"
            "  help / quit                            帮助 / 退出\n"
        )


if __name__ == "__main__":
    Console().repl()
