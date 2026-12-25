"""用真实 Switch 实例运行的交互式终端操作台。"""

import argparse
import heapq
import shlex
import sys
from itertools import count
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from student import Switch


MODES = ("static", "random", "round_robin", "least_load", "custom")
HELP_TEXT = """命令：
  register <id> <skill[,skill...]> <capacity> <delay秒> <cost>
  discover <skill> [target]
  request <task-id> <skill> <绝对deadline秒> [dep[,dep...或-]] [target或-]
  offline <id>
  cancel <task-id>
  advance <秒数>
  show
  help
  quit
"""


class OperatorConsole:
    def __init__(self, mode="custom"):
        self.switch = Switch()
        self.mode = mode
        self.now = 0.0
        self.nodes = {}
        self.events = []
        self._sequence = count()
        self._attempts = {}
        self.history = []

    def handle(self, event):
        event = dict(event, time=self.now, mode=self.mode)
        if event["type"] == "register":
            agent = event["agent"]
            self.nodes[agent["id"]] = dict(agent)
        elif event["type"] == "offline":
            for task_id, agent_id in self.switch.snapshot()["active"].items():
                if agent_id == event["id"]:
                    self._attempts[task_id] = self._attempts.get(task_id, 0) + 1
            self.nodes.pop(event["id"], None)
        elif event["type"] == "request":
            task = event["task"]
            heapq.heappush(
                self.events,
                (
                    task["deadline"],
                    -1,
                    next(self._sequence),
                    {"type": "tick", "id": task["id"]},
                    None,
                ),
            )

        actions = self.switch.step(event)
        self._record(event, actions)
        self._schedule_completions(actions)
        return actions

    def _record(self, event, actions):
        self.history.append(
            {"time": self.now, "event": event, "actions": actions}
        )
        self.history = self.history[-100:]

    def _schedule_completions(self, actions):
        for action in actions:
            if action[0] != "start":
                continue
            task_id, agent_id = action[1], action[2]
            node = self.nodes[agent_id]
            attempt = self._attempts.get(task_id, 0) + 1
            self._attempts[task_id] = attempt
            event = {
                "type": "done",
                "id": task_id,
                "agent": agent_id,
            }
            heapq.heappush(
                self.events,
                (
                    self.now + node["delay"],
                    0,
                    next(self._sequence),
                    event,
                    attempt,
                ),
            )

    def advance(self, seconds):
        if seconds < 0:
            raise ValueError("推进时间不能为负数")
        target = self.now + seconds
        processed = 0
        while self.events and self.events[0][0] <= target:
            time, _, _, event, attempt = heapq.heappop(self.events)
            if (
                event["type"] == "done"
                and attempt != self._attempts.get(event["id"])
            ):
                continue
            self.now = time
            event = dict(event, time=self.now, mode=self.mode)
            actions = self.switch.step(event)
            self._record(event, actions)
            self._schedule_completions(actions)
            processed += 1
        self.now = target
        return processed

    def show(self):
        snapshot = self.switch.snapshot()
        print(
            "时间={:.2f} 策略={}".format(self.now, self.mode),
            "在线节点={}".format(snapshot["online"]),
            "等待队列={}".format(snapshot["waiting"]),
            "执行中={}".format(snapshot["active"]),
            sep="\n",
        )
        print("最近动作：")
        for item in self.history[-10:]:
            if item["actions"]:
                print(
                    "  t={:.2f} {} -> {}".format(
                        item["time"], item["event"]["type"], item["actions"]
                    )
                )

    def execute(self, line):
        parts = shlex.split(line)
        if not parts:
            return True
        command, *args = parts

        if command in ("quit", "exit"):
            return False
        if command == "help":
            print(HELP_TEXT)
        elif command == "show":
            self.show()
        elif command == "register":
            if len(args) != 5:
                raise ValueError("用法: register <id> <skills> <capacity> <delay> <cost>")
            agent_id, skills, capacity, delay, cost = args
            actions = self.handle(
                {
                    "type": "register",
                    "agent": {
                        "id": agent_id,
                        "skills": skills.split(","),
                        "capacity": int(capacity),
                        "delay": float(delay),
                        "cost": float(cost),
                    },
                }
            )
            print("注册完成；动作：", actions)
        elif command == "discover":
            if len(args) not in (1, 2):
                raise ValueError("用法: discover <skill> [target]")
            event = {"type": "discover", "skill": args[0]}
            if len(args) == 2 and args[1] != "-":
                event["target"] = args[1]
            print(self.handle(event))
        elif command == "request":
            if len(args) < 3 or len(args) > 5:
                raise ValueError(
                    "用法: request <task-id> <skill> <绝对deadline> [deps或-] [target或-]"
                )
            task_id, skill, deadline = args[:3]
            deadline = float(deadline)
            if deadline <= self.now:
                raise ValueError("deadline 必须晚于当前仿真时钟")
            deps = args[3].split(",") if len(args) >= 4 and args[3] != "-" else []
            target = args[4] if len(args) == 5 and args[4] != "-" else None
            task = {
                "id": task_id,
                "skill": skill,
                "deadline": deadline,
                "deps": deps,
                "target": target,
            }
            print("动作：", self.handle({"type": "request", "task": task}))
        elif command == "offline":
            if len(args) != 1:
                raise ValueError("用法: offline <id>")
            print("动作：", self.handle({"type": "offline", "id": args[0]}))
        elif command == "cancel":
            if len(args) != 1:
                raise ValueError("用法: cancel <task-id>")
            print("动作：", self.handle({"type": "cancel", "id": args[0]}))
        elif command == "advance":
            if len(args) != 1:
                raise ValueError("用法: advance <秒数>")
            processed = self.advance(float(args[0]))
            print("处理 {} 个定时事件。".format(processed))
            self.show()
        else:
            raise ValueError("未知命令 {!r}；输入 help 查看用法".format(command))
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, default="custom")
    args = parser.parse_args()
    console = OperatorConsole(args.mode)
    print("AgentSwitch 操作台。输入 help 查看命令，quit 退出。")
    while True:
        try:
            line = input("switch> ")
        except EOFError:
            break
        try:
            if not console.execute(line):
                break
        except ValueError as error:
            print("输入错误：{}".format(error))


if __name__ == "__main__":
    main()
