# -*- coding: utf-8 -*-
"""AgentSwitch 终端操作台：与评测使用同一个 Switch 实例和真实事件/动作日志。

启动命令（在项目根目录执行）:
    python frontend/console.py
    python frontend/console.py --demo        # 自动演示故障改路
"""

import heapq
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from student import Switch  # noqa: E402

HELP = """命令：
  reg <id> <skills> <cap> <delay> <cost>   注册节点，skills 用逗号分隔
  off <id>                                 节点下线
  on  <id>                                 节点重新上线（使用上次配置）
  req <tid> <skill> <deadline> [deps] [target]
                                              提交请求，deps 用逗号分隔，target 可为 - 或节点
  done <tid>                               模拟执行节点返回回执
  cancel <tid>                             取消任务
  adv <秒数>                               推进逻辑时间，自动触发超时与完成
  mode <static|random|round_robin|least_load|custom>
  discover <skill> [target]                能力查询
  show                                     显示拓扑、队列、负载与结果
  trace <tid>                              查看任务路径
  demo                                     运行内置故障改路演示
  help / quit
"""


class Console:
    def __init__(self, mode="custom"):
        self.sw = Switch()
        self.now = 0
        self.mode = mode
        self.agents = {}
        self.log = []            # (time, event, actions)
        self.pending = []        # (time, priority, seq, event)
        self.seq = 0
        self.results = []

    # ---------- 事件注入 ----------
    def _event(self, kind, **fields):
        e = dict(type=kind, time=self.now, mode=self.mode, **fields)
        actions = self.sw.step(e)
        self.log.append((self.now, e, actions))
        self._record(actions)
        return actions

    def _record(self, actions):
        for a in actions:
            if a and a[0] == "start":
                tid, nid = a[1], a[2]
                delay = self.sw.nodes.get(nid, {}).get("delay", 2)
                self._push(self.now + delay, 0, dict(type="done", time=self.now + delay,
                                                     id=tid, agent=nid))
            elif a and a[0] == "result":
                self.results.append(a[1])

    def _push(self, t, prio, event):
        self.seq += 1
        heapq.heappush(self.pending, (t, prio, self.seq, event))

    # ---------- 命令实现 ----------
    def reg(self, nid, skills, cap=1, delay=2, cost=2):
        agent = {"id": nid, "skills": skills, "capacity": int(cap),
                 "delay": int(delay), "cost": int(cost)}
        self.agents[nid] = agent
        return self._event("register", agent=agent)

    def offline(self, nid):
        return self._event("offline", id=nid)

    def online(self, nid):
        return self._event("register", agent=self.agents[nid])

    def request(self, tid, skill, deadline, deps=(), target=None):
        task = {"id": tid, "skill": skill, "deadline": float(deadline),
                "deps": list(deps), "target": target}
        # tick 最低优先级，和仿真器一致
        self._push(float(deadline), -1, dict(type="tick", time=float(deadline), id=tid))
        return self._event("request", task=task)

    def done(self, tid):
        rec = self.sw.tasks.get(tid)
        if rec is None or rec["state"] != "running":
            self.message("任务不在运行中")
            return []
        agent = self.sw.active.get(tid)
        return self._event("done", id=tid, agent=agent)

    def cancel(self, tid):
        return self._event("cancel", id=tid)

    def discover(self, skill, target=None):
        e = dict(type="discover", time=self.now, mode=self.mode, skill=skill, target=target)
        actions = self.sw.step(e)
        self.log.append((self.now, e, actions))
        return actions

    def advance(self, seconds):
        target = self.now + float(seconds)
        while self.pending and self.pending[0][0] <= target:
            t, _, _, ev = heapq.heappop(self.pending)
            self.now = t
            ev = dict(ev)
            ev["mode"] = self.mode
            if ev["type"] == "done":
                # 过期回执由 Switch 自己按当前执行者判断，这里直接送入
                pass
            actions = self.sw.step(ev)
            self.log.append((self.now, ev, actions))
            self._record(actions)
        self.now = target

    # ---------- 展示 ----------
    def message(self, text):
        print(text)

    def show(self):
        snap = self.sw.snapshot()
        print("=" * 66)
        print("t=%.0f  mode=%s  在线节点=%d" % (self.now, self.mode, len(snap["online"])))
        if not snap["online"]:
            print("  （无在线节点）")
        for nid in snap["online"]:
            n = self.sw.nodes[nid]
            bar = "#" * n["busy"] + "." * (n["capacity"] - n["busy"])
            print("  %-3s skills=%-10s load=%d/%d [%s] delay=%s cost=%s"
                  % (nid, ",".join(n["skills"]), n["busy"], n["capacity"], bar,
                     n["delay"], n["cost"]))
        print("等待队列 (%d): %s" % (len(snap["waiting"]), " ".join(snap["waiting"])))
        if snap["active"]:
            print("执行中 (%d): %s" % (len(snap["active"]),
                                     "  ".join("%s->%s" % kv for kv in snap["active"].items())))
        else:
            print("执行中 (0):")
        print("已交付 (%d): %s" % (len(self.results), " ".join(self.results)))
        if self.log:
            t, e, actions = self.log[-1]
            print("最近事件: t=%s %s -> %s" % (t, e.get("type"), actions))

    def trace(self, tid):
        print("任务 %s 的路径：" % tid)
        found = False
        for t, e, actions in self.log:
            for a in actions:
                if len(a) > 1 and a[1] == tid:
                    found = True
                    print("  t=%-4s %-12s -> %s" % (t, e.get("type"), a))
        if not found:
            print("  （无记录）")

    # ---------- 交互 ----------
    def handle_line(self, line):
        parts = line.strip().split()
        if not parts:
            return True
        cmd = parts[0].lower()
        try:
            if cmd in ("quit", "exit", "q"):
                return False
            elif cmd == "help":
                print(HELP)
            elif cmd == "reg":
                skills = parts[2].split(",")
                self.reg(parts[1], skills, *parts[3:6])
                print("已注册", parts[1])
            elif cmd == "off":
                self.offline(parts[1])
                print("已下线", parts[1])
            elif cmd == "on":
                self.online(parts[1])
                print("已上线", parts[1])
            elif cmd == "req":
                tid, skill, deadline = parts[1], parts[2], float(parts[3])
                deps = []
                target = None
                if len(parts) > 4:
                    deps = [d for d in parts[4].split(",") if d and d != "-"]
                if len(parts) > 5 and parts[5] != "-":
                    target = parts[5]
                acts = self.request(tid, skill, deadline, deps, target)
                print("请求", tid, "->", acts)
            elif cmd == "done":
                print("回执 ->", self.done(parts[1]))
            elif cmd == "cancel":
                print("取消 ->", self.cancel(parts[1]))
            elif cmd == "adv":
                self.advance(float(parts[1]))
                print("当前时间", self.now)
            elif cmd == "mode":
                self.mode = parts[1]
                print("策略切换为", self.mode)
            elif cmd == "discover":
                target = parts[2] if len(parts) > 2 else None
                print(self.discover(parts[1], target))
            elif cmd == "show":
                self.show()
            elif cmd == "trace":
                self.trace(parts[1])
            elif cmd == "demo":
                self.demo()
            else:
                print("未知命令，输入 help 查看用法")
        except (IndexError, ValueError, KeyError) as exc:
            print("命令错误:", exc)
        return True

    def demo(self):
        self.reg("A", ["math"], 1, 2, 5)
        self.reg("B", ["math"], 1, 3, 2)
        self.request("T1", "math", 20)
        self.advance(1)
        self.offline("A")
        self.show()
        self.advance(3)
        self.show()
        self.trace("T1")

    def repl(self):
        print("AgentSwitch 操作台（输入 help 查看命令）")
        while True:
            try:
                line = input("switch> ")
            except (EOFError, KeyboardInterrupt):
                break
            if not self.handle_line(line):
                break


if __name__ == "__main__":
    con = Console()
    if "--demo" in sys.argv:
        con.demo()
    else:
        con.repl()
