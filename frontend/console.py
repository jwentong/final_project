"""交互式仿真终端。命令 help 查看用法。"""
import heapq
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from student import Switch

HELP = """
  up A math,code 1 4 2   注册/更新：ID 能力 容量 耗时 费用
  off A                  下线节点           find math [A]    发现
  req T1 math 10 [A] [x,y]  任务 能力 允许秒数 目标或 - 前驱列表
  cancel T1              取消               go 3             推进 3 秒
  mode custom            切换策略（static/random/round_robin/least_load/custom）
  show                   当前快照           log              完整事件记录
  help                   命令说明           quit             退出
"""
MODES = ("static","random","round_robin","least_load","custom")


class Session:
    def __init__(self):
        self.s = Switch()
        self.mode = "custom"
        self.now = self.serial = self.paid = 0
        self.pending = []
        self.history = []
        self.ends = {}
        self.routes = {}
        self.requests = set()

    def schedule(self, time, kind, **fields):
        self.serial += 1
        heapq.heappush(self.pending, (time, 0 if kind=="tick" else 1, self.serial, kind, fields))

    def send(self, kind, **fields):
        e = dict(type=kind, time=self.now, mode=self.mode, **fields)
        acts = self.s.step(e)
        self.history.append(dict(event=e, actions=acts, snapshot=self.s.snapshot()))
        print(f"  {self.now:>4}s   {kind:<9} {fields.get('id','')}  →  {acts or '[]'}")
        for op, k, *args in acts:
            if op == "start":
                node = args[0]
                a = self.s.nodes[node]
                self.paid += a["cost"]
                self.routes.setdefault(k, []).append(node)
                self.schedule(self.now+a["delay"], "done", id=k, agent=node)
                print(f"          {k}  →  Switch  →  {' → '.join(self.routes[k])}   本次 +{a['cost']}")
            elif op != "found":
                self.ends[k] = op

    def show(self):
        snap = self.s.snapshot()
        print(f"\n━━ AgentSwitch   {self.now} s   /   {self.mode}   /   总费用 {self.paid} ━━")
        print("请求端 ⇄ Switch       节点 [能力]    占用/容量    耗时    费用    执行中")
        for n in snap["online"]:
            a = self.s.nodes[n]
            busy = [k for k,v in snap["active"].items() if v==n]
            print(f"          └───────── {n} [{','.join(a['skills'])}]     "
                  f"{len(busy)}/{a['capacity']}        {a['delay']} s     {a['cost']}       {','.join(busy) or '空闲'}")
        print("等待队列  ", " → ".join(snap["waiting"]) or "空")
        print("终态记录  ", "  ".join(f"{k}={v}" for k,v in self.ends.items()) or "无")
        print(f"按时交付   {sum(v=='result' for v in self.ends.values())}/{len(self.requests)}\n")

    def command(self, line):
        op, *args = line.split()
        if op == "up":
            node, skills, cap, delay, cost = args
            cap, delay, cost = int(cap), int(delay), int(cost)
            if min(cap, delay)<1 or cost<0:
                raise ValueError("容量与耗时须为正整数，费用非负")
            self.send("register", agent=dict(id=node, skills=skills.split(","),
                      capacity=cap, delay=delay, cost=cost))
        elif op in ("off","cancel"):
            key, = args
            self.send("offline" if op=="off" else "cancel", id=key)
        elif op=="find" and 1<=len(args)<=2:
            self.send("discover", skill=args[0], target=args[1] if len(args)>1 else None)
        elif op=="req" and 3<=len(args)<=5:
            key, skill, ttl = args[:3]
            ttl = int(ttl)
            if ttl<1:
                raise ValueError("允许时长须为正整数")
            target = args[3] if len(args)>3 and args[3]!="-" else None
            deps = args[4].split(",") if len(args)>4 else []
            if key not in self.requests:
                self.schedule(self.now+ttl, "tick", id=key)
                self.requests.add(key)
            self.send("request", task=dict(id=key, skill=skill, deadline=self.now+ttl,
                      target=target, deps=deps))
        elif op=="go":
            delta, = args
            until = self.now + int(delta)
            if until<self.now:
                raise ValueError("时间不可倒退")
            while self.pending and self.pending[0][0]<=until:
                self.now, _, _, kind, fields = heapq.heappop(self.pending)
                if kind!="tick" or fields["id"] not in self.ends:
                    self.send(kind, **fields)
            self.now = until
        elif op=="mode" and len(args)==1 and args[0] in MODES:
            self.mode = args[0]
        elif op=="log":
            for record in self.history:
                print(json.dumps(record, ensure_ascii=False))
            return
        elif op=="help":
            print(HELP)
            return
        elif op!="show":
            raise ValueError("请按 help 格式输入")
        self.show()


def main():
    s = Session()
    if "--demo" in sys.argv:
        for cmd in ["up A math 1 4 2","up B math 1 4 4","find math","go 1",
                    "req T1 math 9","go 2","off A","go 2","go 2","log"]:
            print(">", cmd)
            s.command(cmd)
        assert s.ends == {"T1":"result"} and s.paid==6 and not s.s.snapshot()["active"]
        return
    print(HELP)
    s.command("up A math 1 4 2")
    s.command("up B math 1 4 4")
    while True:
        try:
            line = input("switch › ").strip()
            if line in ("quit","exit"):
                break
            if line:
                s.command(line)
        except (EOFError, KeyboardInterrupt):
            break
        except ValueError as exc:
            print("输入错误", exc)


if __name__=="__main__":
    main()
