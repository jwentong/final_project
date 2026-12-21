"""AgentSwitch 标准库交互操作台。状态来自实际运行的 Switch。"""
import os
import shlex
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from channel import Channel


class Console:
    def __init__(self):
        self.ch = Channel()
        self.now = 0
        self.mode = "custom"
        self.nodes = {}          # 节点最近一次配置，供重新上线使用
        self.offline = set()
        self.running = {}        # task -> (finish_time, node)
        self.log = []
        self.stat = {"result": 0, "expire": 0, "cancelled": 0, "reject": 0}
        self.send({"type": "reset"})

    def send(self, event):
        event = dict(event)
        event.setdefault("time", self.now)
        event.setdefault("mode", self.mode)
        actions = self.ch(event)
        self.log.append((self.now, event["type"], actions))
        self.apply(actions)
        return actions

    def apply(self, actions):
        for action in actions:
            if not isinstance(action, list) or not action:
                continue
            op = action[0]
            tid = action[1] if len(action) > 1 else None
            if op == "start" and len(action) >= 3:
                node = action[2]
                delay = self.nodes.get(node, {}).get("delay", 0)
                self.running[tid] = (self.now + delay, node)
            elif op in self.stat:
                self.running.pop(tid, None)
                self.stat[op] += 1

    def snapshot(self):
        return self.ch({"type": "snapshot"})

    def register(self, aid, skills, capacity, delay, cost):
        agent = {
            "id": aid,
            "skills": skills,
            "capacity": capacity,
            "delay": delay,
            "cost": cost,
        }
        self.nodes[aid] = agent
        self.offline.discard(aid)
        print("动作", self.send({"type": "register", "agent": agent}))

    def request(self, tid, skill, duration, deps=None, target=None):
        task = {
            "id": tid,
            "skill": skill,
            "deadline": self.now + duration,
            "deps": deps or [],
            "target": target,
        }
        print("动作", self.send({"type": "request", "task": task}))

    def advance(self, seconds):
        target = self.now + seconds
        while True:
            due = [tid for tid, (finish, _) in self.running.items() if finish <= target]
            if not due:
                break
            tid = min(due, key=lambda k: self.running[k][0])
            self.now = self.running[tid][0]
            # 同一时刻先处理超时，再处理完成
            self.send({"type": "tick"})
            active = self.snapshot().get("active", {})
            node = self.running.get(tid, (None, None))[1]
            if tid in active:
                print("动作", self.send({"type": "done", "id": tid, "agent": node}))
            else:
                self.running.pop(tid, None)
        self.now = target
        self.send({"type": "tick"})

    def show(self):
        snap = self.snapshot()
        active = snap.get("active", {})
        waiting = snap.get("waiting", [])
        online = snap.get("online", [])
        load = {}
        for tid, node in active.items():
            load[node] = load.get(node, 0) + 1

        print("\n===== AgentSwitch 操作台 =====")
        print(f"仿真时间 {self.now:g} 秒    策略 {self.mode}")
        print("请求方/操作台  ->  Switch  ->  " +
              (", ".join(
                  f"{n}[{'/'.join(self.nodes[n]['skills'])},"
                  f"{load.get(n, 0)}/{self.nodes[n]['capacity']},"
                  f"delay={self.nodes[n]['delay']},cost={self.nodes[n]['cost']}]"
                  for n in online
              ) or "（无在线节点）"))
        if self.offline:
            print("离线节点：" + ", ".join(sorted(self.offline)))

        print("\n执行中：")
        for tid, node in sorted(active.items()):
            finish = self.running.get(tid, (None, None))[0]
            print(f"  {tid} -> {node}，预计完成于 {finish}")

        print("等待队列：" + (", ".join(waiting) if waiting else "（空）"))
        print("结果统计：" + ", ".join(f"{k}={v}" for k, v in self.stat.items()))

        print("\n最近事件/动作（转发路径、故障与结果）：")
        for when, etype, actions in self.log[-12:]:
            flag = ""
            if any(a[0] == "start" for a in actions if isinstance(a, list) and a):
                flag = "  [派发]"
            elif any(a[0] in ("result", "expire", "cancelled", "reject")
                     for a in actions if isinstance(a, list) and a):
                flag = "  [终态]"
            elif etype in ("offline", "register"):
                flag = "  [拓扑]"
            print(f"  [{when:g}] {etype} -> {actions}{flag}")
        print("============================\n")

    def help(self):
        print("""命令：
  help
  register A math,code 1 2 3      注册节点（技能用逗号分隔）
  offline A                       节点下线
  online A                        使用最近配置重新上线
  request T1 math 20              提交任务，20 为允许时长
  request T1 math 20 deps=T0 target=A
  discover math                   按能力查询
  tick 5                          推进 5 秒并处理回执/超时
  mode custom                     切换策略
  show                            显示节点、负载、队列、路径与结果
  quit                            退出""")

    def loop(self):
        print("AgentSwitch 操作台已启动。输入 help 查看命令。")
        self.show()
        while True:
            try:
                line = input("switch> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            parts = shlex.split(line)
            cmd = parts[0]
            try:
                if cmd == "quit":
                    break
                elif cmd == "help":
                    self.help()
                elif cmd == "show":
                    self.show()
                elif cmd == "register":
                    aid, skills, cap, delay, cost = parts[1:6]
                    self.register(aid, skills.split(","), int(cap), int(delay), int(cost))
                elif cmd == "offline":
                    aid = parts[1]
                    self.offline.add(aid)
                    self.running = {k: v for k, v in self.running.items()
                                    if v[1] != aid}
                    print("动作", self.send({"type": "offline", "id": aid}))
                elif cmd == "online":
                    aid = parts[1]
                    if aid not in self.nodes:
                        print("未知节点，请先 register")
                    else:
                        self.register(aid, self.nodes[aid]["skills"],
                                      self.nodes[aid]["capacity"],
                                      self.nodes[aid]["delay"],
                                      self.nodes[aid]["cost"])
                elif cmd == "request":
                    tid, skill, duration = parts[1:4]
                    deps, target = [], None
                    for extra in parts[4:]:
                        if extra.startswith("deps="):
                            deps = [x for x in extra[5:].split(",") if x]
                        elif extra.startswith("target="):
                            target = extra[7:]
                    self.request(tid, skill, int(duration), deps, target)
                elif cmd == "discover":
                    print("动作", self.send({"type": "discover", "skill": parts[1]}))
                elif cmd == "tick":
                    self.advance(float(parts[1]))
                elif cmd == "mode":
                    self.mode = parts[1]
                    print("策略已切换为", self.mode)
                else:
                    print("未知命令，输入 help 查看帮助")
            except (ValueError, IndexError) as exc:
                print("命令参数错误：", exc)
        self.ch.close()


if __name__ == "__main__":
    Console().loop()
