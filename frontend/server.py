#!/usr/bin/env python3
"""AgentSwitch 本地操作台。

后端只驱动一个真实的 student.Switch：界面上的每个节点、会话和队列均来自
它的 snapshot；派发、改派、到期和交付均由 Switch.step 的真实动作产生。
"""
from __future__ import annotations

import argparse
import heapq
import json
import sys
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from student import Switch  # noqa: E402


MODES = ("custom", "static", "random", "round_robin", "least_load")

DEFAULT_NODES = (
    {"id": "A", "skills": ["math"], "capacity": 1, "delay": 1, "cost": 8},
    {"id": "B", "skills": ["math"], "capacity": 2, "delay": 4, "cost": 2},
    {"id": "C", "skills": ["code", "math"], "capacity": 2, "delay": 2, "cost": 5},
    {"id": "D", "skills": ["log", "code"], "capacity": 1, "delay": 3, "cost": 3},
)


class Engine:
    """用离散事件时钟包装一个 Switch；不复制其调度决策。"""

    def __init__(self, mode="custom"):
        self.mode = mode if mode in MODES else "custom"
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.clock = 0.0
        self.speed = 1.0
        self.running = True
        self._serial = 0
        self.heap = []
        self.nodes = {}
        self.tasks = {}
        self.routes = []
        self.logs = []
        self._log_seq = 0
        self._task_counter = 0
        self.running_tasks = {}
        self.switch = Switch()
        self.reset(self.mode)
        self.thread = threading.Thread(target=self._ticker, name="switch-clock", daemon=True)
        self.thread.start()

    # ---------- 离散事件时钟 ----------

    def reset(self, mode=None):
        with self.lock:
            if mode in MODES:
                self.mode = mode
            self.switch = Switch()
            self.clock = 0.0
            self._serial = 0
            self.heap = []
            self.nodes = {node["id"]: dict(node, online=True) for node in DEFAULT_NODES}
            self.tasks = {}
            self.routes = []
            self.logs = []
            self._log_seq = 0
            self._task_counter = 0
            self.running_tasks = {}
            for node in self.nodes.values():
                data = {key: node[key] for key in ("id", "skills", "capacity", "delay", "cost")}
                self._schedule(0.0, 1, {"type": "register", "time": 0.0, "agent": data})
            self._advance_to(0.0)
            self.running = True

    def _schedule(self, when, priority, event):
        self._serial += 1
        heapq.heappush(self.heap, (float(when), priority, self._serial, event))

    def _advance_to(self, target):
        while self.heap and self.heap[0][0] <= target:
            when, _, _, event = heapq.heappop(self.heap)
            self.clock = max(self.clock, when)
            self._process(event)
        self.clock = max(self.clock, float(target))

    def _ticker(self):
        previous = time.monotonic()
        while not self.stop.wait(0.06):
            with self.lock:
                if not self.running:
                    previous = time.monotonic()
                    continue
                now = time.monotonic()
                elapsed = min(0.25, now - previous)
                previous = now
                self._advance_to(self.clock + elapsed * self.speed)

    def _process(self, event):
        kind, when = event["type"], event["time"]
        if kind == "offline":
            self.running_tasks = {
                task_id: attempt
                for task_id, attempt in self.running_tasks.items()
                if attempt[0] != event["id"]
            }
            for task in self.tasks.values():
                if task["status"] == "active" and task["agent"] == event["id"]:
                    task["status"] = "queued"
                    task["agent"] = None
                    task["note"] = "执行节点离线，回到等待队列"
        elif kind == "tick" and event.get("id") not in self.switch.live:
            return
        elif kind == "done":
            expected = self.running_tasks.get(event["id"])
            if expected != (event["agent"], when):
                return
        actions = self.switch.step(dict(event, mode=self.mode))
        self._apply_actions(actions, when)
        self._log_seq += 1
        self.logs.append(
            {"n": self._log_seq, "time": round(when, 3), "type": kind, "event": event, "actions": actions}
        )
        if len(self.logs) > 240:
            self.logs = self.logs[-240:]

    def _apply_actions(self, actions, when):
        for action in actions:
            op, task_id = action[0], action[1]
            if op == "found":
                continue
            task = self.tasks.get(task_id)
            if op == "start":
                agent = action[2]
                node = self.nodes[agent]
                finish = when + node["delay"]
                self.running_tasks[task_id] = (agent, finish)
                self._schedule(
                    finish, 0, {"type": "done", "time": finish, "id": task_id, "agent": agent}
                )
                if task is not None:
                    task["status"] = "active"
                    task["agent"] = agent
                    task["attempts"] += 1
                    task["started"] = when
                    task["finished"] = None
                    task["note"] = f"第 {task['attempts']} 次派发"
                self.routes.append(
                    {"time": when, "task": task_id, "node": agent, "attempt": task["attempts"] if task else None}
                )
                if len(self.routes) > 80:
                    self.routes = self.routes[-80:]
            elif op == "result":
                self.running_tasks.pop(task_id, None)
                if task is not None:
                    task["status"] = "success"
                    task["finished"] = when
                    task["note"] = "回执与当前执行者匹配，交付一次"
            elif op == "expire":
                self.running_tasks.pop(task_id, None)
                if task is not None:
                    task["status"] = "expired"
                    task["finished"] = when
                    task["note"] = "到达截止时刻，未能交付"
            elif op == "cancelled":
                self.running_tasks.pop(task_id, None)
                if task is not None:
                    task["status"] = "cancelled"
                    task["finished"] = when
                    task["note"] = "请求方撤销任务"
            elif op == "reject":
                if task is not None:
                    task["status"] = "rejected"
                    task["finished"] = when
                    task["note"] = "没有在线的能力匹配节点"

    # ---------- 外部输入 ----------

    def submit_request(self, payload):
        with self.lock:
            skill = str(payload.get("skill", "")).strip()
            task_id = str(payload.get("id", "")).strip()
            if not skill:
                raise ValueError("请选择或填写能力")
            if not task_id:
                raise ValueError("任务编号不能为空")
            if len(task_id) > 32 or len(skill) > 32:
                raise ValueError("任务编号或能力名称过长")
            if task_id in self.tasks:
                raise ValueError(f"任务编号 {task_id} 已存在，重复编号不会再次派发")
            try:
                allowed = float(payload.get("allowed", 20))
            except (TypeError, ValueError) as exc:
                raise ValueError("允许时长必须是正数") from exc
            if not (0 < allowed <= 3600):
                raise ValueError("允许时长应在 0 到 3600 秒之间")
            target = payload.get("target") or None
            if target is not None and str(target) not in self.nodes:
                raise ValueError(f"目标节点 {target} 不存在")
            deps = payload.get("deps") or []
            if isinstance(deps, str):
                deps = [x.strip() for x in deps.replace("，", ",").split(",") if x.strip()]
            deps = [str(x) for x in deps]
            if len(deps) > 16:
                raise ValueError("前驱任务数量过多")
            now = self.clock
            deadline = now + allowed
            data = {
                "id": task_id,
                "skill": skill,
                "deadline": deadline,
                "deps": deps,
                "target": target,
            }
            self.tasks[task_id] = {
                "id": task_id,
                "skill": skill,
                "arrived": now,
                "deadline": deadline,
                "window": allowed,
                "deps": deps,
                "target": target,
                "status": "pending",
                "agent": None,
                "attempts": 0,
                "started": None,
                "finished": None,
                "note": "等待交换机处理",
            }
            self._schedule(deadline, -1, {"type": "tick", "time": deadline, "id": task_id})
            self._schedule(now, 1, {"type": "request", "time": now, "task": data})
            self._advance_to(now)

    def set_node(self, node_id, online):
        with self.lock:
            if node_id not in self.nodes:
                raise ValueError("节点不存在")
            node = self.nodes[node_id]
            if bool(online) == node["online"]:
                return
            now = self.clock
            node["online"] = bool(online)
            if online:
                data = {key: node[key] for key in ("id", "skills", "capacity", "delay", "cost")}
                self._schedule(now, 1, {"type": "register", "time": now, "agent": data})
            else:
                self._schedule(now, 1, {"type": "offline", "time": now, "id": node_id})
            self._advance_to(now)

    def control(self, action, value=None):
        with self.lock:
            if action == "pause":
                self.running = False
            elif action == "play":
                self.running = True
            elif action == "speed":
                try:
                    speed = float(value)
                except (TypeError, ValueError) as exc:
                    raise ValueError("速度无效") from exc
                self.speed = min(4.0, max(0.25, speed))
            elif action == "step":
                self.running = False
                if self.heap:
                    target = max(self.clock + 0.001, min(self.heap[0][0], self.clock + 5.0))
                    self._advance_to(target)
                else:
                    self._advance_to(self.clock + 1.0)
            elif action == "reset":
                self.reset(value if value in MODES else self.mode)
                return
            else:
                raise ValueError("不支持的控制操作")

    # ---------- 视图 ----------

    def state(self):
        with self.lock:
            snapshot = self.switch.snapshot()
            active_by_node = {}
            for task_id, node_id in snapshot["active"].items():
                active_by_node.setdefault(node_id, []).append(task_id)
            nodes = []
            for node in self.nodes.values():
                nodes.append(
                    {
                        **{key: node[key] for key in ("id", "skills", "capacity", "delay", "cost", "online")},
                        "busy": len(active_by_node.get(node["id"], [])),
                        "tasks": sorted(active_by_node.get(node["id"], [])),
                    }
                )
            tasks = []
            for task in self.tasks.values():
                item = dict(task)
                item["status"] = (
                    "active" if task["id"] in snapshot["active"] else item["status"]
                )
                tasks.append(item)
            successes = [t for t in tasks if t["status"] == "success"]
            counts = {}
            for task in tasks:
                counts[task["status"]] = counts.get(task["status"], 0) + 1
            delivered = [max(0.0, t["finished"] - t["arrived"]) for t in successes]
            normalized = [d / max(t["window"], 1e-9) for d, t in zip(delivered, successes)]
            metrics = {
                "total": len(tasks),
                "success": len(successes),
                "successRate": round(100 * len(successes) / len(tasks), 1) if tasks else 0.0,
                "active": len(snapshot["active"]),
                "waiting": len(snapshot["waiting"]),
                "dispatches": self.switch.dispatches,
                "totalCost": round(float(self.switch.total_cost), 2),
                "avgDelay": round(sum(delivered) / len(delivered), 3) if delivered else None,
                "avgNormalized": round(sum(normalized) / len(normalized), 3) if normalized else None,
                "counts": counts,
            }
            return {
                "clock": round(self.clock, 3),
                "running": self.running,
                "speed": self.speed,
                "mode": self.mode,
                "snapshot": snapshot,
                "nodes": nodes,
                "metrics": metrics,
                "tasks": tasks,
                "routes": self.routes[-24:],
                "logs": self.logs[-80:],
                "nextTask": f"T{self._next_number()}",
                "defaultNodes": list(DEFAULT_NODES),
            }

    def _next_number(self):
        used = set(self.tasks)
        n = len(self.tasks) + 1
        while f"T{n}" in used:
            n += 1
        return n


ENGINE = Engine()


class Handler(SimpleHTTPRequestHandler):
    server_version = "AgentSwitchConsole/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def log_message(self, format, *args):
        # 控制台保持安静；--verbose 时再打开。
        if getattr(self.server, "verbose", False):
            super().log_message(format, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            self._json(200, ENGINE.state())
        elif path in ("/", "/index.html", "/style.css", "/app.js"):
            # 仅开放操作台需要的三个静态文件，不暴露同目录的服务端源码。
            self.path = "/index.html" if path == "/" else path
            super().do_GET()
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self._json(404, {"ok": False, "error": "资源不存在"})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 65536:
                raise ValueError("请求体过大")
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8"))
            if path == "/api/request":
                ENGINE.submit_request(payload)
            elif path == "/api/node":
                ENGINE.set_node(str(payload.get("id", "")), bool(payload.get("online")))
            elif path == "/api/control":
                ENGINE.control(str(payload.get("action", "")), payload.get("value"))
            elif path == "/api/reset":
                ENGINE.reset(payload.get("mode") if payload.get("mode") in MODES else None)
            else:
                self._json(404, {"ok": False, "error": "未知接口"})
                return
            self._json(200, {"ok": True, "state": ENGINE.state()})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:  # 开发期返回可诊断信息，不让接口挂起。
            self._json(500, {"ok": False, "error": f"操作台内部错误：{exc}"})


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 本地网页操作台")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        raise SystemExit(f"无法监听 127.0.0.1:{args.port}：{exc}") from exc
    server.daemon_threads = True
    server.verbose = args.verbose
    url = f"http://127.0.0.1:{args.port}/"
    print(f"AgentSwitch 操作台已启动：{url}")
    print("按 Ctrl+C 停止。")
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("\n正在停止。")
    finally:
        ENGINE.stop.set()
        ENGINE.running = False
        server.server_close()


if __name__ == "__main__":
    main()
