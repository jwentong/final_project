#!/usr/bin/env python3
"""AgentSwitch 本地操作台服务器。

运行方式（在仓库根目录）：
    python frontend/server.py

浏览器打开 http://127.0.0.1:8000 。所有任务、节点上下线与调度都通过同一个
student.Switch 实例完成；操作台读取它的 snapshot() 与真实事件日志。
"""
from __future__ import annotations

import argparse
import heapq
import json
import sys
import threading
import time
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402

FRONTEND_DIR = Path(__file__).resolve().parent
VALID_MODES = ("static", "random", "round_robin", "least_load", "custom")
DEFAULT_NODES = [
    {"id": "A", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 6},
    {"id": "B", "skills": ["math"], "capacity": 1, "delay": 5, "cost": 2},
    {"id": "C", "skills": ["code"], "capacity": 2, "delay": 3, "cost": 3},
    {"id": "D", "skills": ["math", "code"], "capacity": 1, "delay": 4, "cost": 4},
]


class Engine:
    """事件引擎：把 UI 动作变成协议事件，调用 Switch 并用快照刷新状态。"""

    def __init__(self, node_specs=None):
        self.lock = threading.RLock()
        self._node_specs = [dict(spec) for spec in (node_specs or DEFAULT_NODES)]
        self.mode = "custom"
        self.auto = True
        self.speed = 2.0
        self._reset_locked()

    # ------------------------------------------------------------------
    # 基础状态
    # ------------------------------------------------------------------
    def _reset_locked(self):
        self.switch = Switch()
        self.tasks = {}
        self.running = {}
        self.live = set()
        self.heap = []
        self.serial = 0
        self.now = 0.0
        self.next_task = 1
        self._task_seq = 0
        self.logs = []
        self.snapshot = {"online": [], "waiting": [], "active": {}}
        self.nodes = {}
        for spec in self._node_specs:
            self.nodes[spec["id"]] = {
                "id": spec["id"],
                "skills": list(spec.get("skills", [])),
                "capacity": spec.get("capacity", 1),
                "delay": spec.get("delay", 0),
                "cost": spec.get("cost", 0),
                "online": False,
            }
        for node in sorted(self.nodes.values(), key=lambda item: item["id"]):
            self._push_event(0.0, "register", 1, agent=self._agent_payload(node))
        self._process_until(0.0)

    def _agent_payload(self, node):
        return {
            "id": node["id"],
            "skills": list(node["skills"]),
            "capacity": node["capacity"],
            "delay": node["delay"],
            "cost": node["cost"],
        }

    # ------------------------------------------------------------------
    # 事件队列
    # ------------------------------------------------------------------
    def _push_event(self, when, kind, priority, **fields):
        self.serial += 1
        event = {"type": kind, "time": when, "mode": self.mode, **fields}
        heapq.heappush(self.heap, (when, priority, self.serial, event))
        return event

    def _process_until(self, target):
        """按时间、优先级和入队序号推进仿真，处理所有到期事件。"""
        if target < self.now:
            target = self.now
        while self.heap and self.heap[0][0] <= target:
            when, _priority, _serial, event = heapq.heappop(self.heap)
            if when > self.now:
                self.now = when
            kind = event.get("type")
            if kind == "done":
                task_id = event.get("id")
                if self.running.get(task_id) != (event.get("agent"), when):
                    continue
            elif kind == "tick":
                if event.get("id") not in self.live:
                    continue
            self._send_event(event)
        if target > self.now:
            self.now = target

    def _send_event(self, event):
        kind = event.get("type")
        # 操作台允许在线切换策略；所有事件统一使用当前策略，避免旧队列沿用旧模式。
        event["mode"] = self.mode
        if kind == "request":
            self._create_task(event["task"], event["time"])
        if kind == "offline":
            self._drop_running_on(event.get("id"))
        actions = self.switch.step(event)
        if not isinstance(actions, list):
            actions = []
        self._log_event(event, actions)
        self._apply_actions(event, actions)
        self._sync_from_snapshot()
        if kind == "request":
            task_id = event["task"]["id"]
            # 只有被接纳的任务才需要到期 tick；被 reject 的任务已经结束。
            if task_id in self.live:
                self._push_event(self.tasks[task_id]["deadline"], "tick", -1, id=task_id)

    def _create_task(self, task_data, arrival):
        task_id = task_data["id"]
        self._task_seq += 1
        self.tasks[task_id] = {
            "id": task_id,
            "skill": task_data.get("skill"),
            "arrival": arrival,
            "deadline": task_data.get("deadline"),
            "deps": list(task_data.get("deps") or []),
            "target": task_data.get("target"),
            "seq": self._task_seq,
            "status": "waiting",
            "node": None,
            "finish_at": None,
            "finished_at": None,
            "dispatches": 0,
            "cost": 0.0,
        }

    # ------------------------------------------------------------------
    # 动作应用与状态同步
    # ------------------------------------------------------------------
    def _drop_running_on(self, node_id):
        for task_id, (executing, _finish) in list(self.running.items()):
            if executing == node_id:
                self.running.pop(task_id, None)

    def _apply_actions(self, event, actions):
        now = event.get("time", self.now)
        for action in actions:
            if not isinstance(action, list) or not action:
                continue
            op = action[0]
            if op == "start" and len(action) >= 3:
                task_id, node_id = action[1], action[2]
                record = self.tasks.get(task_id)
                node = self.nodes.get(node_id)
                if record is None or node is None:
                    continue
                finish = now + node["delay"]
                record["node"] = node_id
                record["dispatches"] += 1
                record["cost"] += node["cost"]
                record["finish_at"] = finish
                record["status"] = "active"
                self.running[task_id] = (node_id, finish)
                self._push_event(finish, "done", 0, id=task_id, agent=node_id)
            elif op in ("result", "expire", "reject", "cancelled") and len(action) >= 2:
                task_id = action[1]
                record = self.tasks.get(task_id)
                if record is None:
                    continue
                status = {
                    "result": "completed",
                    "expire": "expired",
                    "reject": "rejected",
                    "cancelled": "cancelled",
                }[op]
                record["status"] = status
                record["finished_at"] = now
                record["finish_at"] = None
                self.running.pop(task_id, None)
            # found 只需要写日志，不改变资源。

    def _sync_from_snapshot(self):
        self.snapshot = self.switch.snapshot()
        online = set(self.snapshot.get("online", []))
        for node_id, node in self.nodes.items():
            node["online"] = node_id in online
        waiting = set(self.snapshot.get("waiting", []))
        active = self.snapshot.get("active", {})
        self.live = waiting | set(active)
        for task_id, record in self.tasks.items():
            if task_id in active:
                record["status"] = "active"
                record["node"] = active[task_id]
                finish = self.running.get(task_id)
                record["finish_at"] = finish[1] if finish else None
            elif task_id in waiting:
                record["status"] = "waiting"
                record["node"] = None
                record["finish_at"] = None

    # ------------------------------------------------------------------
    # 日志与导出
    # ------------------------------------------------------------------
    @staticmethod
    def _event_summary(event):
        kind = event.get("type")
        if kind == "register":
            agent = event.get("agent", {})
            return f"register {agent.get('id')} skills={agent.get('skills')} cap={agent.get('capacity')}"
        if kind == "offline":
            return f"offline {event.get('id')}"
        if kind == "discover":
            return f"discover skill={event.get('skill')} target={event.get('target')}"
        if kind == "request":
            task = event.get("task", {})
            return (f"request {task.get('id')} skill={task.get('skill')} "
                    f"deadline={task.get('deadline')} target={task.get('target')}")
        if kind == "done":
            return f"done {event.get('id')} agent={event.get('agent')}"
        if kind == "cancel":
            return f"cancel {event.get('id')}"
        if kind == "tick":
            return f"tick {event.get('id')}"
        return str(kind)

    def _log_event(self, event, actions):
        self.logs.append({
            "time": round(event.get("time", 0.0), 3),
            "type": event.get("type"),
            "summary": self._event_summary(event),
            "actions": actions,
        })
        if len(self.logs) > 300:
            del self.logs[: len(self.logs) - 300]

    def state(self):
        with self.lock:
            active = self.snapshot.get("active", {})
            loads = {}
            for node_id in active.values():
                loads[node_id] = loads.get(node_id, 0) + 1
            nodes = []
            for node_id in sorted(self.nodes):
                node = self.nodes[node_id]
                nodes.append({
                    "id": node_id,
                    "skills": list(node["skills"]),
                    "capacity": node["capacity"],
                    "delay": node["delay"],
                    "cost": node["cost"],
                    "online": node["online"],
                    "load": loads.get(node_id, 0),
                })
            tasks = sorted(self.tasks.values(), key=lambda item: item["seq"])
            terminal = [t for t in tasks if t["status"] in
                        ("completed", "rejected", "expired", "cancelled")]
            terminal.sort(key=lambda item: (item["finished_at"] or 0, item["seq"]), reverse=True)
            completed = [t for t in tasks if t["status"] == "completed"]
            total_cost = sum(t["cost"] for t in tasks)
            latencies = [t["finished_at"] - t["arrival"] for t in completed
                         if t["finished_at"] is not None]
            metrics = {
                "requests": len(tasks),
                "completed": len(completed),
                "rejected": sum(1 for t in tasks if t["status"] == "rejected"),
                "expired": sum(1 for t in tasks if t["status"] == "expired"),
                "cancelled": sum(1 for t in tasks if t["status"] == "cancelled"),
                "waiting": len(self.snapshot.get("waiting", [])),
                "active": len(active),
                "online": len(self.snapshot.get("online", [])),
                "total_cost": round(total_cost, 3),
                "cost_per_success": round(total_cost / len(completed), 3) if completed else None,
                "avg_service_latency": round(sum(latencies) / len(latencies), 3) if latencies else None,
            }
            skills = sorted({skill for node in self.nodes.values() for skill in node["skills"]})
            snapshot = {
                "online": list(self.snapshot.get("online", [])),
                "waiting": list(self.snapshot.get("waiting", [])),
                "active": dict(active),
            }
            return {
                "time": round(self.now, 3),
                "auto": self.auto,
                "speed": self.speed,
                "mode": self.mode,
                "snapshot": snapshot,
                "nodes": nodes,
                "tasks": tasks,
                "results": terminal,
                "logs": self.logs[-160:],
                "metrics": metrics,
                "skills": skills,
            }

    # ------------------------------------------------------------------
    # 外部操作
    # ------------------------------------------------------------------
    def reset(self):
        with self.lock:
            self._reset_locked()
            return self.state()

    def set_auto(self, value):
        with self.lock:
            self._process_until(self.now)
            self.auto = bool(value)
            return self.state()

    def set_speed(self, value):
        with self.lock:
            self.speed = max(0.25, min(20.0, float(value)))
            return self.state()

    def set_mode(self, mode):
        with self.lock:
            if mode not in VALID_MODES:
                raise ValueError("未知策略")
            self._process_until(self.now)
            self.mode = mode
            return self.state()

    def advance(self, seconds):
        with self.lock:
            self._process_until(self.now + max(0.0, float(seconds)))
            return self.state()

    def auto_step(self, real_dt):
        with self.lock:
            if self.auto:
                self._process_until(self.now + max(0.0, float(real_dt)) * self.speed)

    def request(self, skill, deadline_offset, target=None, deps=None):
        with self.lock:
            self._process_until(self.now)
            if not skill:
                raise ValueError("请选择任务能力")
            try:
                offset = float(deadline_offset)
            except (TypeError, ValueError) as exc:
                raise ValueError("截止时间必须是数字") from exc
            if offset <= 0:
                raise ValueError("允许时长必须大于 0")
            if target in ("", None):
                target = None
            elif target not in self.nodes:
                raise ValueError("目标节点不存在")
            if isinstance(deps, str):
                dep_list = [part.strip() for part in deps.split(",") if part.strip()]
            elif deps:
                dep_list = [str(part).strip() for part in deps if str(part).strip()]
            else:
                dep_list = []
            unknown = [dep for dep in dep_list if dep not in self.tasks]
            if unknown:
                raise ValueError("未知前驱任务: " + ", ".join(unknown))
            task_id = f"T{self.next_task}"
            self.next_task += 1
            task = {
                "id": task_id,
                "skill": skill,
                "deadline": round(self.now + offset, 3),
                "deps": dep_list,
                "target": target,
            }
            self._push_event(self.now, "request", 1, task=task)
            self._process_until(self.now)
            return self.state()

    def update_node(self, node_id, online=None, capacity=None):
        with self.lock:
            self._process_until(self.now)
            if node_id not in self.nodes:
                raise ValueError("节点不存在")
            node = self.nodes[node_id]
            if capacity is not None:
                try:
                    new_capacity = int(capacity)
                except (TypeError, ValueError) as exc:
                    raise ValueError("容量必须是整数") from exc
                if new_capacity < 1 or new_capacity > 64:
                    raise ValueError("容量必须在 1 到 64 之间")
                node["capacity"] = new_capacity
            current_online = node_id in self.snapshot.get("online", [])
            target_online = current_online if online is None else bool(online)
            if target_online and not current_online:
                self._push_event(self.now, "register", 1, agent=self._agent_payload(node))
            elif not target_online and current_online:
                self._push_event(self.now, "offline", 1, id=node_id)
            elif target_online and current_online and capacity is not None:
                # 在线上节点重注册：更新容量并保留占用。
                self._push_event(self.now, "register", 1, agent=self._agent_payload(node))
            self._process_until(self.now)
            return self.state()

    def cancel(self, task_id):
        with self.lock:
            self._process_until(self.now)
            if task_id not in self.live:
                return self.state()
            self._push_event(self.now, "cancel", 1, id=task_id)
            self._process_until(self.now)
            return self.state()


# ----------------------------------------------------------------------
# HTTP 层
# ----------------------------------------------------------------------
ENGINE = None


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def log_message(self, fmt, *args):
        # 保持终端安静；API 错误另由前端提示。
        return

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("请求体不是合法 JSON") from exc

    def do_GET(self):
        if self.path.split("?")[0] == "/api/state":
            self._json(ENGINE.state())
            return
        if self.path.split("?")[0] == "/api/":
            self._json({"ok": True, "service": "AgentSwitch"})
            return
        super().do_GET()

    def do_POST(self):
        route = self.path.split("?")[0]
        try:
            data = self._body()
            if route == "/api/reset":
                state = ENGINE.reset()
            elif route == "/api/request":
                state = ENGINE.request(
                    data.get("skill"),
                    data.get("deadline", 30),
                    data.get("target"),
                    data.get("deps"),
                )
            elif route == "/api/node":
                state = ENGINE.update_node(
                    data.get("id"),
                    data.get("online"),
                    data.get("capacity"),
                )
            elif route == "/api/cancel":
                state = ENGINE.cancel(data.get("id"))
            elif route == "/api/clock":
                if "auto" in data:
                    state = ENGINE.set_auto(data["auto"])
                elif "speed" in data:
                    state = ENGINE.set_speed(data["speed"])
                elif "advance" in data:
                    state = ENGINE.advance(data["advance"])
                else:
                    state = ENGINE.state()
            elif route == "/api/mode":
                state = ENGINE.set_mode(data.get("mode"))
            else:
                self._json({"error": "未知接口"}, 404)
                return
            self._json(state)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:  # 保证浏览器得到可读错误，同时保留终端诊断。
            traceback.print_exc()
            self._json({"error": f"服务器错误: {exc}"}, 500)


def auto_driver(engine, stop_event):
    last = time.monotonic()
    while not stop_event.wait(0.1):
        now = time.monotonic()
        dt = min(0.5, now - last)
        last = now
        try:
            engine.auto_step(dt)
        except Exception:
            traceback.print_exc()


def main():
    global ENGINE
    parser = argparse.ArgumentParser(description="AgentSwitch 本地操作台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    ENGINE = Engine()
    stop = threading.Event()
    threading.Thread(target=auto_driver, args=(ENGINE, stop), daemon=True).start()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"AgentSwitch 操作台已启动：{url}", flush=True)
    print("按 Ctrl+C 停止。任务与节点都直接驱动 student.Switch。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
