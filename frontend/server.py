"""AgentSwitch 本地操作台服务器。

只依赖 Python 3.12 标准库。运行：
    py -3.12 -B frontend/server.py

服务器直接复用项目根目录的 student.Switch：所有界面状态来自
Switch.snapshot() 和真实的 step(event) 事件日志。
"""

from __future__ import annotations

import argparse
import heapq
import json
import sys
import threading
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch

MODE_NAMES = ("static", "random", "round_robin", "least_load", "custom")
DEFAULT_NODES = (
    {"id": "A", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 2},
    {"id": "B", "skills": ["math"], "capacity": 2, "delay": 3, "cost": 5},
    {"id": "C", "skills": ["code"], "capacity": 1, "delay": 1, "cost": 1},
    {"id": "D", "skills": ["math", "code"], "capacity": 1, "delay": 4, "cost": 3},
)
MAX_LOG = 100
MAX_TASK_ROWS = 160


class Runtime:
    """在同一个 Switch 上推进事件，并像仿真器一样安排 done/tick 事件。"""

    def __init__(self):
        self.lock = threading.RLock()
        self._reset_locked()

    def reset(self):
        with self.lock:
            self._reset_locked()
            return self.state()

    def _reset_locked(self):
        self.switch = Switch()
        self.now = 0.0
        self._serial = 0
        self.task_serial = 0
        self.pending = []
        self.node_defs = {}
        self.tasks = {}
        self.log = []
        self.last_route = None
        self.last_found = None
        self.last_request_id = None
        for agent in DEFAULT_NODES:
            self._execute(
                {
                    "type": "register",
                    "time": 0,
                    "mode": "custom",
                    "agent": {
                        "id": agent["id"],
                        "skills": list(agent["skills"]),
                        "capacity": agent["capacity"],
                        "delay": agent["delay"],
                        "cost": agent["cost"],
                    },
                }
            )

    def _push(self, time, priority, event):
        self._serial += 1
        heapq.heappush(
            self.pending,
            (round(float(time), 6), priority, self._serial, event),
        )

    def _execute(self, event):
        etype = event["type"]
        if etype == "register":
            agent = event["agent"]
            self.node_defs[agent["id"]] = {
                "id": agent["id"],
                "skills": list(agent.get("skills") or []),
                "capacity": int(agent.get("capacity", 1)),
                "delay": agent.get("delay", 0),
                "cost": agent.get("cost", 0),
                "online": True,
            }
        elif etype == "offline":
            node = self.node_defs.get(event.get("id"))
            if node is not None:
                node["online"] = False
        elif etype == "request":
            task = event["task"]
            if task["id"] not in self.tasks:
                self.task_serial += 1
                self.tasks[task["id"]] = {
                    "id": task["id"],
                    "skill": task.get("skill"),
                    "deadline": task.get("deadline"),
                    "deps": list(task.get("deps") or ()),
                    "target": task.get("target"),
                    "mode": event.get("mode", "custom"),
                    "arrival": event.get("time", self.now),
                    "seq": self.task_serial,
                    "status": "waiting",
                    "node": None,
                    "started_at": None,
                    "finished_at": None,
                }

        actions = self.switch.step(event)
        self.now = max(self.now, float(event.get("time", self.now)))
        self._apply_actions(event, actions)
        self.log.append(
            {
                "time": event.get("time", self.now),
                "event": event,
                "actions": actions,
            }
        )
        if len(self.log) > MAX_LOG:
            self.log = self.log[-MAX_LOG:]
        self._reconcile()

        if etype == "request":
            task = self.tasks.get(event["task"]["id"])
            if (
                task is not None
                and task["status"] in ("waiting", "active")
                and task["deadline"] is not None
            ):
                self._push(
                    task["deadline"],
                    -1,
                    {
                        "type": "tick",
                        "time": task["deadline"],
                        "mode": "custom",
                        "id": task["id"],
                    },
                )
        return actions

    def _apply_actions(self, event, actions):
        event_time = float(event.get("time", self.now))
        for action in actions:
            op = action[0]
            if op == "start":
                task_id, node_id = action[1], action[2]
                task = self.tasks.get(task_id)
                node = self.node_defs.get(node_id)
                if task is None:
                    continue
                task["status"] = "active"
                task["node"] = node_id
                task["started_at"] = event_time
                delay = node.get("delay", 0) if node is not None else 0
                self._push(
                    event_time + delay,
                    0,
                    {
                        "type": "done",
                        "time": event_time + delay,
                        "mode": "custom",
                        "id": task_id,
                        "agent": node_id,
                    },
                )
                self.last_route = {
                    "task": task_id,
                    "skill": task["skill"],
                    "mode": task["mode"],
                    "target": task["target"],
                    "node": node_id,
                    "time": event_time,
                }
            elif op in ("result", "expire", "reject", "cancelled"):
                task = self.tasks.get(action[1])
                if task is None:
                    continue
                task["finished_at"] = event_time
                task["status"] = {
                    "result": "delivered",
                    "expire": "expired",
                    "reject": "rejected",
                    "cancelled": "cancelled",
                }[op]
            elif op == "found":
                self.last_found = list(action[1])

    def _reconcile(self):
        snapshot = self.switch.snapshot()
        active = snapshot.get("active", {})
        waiting = set(snapshot.get("waiting", []))
        for task_id, task in self.tasks.items():
            if task["status"] not in ("waiting", "active"):
                continue
            if task_id in active:
                task["status"] = "active"
                task["node"] = active[task_id]
            elif task_id in waiting:
                task["status"] = "waiting"
                task["node"] = None

    def _drain_until(self, target):
        target = float(target)
        while self.pending and self.pending[0][0] <= target:
            event_time, _, _, event = heapq.heappop(self.pending)
            if event["type"] == "tick":
                task = self.tasks.get(event.get("id"))
                if task is None or task["status"] not in ("waiting", "active"):
                    self.now = max(self.now, event_time)
                    continue
            elif event["type"] == "done":
                task = self.tasks.get(event.get("id"))
                if (
                    task is None
                    or task["status"] != "active"
                    or task.get("node") != event.get("agent")
                ):
                    self.now = max(self.now, event_time)
                    continue
            self.now = max(self.now, event_time)
            self._execute(event)
        if target > self.now:
            self.now = target

    def advance(self, seconds=1.0, next_event=False):
        with self.lock:
            if next_event:
                if not self.pending:
                    return self.state()
                target = max(self.now, self.pending[0][0])
            else:
                target = self.now + max(0.0, float(seconds))
            self._drain_until(target)
            return self.state()

    def _agent_payload(self, node):
        return {
            "id": node["id"],
            "skills": list(node["skills"]),
            "capacity": int(node["capacity"]),
            "delay": node["delay"],
            "cost": node["cost"],
        }

    def set_node(self, node_id, online=None, capacity=None):
        with self.lock:
            self._drain_until(self.now)
            node = self.node_defs.get(node_id)
            if node is None:
                raise ValueError(f"未知节点: {node_id}")
            if capacity is not None:
                capacity = int(capacity)
                if not 1 <= capacity <= 8:
                    raise ValueError("容量必须在 1 到 8 之间")
                node["capacity"] = capacity
            current = bool(node.get("online", False))
            if online is None:
                if current:
                    self._execute(
                        {
                            "type": "register",
                            "time": self.now,
                            "mode": "custom",
                            "agent": self._agent_payload(node),
                        }
                    )
            elif online and not current:
                self._execute(
                    {
                        "type": "register",
                        "time": self.now,
                        "mode": "custom",
                        "agent": self._agent_payload(node),
                    }
                )
            elif not online and current:
                self._execute(
                    {
                        "type": "offline",
                        "time": self.now,
                        "mode": "custom",
                        "id": node_id,
                    }
                )
            return self.state()

    def request(self, skill, allowance, mode="custom", target=None, deps=None):
        with self.lock:
            self._drain_until(self.now)
            if mode not in MODE_NAMES:
                raise ValueError("未知策略")
            skill = str(skill or "").strip()
            if not skill:
                raise ValueError("技能不能为空")
            allowance = float(allowance)
            if allowance <= 0:
                raise ValueError("允许完成时间必须大于 0")
            target = str(target).strip() if target else None
            if target == "":
                target = None
            if isinstance(deps, str):
                deps = [
                    item.strip()
                    for item in deps.replace("，", ",").split(",")
                    if item.strip()
                ]
            else:
                deps = [str(item) for item in (deps or []) if str(item)]
            task_id = f"T{self.task_serial + 1}"
            if task_id in self.tasks:
                raise ValueError(f"任务编号冲突: {task_id}")
            deadline = round(self.now + allowance, 6)
            self.last_request_id = task_id
            self._execute(
                {
                    "type": "request",
                    "time": self.now,
                    "mode": mode,
                    "task": {
                        "id": task_id,
                        "skill": skill,
                        "deadline": deadline,
                        "deps": deps,
                        "target": target,
                    },
                }
            )
            return self.state()

    def discover(self, skill, target=None):
        with self.lock:
            self._drain_until(self.now)
            self._execute(
                {
                    "type": "discover",
                    "time": self.now,
                    "mode": "custom",
                    "skill": str(skill or "").strip(),
                    "target": target or None,
                }
            )
            return self.state()

    def cancel(self, task_id):
        with self.lock:
            self._drain_until(self.now)
            self._execute(
                {
                    "type": "cancel",
                    "time": self.now,
                    "mode": "custom",
                    "id": task_id,
                }
            )
            return self.state()

    def state(self):
        with self.lock:
            snapshot = self.switch.snapshot()
            active = snapshot.get("active", {})
            busy = Counter(active.values())
            online = set(snapshot.get("online", []))
            nodes = []
            for node_id in sorted(self.node_defs):
                node = self.node_defs[node_id]
                nodes.append(
                    {
                        "id": node["id"],
                        "skills": list(node["skills"]),
                        "capacity": node["capacity"],
                        "delay": node["delay"],
                        "cost": node["cost"],
                        "online": node_id in online,
                        "busy": busy.get(node_id, 0),
                    }
                )
            tasks = [
                dict(task)
                for task in sorted(
                    self.tasks.values(),
                    key=lambda item: (item["arrival"], item["seq"]),
                )
            ]
            return {
                "now": round(self.now, 6),
                "snapshot": snapshot,
                "nodes": nodes,
                "tasks": tasks[-MAX_TASK_ROWS:],
                "events": list(self.log),
                "last_route": self.last_route,
                "last_found": self.last_found,
                "last_request_id": self.last_request_id,
                "pending_count": len(self.pending),
                "next_event_time": (
                    round(self.pending[0][0], 6) if self.pending else None
                ),
            }


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, runtime):
        super().__init__(address, handler)
        self.runtime = runtime


FRONTEND = Path(__file__).resolve().parent
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentSwitchConsole/1.0"

    def _send_json(self, payload, status=HTTPStatus.OK):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, filename, content_type):
        path = FRONTEND / filename
        if not path.is_file():
            self._send_json({"error": "静态文件不存在"}, HTTPStatus.NOT_FOUND)
            return
        raw = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            self._send_json(self.server.runtime.state())
            return
        entry = STATIC_FILES.get(path)
        if entry is not None:
            self._send_file(*entry)
            return
        self._send_json({"error": "未找到资源"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(payload, dict):
                raise ValueError("请求体必须是 JSON 对象")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._send_json({"error": f"JSON 无效: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        runtime = self.server.runtime
        try:
            if path == "/api/reset":
                result = runtime.reset()
            elif path == "/api/advance":
                result = runtime.advance(
                    seconds=payload.get("seconds", 1.0),
                    next_event=bool(payload.get("next", False)),
                )
            elif path == "/api/node":
                result = runtime.set_node(
                    payload.get("id"),
                    online=payload.get("online"),
                    capacity=payload.get("capacity"),
                )
            elif path == "/api/request":
                result = runtime.request(
                    skill=payload.get("skill"),
                    allowance=payload.get("allowance", 20),
                    mode=payload.get("mode", "custom"),
                    target=payload.get("target"),
                    deps=payload.get("deps"),
                )
            elif path == "/api/discover":
                result = runtime.discover(
                    skill=payload.get("skill"),
                    target=payload.get("target"),
                )
            elif path == "/api/cancel":
                result = runtime.cancel(payload.get("id"))
            else:
                self._send_json({"error": "未知接口"}, HTTPStatus.NOT_FOUND)
                return
        except (ValueError, TypeError, KeyError) as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        except Exception as exc:  # pragma: no cover - 调试期间保留错误信息
            self._send_json(
                {"error": f"服务器内部错误: {type(exc).__name__}: {exc}"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return
        self._send_json(result)


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 本地操作台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    runtime = Runtime()
    server = ConsoleServer((args.host, args.port), Handler, runtime)
    print(
        f"AgentSwitch 操作台: http://{args.host}:{server.server_port}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
