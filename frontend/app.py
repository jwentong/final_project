# -*- coding: utf-8 -*-
"""AgentSwitch 终端操作台（frontend/app.py）。

用法（在 final_project 目录下）：
    python frontend/app.py          交互模式
    python frontend/app.py --demo   自动演示

界面直接使用与评测相同的 student.Switch 实例：每次按键操作都调用
Switch.step(event)，显示的状态来自 Switch.snapshot() 与真实动作日志。
"""
import os
import sys
import heapq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from student import Switch

MODE = "custom"


class Console:
    def __init__(self):
        self.sw = Switch()
        self.now = 0.0
        self.heap = []
        self.serial = 0
        self.meta = {}        # id -> agent dict (delay/capacity/skills/cost)
        self.deadline = {}
        self.results = []
        self.history = []     # (time, event_type, actions)
        self.tcount = 0

    # ---------- 事件调度（与 simulator 相同的优先级：tick -1, done 0, 其他 1） ----------
    def _push(self, t, prio, ev):
        self.serial += 1
        heapq.heappush(self.heap, (t, prio, self.serial, ev))

    def send(self, ev):
        ev.setdefault("mode", MODE)
        ev.setdefault("time", self.now)
        if ev["type"] == "register":
            self.meta[ev["agent"]["id"]] = ev["agent"]
        if ev["type"] == "request":
            self.deadline[ev["task"]["id"]] = ev["task"]["deadline"]
            self._push(ev["task"]["deadline"], -1,
                       {"type": "tick", "time": ev["task"]["deadline"],
                        "id": ev["task"]["id"], "mode": ev.get("mode", MODE)})
        acts = self.sw.step(ev)
        self.history.append((self.now, ev["type"], acts))
        for a in acts or []:
            if a and a[0] == "start":
                delay = self.meta[a[2]]["delay"]
                self._push(self.now + delay, 0,
                           {"type": "done", "time": self.now + delay, "id": a[1],
                            "agent": a[2], "mode": ev.get("mode", MODE)})
            elif a and a[0] == "result":
                self.results.append(a[1])
        return acts

    def next_event(self, upto=None):
        if not self.heap:
            return False
        if upto is not None and self.heap[0][0] > upto:
            self.now = upto
            return False
        t, _, _, ev = heapq.heappop(self.heap)
        self.now = t
        ev["time"] = t
        self.send(ev)
        return True

    def run(self, upto=1e9):
        n = 0
        while self.next_event(upto):
            n += 1
        return n

    # ---------- 操作 ----------
    def register(self, agent):
        self.send({"type": "register", "time": self.now, "agent": agent})

    def offline(self, nid):
        return self.send({"type": "offline", "time": self.now, "id": nid})

    def online(self, nid):
        a = self.meta.get(nid)
        if a is None:
            print("未知节点", nid)
            return
        self.send({"type": "register", "time": self.now, "agent": a})

    def request(self, skill, allowance=20, deps=None, target=None):
        self.tcount += 1
        tid = "T%d" % self.tcount
        t = {"id": tid, "skill": skill, "deadline": self.now + allowance,
             "deps": deps or [], "target": target}
        acts = self.send({"type": "request", "time": self.now, "task": t})
        return tid, acts

    # ---------- 显示 ----------
    def show(self):
        snap = self.sw.snapshot()
        online = set(snap["online"])
        active = snap["active"]
        load = {}
        for tid, nid in active.items():
            load[nid] = load.get(nid, 0) + 1
        print("\n" + "=" * 72)
        print("时间 t = %.1f s    在线节点 %d 个    等待 %d    执行中 %d    已交付 %d" % (
            self.now, len(online), len(snap["waiting"]), len(active), len(self.results)))
        print("-" * 72)
        print("拓扑 / 节点（能力 | 容量 | 占用 | 时延 | 成本）")
        for nid in sorted(self.meta):
            a = self.meta[nid]
            st = "在线" if nid in online else "离线"
            print("  %-3s %-8s cap=%d  load=%d/%d  delay=%-2s cost=%-2s  %s" % (
                nid, ",".join(a["skills"]), a["capacity"], load.get(nid, 0),
                a["capacity"], a["delay"], a["cost"], st))
        print("等待队列 waiting :", snap["waiting"] or "[]")
        print("活动会话 active  :", snap["active"] or "{}")
        print("动态路径（任务 → 执行节点）:")
        if active:
            for tid, nid in active.items():
                print("  %s → %s" % (tid, nid))
        else:
            print("  （无）")
        print("结果（已交付）:", self.results or "[]")
        print("最近动作:", self.history[-1][2] if self.history else "[]")

    def log(self, n=8):
        print("\n最近 %d 条事件日志（时间 | 事件 → 动作）:" % n)
        for t, k, a in self.history[-n:]:
            print("  t=%5.1f  %-8s → %s" % (t, k, a))


DEFAULT_NODES = [
    dict(id="A0", skills=["math"], capacity=2, delay=2, cost=3),
    dict(id="A1", skills=["math"], capacity=1, delay=5, cost=2),
    dict(id="B0", skills=["code"], capacity=1, delay=3, cost=4),
]


def demo():
    c = Console()
    for a in DEFAULT_NODES:
        c.register(a)
    print("== 1. 注册三个节点 A0(math,cap2), A1(math,cap1), B0(code,cap1) ==")
    c.show()
    tid, acts = c.request("math", 20)
    print("\n== 2. 发起请求 %s（skill=math, deadline=%.0f）→ %s ==" % (tid, c.now + 20, acts))
    c.show()
    tid2, acts = c.request("math", 18)
    print("\n== 3. 再发起 %s（math）→ %s ==" % (tid2, acts))
    c.show()
    c.next_event()
    print("\n== 4. 推进到下一事件 t=%.1f ==" % c.now)
    c.show()
    acts = c.offline("A0")
    print("\n== 5. A0 下线 → 动作 %s ==" % acts)
    c.show()
    c.run()
    print("\n== 6. 运行到全部事件结束 t=%.1f ==" % c.now)
    c.show()
    c.log(10)


def interactive():
    c = Console()
    for a in DEFAULT_NODES:
        c.register(a)
    print("AgentSwitch 终端操作台（已注册默认节点 A0/A1/B0）。输入 help 查看命令。")
    while True:
        try:
            cmd = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not cmd:
            continue
        parts = cmd.split()
        op = parts[0].lower()
        if op in ("quit", "exit", "q"):
            break
        if op == "help":
            print("""命令：
  nodes / show        显示拓扑、负载、队列、活动会话与结果
  req <skill> [allow] 发起请求（allow=允许时长，默认20秒）
  off <id>            节点下线
  on <id>             节点上线
  next [t]            推进到下一事件；给定 t 则推进到时刻 t
  run                 自动运行到所有事件结束
  log [n]             查看最近 n 条事件日志
  demo                运行内置演示
  quit                退出""")
        elif op in ("nodes", "show"):
            c.show()
        elif op == "req":
            if len(parts) < 2:
                print("用法: req <skill> [allowance]")
                continue
            allow = float(parts[2]) if len(parts) > 2 else 20.0
            tid, acts = c.request(parts[1], allow)
            print("已提交 %s，动作: %s" % (tid, acts))
        elif op == "off":
            print("动作:", c.offline(parts[1]))
        elif op == "on":
            c.online(parts[1]); print("已注册/上线", parts[1])
        elif op == "next":
            if len(parts) > 1:
                c.next_event(float(parts[1]))
            else:
                c.next_event()
            c.show()
        elif op == "run":
            n = c.run(); print("推进了 %d 个事件" % n); c.show()
        elif op == "log":
            c.log(int(parts[1]) if len(parts) > 1 else 8)
        elif op == "demo":
            demo()
        else:
            print("未知命令；输入 help")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    else:
        interactive()
