# -*- coding: utf-8 -*-
"""AgentSwitch 交互操作台（终端版）。

启动：python frontend/console.py
命令：
  register <id> <skill> <capacity> <delay> <cost>   注册节点
  offline <id>                                      节点下线
  request <id> <skill> <deadline> [target]          发起请求
  done <id> <agent>                                 回执到达
  cancel <id>                                       取消任务
  tick [time]                                       推进时钟并触发到期检查
  snapshot                                          查看当前状态
  quit                                              退出

状态与事件日志来自同一个 Switch 实例。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import Switch


def main():
    sw = Switch()
    now = 0
    mode = "custom"
    print("AgentSwitch 操作台。输入 help 查看命令，quit 退出。")
    while True:
        try:
            line = input(f"t={now}> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        try:
            if cmd == "quit":
                break
            if cmd == "help":
                print(__doc__)
                continue
            if cmd == "register":
                _, nid, skill, cap, delay, cost = parts
                e = {"type": "register", "time": now, "mode": mode,
                     "agent": {"id": nid, "skills": [skill], "capacity": int(cap),
                               "delay": int(delay), "cost": int(cost)}}
            elif cmd == "offline":
                e = {"type": "offline", "time": now, "mode": mode, "id": parts[1]}
            elif cmd == "request":
                _, tid, skill, deadline = parts[:4]
                target = parts[4] if len(parts) > 4 else None
                e = {"type": "request", "time": now, "mode": mode,
                     "task": {"id": tid, "skill": skill, "deadline": int(deadline),
                              "deps": [], "target": target}}
            elif cmd == "done":
                e = {"type": "done", "time": now, "mode": mode,
                     "id": parts[1], "agent": parts[2]}
            elif cmd == "cancel":
                e = {"type": "cancel", "time": now, "mode": mode, "id": parts[1]}
            elif cmd == "tick":
                now = int(parts[1]) if len(parts) > 1 else now + 1
                e = {"type": "tick", "time": now, "mode": mode}
            elif cmd == "snapshot":
                print("  snapshot:", sw.snapshot())
                continue
            elif cmd == "mode":
                mode = parts[1]
                continue
            else:
                print("  未知命令，输入 help 查看。")
                continue
            acts = sw.step(e)
            print(f"  {e['type']} -> {acts}")
            print("  snapshot:", sw.snapshot())
        except (ValueError, IndexError) as exc:
            print("  命令格式错误：", exc)


if __name__ == "__main__":
    main()
