"""
AgentSwitch 终端操作台

用一个真实的 Switch 实例驱动界面：读取 snapshot() 的 online / waiting / active，
并打印每次事件返回的协议动作。时钟由操作台自己推进（tick + 到期的 done），
与评测仿真器保持同一套事件语义。

    python frontend/console.py            # 交互模式
    python frontend/console.py --demo     # 脚本演示（一次跑完，便于截图/验收）

命令：
    up <id> <能力,能力> [cap=1] [delay=3] [cost=2]   节点上线/更新能力
    down <id>                                         节点下线（执行中的任务退回队列）
    req <能力> [dl=20] [deps=T1,T2] [target=ID]       发起请求
    cancel <任务编号>                                  取消任务
    run [秒数=1]                                       推进时间
    until                                              一直推进到所有任务结束
    show                                               打印一次快照与节点负载
    help / quit
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch  # noqa: E402


class Console:
    def __init__(self):
        self.sw = Switch()
        self.now = 0
        self.tid = 0
        self.finish = {}      # task_id -> (完成时刻, agent_id)
        self.log = []         # (时刻, 事件描述, 动作)

    # ---------- 事件收发 ----------
    def send(self, event, show=True):
        event.setdefault("mode", "custom")
        event.setdefault("time", self.now)
        if event["type"] == "offline":
            # 节点下线后原执行中的任务不再产生完成事件（与评测仿真器一致）
            for tid in [t for t, (_, aid) in self.finish.items() if aid == event["id"]]:
                del self.finish[tid]
        actions = self.sw.step(event)
        for act in actions:
            if act[0] == "start":
                tid, aid = act[1], act[2]
                node = self.sw.online_agents[aid]
                self.finish[tid] = (self.now + node["delay"], aid)
            elif act[0] in ("result", "expire", "cancelled", "reject"):
                self.finish.pop(act[1], None)
        if show:
            self.render_event(event, actions)
        return actions

    @staticmethod
    def describe(event):
        t = event["type"]
        if t == "register":
            a = event["agent"]
            return f"register {a['id']} 能力={','.join(a['skills'])} 容量={a['capacity']} 耗时={a['delay']} 费用={a['cost']}"
        if t == "offline":
            return f"offline {event['id']}"
        if t == "request":
            k = event["task"]
            extra = ""
            if k.get("deps"):
                extra += f" 前驱={','.join(k['deps'])}"
            if k.get("target"):
                extra += f" 指定={k['target']}"
            return f"request {k['id']} 能力={k['skill']} 截止={k['deadline']}{extra}"
        if t == "done":
            return f"done {event['id']} 由 {event['agent']} 完成"
        if t == "cancel":
            return f"cancel {event['id']}"
        if t == "tick":
            return f"tick 时钟 {event.get('time')}"
        return t

    def render_event(self, event, actions):
        text = "  ".join("[" + ",".join(map(str, a)) + "]" for a in actions) or "[]"
        self.log.append((self.now, self.describe(event), text))
        print(f"  t={self.now:<4} {self.describe(event):<52} -> {text}")

    # ---------- 时钟 ----------
    def advance(self, seconds=1, quiet=False):
        for _ in range(seconds):
            self.now += 1
            due = sorted((t, v) for t, v in self.finish.items() if v[0] == self.now)
            for tid, (_, aid) in due:
                self.send({"type": "done", "time": self.now, "id": tid, "agent": aid},
                          show=not quiet)
            self.send({"type": "tick", "time": self.now}, show=not quiet)

    def run_until_idle(self, limit=1000):
        start = self.now
        while (self.finish or self.sw.waiting_tasks) and self.now - start < limit:
            self.advance()
        return self.now - start

    # ---------- 展示 ----------
    def show(self):
        snap = self.sw.snapshot()
        print("\n  ── 快照 ──────────────────────────────")
        print(f"  时刻 {self.now}s   在线 {len(snap['online'])} 个节点   "
              f"执行中 {len(snap['active'])} 个   排队 {len(snap['waiting'])} 个")
        if snap["online"]:
            print("  节点          能力            容量  占用  负载")
            for aid in snap["online"]:
                a = self.sw.online_agents[aid]
                used = sum(1 for v in snap["active"].values() if v == aid)
                bar = "█" * used + "·" * (a["capacity"] - used)
                print(f"  {aid:<12}{','.join(a['skills']):<16}"
                      f"{a['capacity']:<6}{used:<6}{bar}")
        else:
            print("  （无在线节点）")
        print(f"  执行中: {snap['active'] or '无'}")
        print(f"  等待队列: {snap['waiting'] or '空'}")
        print("  ─────────────────────────────────────\n")

    # ---------- 命令 ----------
    def cmd_up(self, args):
        aid, skills = args[0], args[1].split(",")
        opts = dict(x.split("=") for x in args[2:])
        self.send({"type": "register", "agent": {
            "id": aid, "skills": skills,
            "capacity": int(opts.get("cap", 1)),
            "delay": int(opts.get("delay", 3)),
            "cost": int(opts.get("cost", 2))}})

    def cmd_req(self, args):
        skill = args[0]
        opts = dict(x.split("=") for x in args[1:])
        self.tid += 1
        tid = opts.get("id", f"T{self.tid}")
        deps = [d for d in opts.get("deps", "").split(",") if d]
        self.send({"type": "request", "task": {
            "id": tid, "skill": skill,
            "deadline": self.now + int(opts.get("dl", 20)),
            "deps": deps, "target": opts.get("target")}})

    def execute(self, line):
        parts = line.split()
        if not parts:
            return True
        cmd, args = parts[0], parts[1:]
        try:
            if cmd in ("quit", "exit", "q"):
                return False
            if cmd == "help":
                print(__doc__)
            elif cmd == "up":
                self.cmd_up(args)
            elif cmd == "down":
                self.send({"type": "offline", "id": args[0]})
            elif cmd == "req":
                self.cmd_req(args)
            elif cmd == "cancel":
                self.send({"type": "cancel", "id": args[0]})
            elif cmd == "run":
                self.advance(int(args[0]) if args else 1)
            elif cmd == "until":
                spent = self.run_until_idle()
                print(f"  推进 {spent}s，已无待处理任务")
            elif cmd == "show":
                self.show()
            else:
                print(f"  未知命令 {cmd}，输入 help 查看用法")
        except (IndexError, ValueError) as exc:
            print(f"  命令参数有误：{exc}")
        return True


def demo():
    c = Console()
    print("AgentSwitch 操作台演示：3 个节点、混合能力、一次故障改路与一次满载排队\n")
    for line in (
        "up A0 math,code cap=2 delay=6 cost=3",
        "up A1 math cap=1 delay=8 cost=1",
        "up A2 code cap=1 delay=4 cost=2",
        "req math dl=20",
        "req math dl=20",
        "req math dl=20",
        "req code dl=20",
        "show",
        "run 3",
        "down A0",          # A0 上的执行中任务应退回队列，等 A1 释放后改派
        "show",
        "until",
        "show",
    ):
        print(f"> {line}")
        c.execute(line)
    print("演示结束：以上动作全部由 student.Switch 现场产生。")


def main():
    if "--demo" in sys.argv:
        demo()
        return
    c = Console()
    print("AgentSwitch 操作台。输入 help 查看命令，quit 退出。\n")
    c.show()
    while True:
        try:
            line = input("switch> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not c.execute(line):
            break
    print("已退出。")


if __name__ == "__main__":
    main()
