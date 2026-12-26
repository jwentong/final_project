"""终端操作台：所有状态来自真实运行的 Switch。"""

import os
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from channel import Channel  # noqa: E402

HELP = """reg <id> <skill[,skill]> <capacity> <delay> <cost> [time]
off <id> [time]
on <id> [time]
req <task> <skill> <deadline> [deps|all] [target] [time]
tick <time> [task]
done <task> <agent> <time>
cancel <task> <time>
mode <static|random|round_robin|least_load|custom>
topo | load | queue | path | result | snap | reset | quit"""


class Console:
    def __init__(self):
        self.ch = Channel()
        self.agents = {}
        self.routes = {}
        self.results = []
        self.now = 0
        self.mode = "static"
        self.ch({"type": "reset"})

    def send(self, event):
        event.setdefault("mode", self.mode)
        self.now = max(self.now, event["time"])
        actions = self.ch(event)
        for action in actions:
            op, task = action[0], action[1]
            if op == "start":
                self.routes.setdefault(task, []).append((event["time"], action[2]))
            elif op in ("result", "expire", "reject", "cancelled"):
                self.results.append((event["time"], op, task))
        print("  ->", actions)
        return actions

    def run(self, line):
        args = shlex.split(line)
        if not args:
            return True
        cmd, a = args[0], args[1:]
        if cmd in ("quit", "exit"):
            return False
        if cmd == "help":
            print(HELP)
        elif cmd == "reset":
            self.agents.clear()
            self.routes.clear()
            self.results.clear()
            self.now = 0
            self.ch({"type": "reset"})
        elif cmd == "mode":
            self.mode = a[0]
        elif cmd == "reg":
            agent = {"id": a[0], "skills": a[1].split(","), "capacity": int(a[2]),
                     "delay": int(a[3]), "cost": int(a[4])}
            self.agents[a[0]] = agent
            self.send({"type": "register", "time": int(a[5]) if len(a) > 5 else self.now, "agent": agent})
        elif cmd == "off":
            self.send({"type": "offline", "time": int(a[1]) if len(a) > 1 else self.now, "id": a[0]})
        elif cmd == "on":
            if a[0] not in self.agents:
                print("未知节点", a[0])
            else:
                self.send({"type": "register", "time": int(a[1]) if len(a) > 1 else self.now,
                           "agent": self.agents[a[0]]})
        elif cmd == "req":
            deps = [] if len(a) < 4 or a[3] == "-" else a[3].split(",")
            target = a[4] if len(a) > 4 and a[4] != "-" else None
            task = {"id": a[0], "skill": a[1], "deadline": int(a[2]), "deps": deps, "target": target}
            self.send({"type": "request", "time": int(a[5]) if len(a) > 5 else self.now, "task": task})
        elif cmd == "tick":
            event = {"type": "tick", "time": int(a[0])}
            if len(a) > 1:
                event["id"] = a[1]
            self.send(event)
        elif cmd == "done":
            self.send({"type": "done", "time": int(a[2]), "id": a[0], "agent": a[1]})
        elif cmd == "cancel":
            self.send({"type": "cancel", "time": int(a[1]) if len(a) > 1 else self.now, "id": a[0]})
        elif cmd == "snap":
            print(self.ch({"type": "snapshot"}))
        else:
            self.show(cmd)
        return True

    def show(self, cmd):
        snap = self.ch({"type": "snapshot"})
        load = {nid: 0 for nid in snap["online"]}
        for nid in snap["active"].values():
            load[nid] = load.get(nid, 0) + 1
        if cmd == "topo":
            for nid, agent in self.agents.items():
                online = "在线" if nid in snap["online"] else "离线"
                print(nid, online, "技能", ",".join(agent["skills"]),
                      "容量", agent["capacity"], "时延", agent["delay"], "成本", agent["cost"])
        elif cmd == "load":
            for nid, agent in self.agents.items():
                if nid in snap["online"]:
                    print(nid, f"{load[nid]}/{agent['capacity']}")
        elif cmd == "queue":
            print("等待队列", snap["waiting"])
        elif cmd == "path":
            for task, hops in self.routes.items():
                print(task, " -> ".join(f"{nid}@{t}" for t, nid in hops))
        elif cmd == "result":
            for t, op, task in self.results:
                print(t, op, task)


def main():
    console = Console()
    print("AgentSwitch 操作台，输入 help 查看命令")
    if len(sys.argv) > 1:
        for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
            print(">", line)
            console.run(line)
        console.ch.close()
        return
    while True:
        try:
            line = input("> ")
        except EOFError:
            break
        if not console.run(line):
            break
    console.ch.close()


if __name__ == "__main__":
    main()
