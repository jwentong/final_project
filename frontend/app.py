#!/usr/bin/env python3
"""AgentSwitch local web console.

Run from the project root:
    python frontend/app.py [--port 8000] [--host 127.0.0.1]

The server keeps one real ``student.Switch`` instance per browser session and
uses its ``step()`` / ``snapshot()`` results plus the real event log to drive
the topology, queue, active sessions and result panels.
"""
import argparse
import heapq
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import student  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent


class Session:
    """One live Switch plus the discrete-event clock used by the console."""

    def __init__(self):
        self.lock = threading.RLock()
        self.reset(load_demo=True)

    # ------------------------------------------------------------- lifecycle
    def reset(self, load_demo=True):
        with self.lock:
            self.switch = student.Switch()
            self.mode = "custom"
            self.now = 0
            self.pending = []
            self.serial = 0
            self.agent_defs = {}
            self.tasks = {}
            self.results = []
            self.log = []
            self.cost_total = 0.0
            self.counts = {"done": 0, "expired": 0, "rejected": 0, "cancelled": 0}
            self.last_actions = []
            self.last_event = None
            self.found = None
            self.busy_time = {}
            self.cap_time = {}
            self.last_snapshot = {"online": [], "waiting": [], "active": {}}
            self.last_time = 0
            if load_demo:
                self._load_demo()
            return self.state()

    def _load_demo(self):
        demo_nodes = [
            {"id": "A", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 6},
            {"id": "B", "skills": ["math"], "capacity": 1, "delay": 5, "cost": 2},
            {"id": "C", "skills": ["log"], "capacity": 2, "delay": 3, "cost": 3},
            {"id": "D", "skills": ["log"], "capacity": 1, "delay": 6, "cost": 1},
            {"id": "E", "skills": ["code"], "capacity": 2, "delay": 4, "cost": 5},
        ]
        for node in demo_nodes:
            self.user_event({"type": "register", "agent": node})
        demo_tasks = [
            {"id": "T1", "skill": "math", "deadline": 12, "deps": [], "target": None},
            {"id": "T2", "skill": "math", "deadline": 14, "deps": [], "target": None},
            {"id": "T3", "skill": "log", "deadline": 16, "deps": [], "target": None},
            {"id": "T4", "skill": "log", "deadline": 20, "deps": ["T3"], "target": None},
        ]
        for task in demo_tasks:
            self.user_event({"type": "request", "task": task})

    # ------------------------------------------------------------ time & stats
    def _advance_stats(self, new_now):
        delta = new_now - self.last_time
        if delta > 0:
            snap = self.last_snapshot
            for agent_id in snap["online"]:
                node = self.agent_defs.get(agent_id)
                if node is None:
                    continue
                busy = sum(1 for owner in snap["active"].values() if owner == agent_id)
                self.busy_time[agent_id] = self.busy_time.get(agent_id, 0.0) + delta * busy
                self.cap_time[agent_id] = self.cap_time.get(agent_id, 0.0) + delta * node["capacity"]
            self.last_time = new_now

    def _push(self, time, priority, event):
        self.serial += 1
        heapq.heappush(self.pending, (time, priority, self.serial, event))

    def _send(self, event, schedule_tick=False):
        """Send one event to the real Switch and update console state."""
        self._advance_stats(self.now)
        event = dict(event)
        event["time"] = self.now
        event.setdefault("mode", self.mode)
        kind = event["type"]
        if kind == "register":
            info = event["agent"]
            self.agent_defs[info["id"]] = dict(info)
            self.busy_time.setdefault(info["id"], 0.0)
            self.cap_time.setdefault(info["id"], 0.0)
        elif kind == "request":
            info = event["task"]
            self.tasks[info["id"]] = {
                "id": info["id"], "skill": info["skill"], "deadline": info["deadline"],
                "deps": list(info.get("deps") or []), "target": info.get("target"),
                "arrival": self.now, "state": "new", "node": None, "start": None, "finish": None,
                "latency": None,
            }
            if schedule_tick and self.now < info["deadline"]:
                self._push(info["deadline"], -1, {"type": "tick", "time": info["deadline"],
                                                  "id": info["id"], "mode": event["mode"]})
        actions = self.switch.step(event)
        if not isinstance(actions, list):
            actions = []
        for action in actions:
            op = action[0]
            if op == "found":
                self.found = action[1]
                continue
            task_id = action[1]
            task = self.tasks.get(task_id)
            if task is None:
                continue
            if op == "start":
                agent_id = action[2]
                node = self.agent_defs.get(agent_id, {"delay": 1, "cost": 0})
                task["state"] = "running"
                task["node"] = agent_id
                task["start"] = self.now
                self.cost_total += node.get("cost", 0)
                self._push(self.now + node.get("delay", 1), 0,
                           {"type": "done", "time": self.now + node.get("delay", 1),
                            "id": task_id, "agent": agent_id, "mode": event["mode"]})
            elif op == "result":
                task["state"] = "done"
                task["finish"] = self.now
                allowed = max(1, task["deadline"] - task["arrival"])
                task["latency"] = (self.now - task["arrival"]) / allowed
                self.counts["done"] += 1
                self.results.append({"id": task_id, "node": task["node"], "arrival": task["arrival"],
                                     "finish": self.now, "latency": round(task["latency"], 3)})
            elif op == "expire":
                task["state"] = "expired"
                self.counts["expired"] += 1
            elif op == "reject":
                task["state"] = "rejected"
                self.counts["rejected"] += 1
            elif op == "cancelled":
                task["state"] = "cancelled"
                self.counts["cancelled"] += 1
        self.last_snapshot = self.switch.snapshot()
        self.last_actions = actions
        self.last_event = event
        self.log.append({"time": self.now, "event": self._brief(event), "actions": actions})
        if len(self.log) > 400:
            self.log = self.log[-400:]
        return actions

    @staticmethod
    def _brief(event):
        kind = event["type"]
        if kind == "register":
            info = event["agent"]
            return f"register {info['id']} ({'/'.join(info['skills'])}, cap={info['capacity']}, d={info['delay']}, ¥{info['cost']})"
        if kind == "request":
            info = event["task"]
            return f"request {info['id']} skill={info['skill']} deadline={info['deadline']}"
        if kind in ("offline", "done", "cancel", "tick"):
            return f"{kind} {event.get('id', '')}" + (f" by {event['agent']}" if "agent" in event else "")
        if kind == "discover":
            return f"discover skill={event.get('skill')} target={event.get('target')}"
        return kind

    # ------------------------------------------------------------- public ops
    def user_event(self, payload):
        """Process an operator event at current time after draining due events."""
        with self.lock:
            kind = payload.get("type")
            if kind == "reset":
                return self.reset(load_demo=bool(payload.get("demo", True)))
            if "mode" in payload and payload["mode"]:
                self.mode = payload["mode"]
            self._drain_due()
            if kind == "register":
                self._send({"type": "register", "agent": payload["agent"]})
            elif kind == "offline":
                self._send({"type": "offline", "id": payload["id"]})
            elif kind == "request":
                self._send({"type": "request", "task": payload["task"]}, schedule_tick=True)
            elif kind == "cancel":
                self._send({"type": "cancel", "id": payload["id"]})
            elif kind == "discover":
                self._send({"type": "discover", "skill": payload.get("skill"),
                            "target": payload.get("target")})
            elif kind == "tick":
                self._send({"type": "tick"})
            return self.state()

    def _pop_live(self):
        while self.pending:
            time, priority, serial, event = heapq.heappop(self.pending)
            kind = event["type"]
            task = self.tasks.get(event.get("id"))
            if kind == "done":
                if task is None or task["state"] != "running" or task["node"] != event.get("agent"):
                    continue
            elif kind == "tick":
                if task is None or task["state"] not in ("waiting", "running", "new"):
                    continue
            return time, event
        return None, None

    def _drain_due(self):
        while self.pending and self.pending[0][0] <= self.now:
            time, event = self._pop_live()
            if event is None:
                return
            self.now = max(self.now, time)
            self._send(event)

    def advance(self):
        """Advance the clock to the next scheduled done/tick event."""
        with self.lock:
            time, event = self._pop_live()
            if event is None:
                return self.state()
            self.now = time
            self._send(event)
            return self.state()

    def advance_to(self, target_time):
        with self.lock:
            target_time = max(self.now, int(target_time))
            steps = 0
            while self.pending and self.pending[0][0] <= target_time and steps < 500:
                time, event = self._pop_live()
                if event is None:
                    break
                self.now = time
                self._send(event)
                steps += 1
            if self.pending and self.pending[0][0] > target_time:
                self._advance_stats(target_time)
                self.now = target_time
            return self.state()

    def metrics(self):
        total = len(self.tasks)
        success = self.counts["done"]
        rate = success / total if total else 0.0
        latency_sum = sum(t["latency"] for t in self.tasks.values() if t["state"] == "done" and t["latency"] is not None)
        latency = (latency_sum + (total - success)) / total if total else 0.0
        cost = self.cost_total / success if success else None
        pools = {}
        for agent_id, node in self.agent_defs.items():
            skill = node["skills"][0] if node["skills"] else ""
            x = self.busy_time.get(agent_id, 0.0) / max(1.0, self.cap_time.get(agent_id, 0.0))
            pools.setdefault(skill, []).append(x)
        fairness = []
        for xs in pools.values():
            if sum(xs):
                fairness.append(sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs)))
        jain = sum(fairness) / max(1, len(fairness))
        if rate and cost is not None:
            score = 0.40 * rate + 0.25 * (1 - latency) + rate * (0.20 * min(1.0, 4.0 / cost) + 0.15 * jain)
        else:
            score = 0.0
        return {"total": total, "success": success, "rate": rate, "latency": latency,
                "cost": cost, "fairness": jain, "score": score, "cost_total": self.cost_total}

    def state(self):
        with self.lock:
            snap = self.last_snapshot
            nodes = []
            for agent_id, node in sorted(self.agent_defs.items()):
                nodes.append({
                    "id": agent_id, "skills": node["skills"], "capacity": node["capacity"],
                    "delay": node["delay"], "cost": node["cost"],
                    "online": agent_id in snap["online"],
                    "busy": sum(1 for owner in snap["active"].values() if owner == agent_id),
                    "tasks": sorted(tid for tid, owner in snap["active"].items() if owner == agent_id),
                })
            waiting = []
            for tid in snap["waiting"]:
                task = self.tasks.get(tid, {})
                waiting.append({"id": tid, "skill": task.get("skill"), "deadline": task.get("deadline"),
                                "deps": task.get("deps", []),
                                "ready": all(d in {t["id"] for t in self.tasks.values() if t["state"] == "done"}
                                             for d in task.get("deps", []))})
            return {
                "now": self.now, "mode": self.mode, "nodes": nodes, "waiting": waiting,
                "active": snap["active"], "tasks": list(self.tasks.values()),
                "results": self.results[-40:], "log": self.log[-80:],
                "metrics": self.metrics(), "last_event": self.last_event,
                "last_actions": self.last_actions, "found": self.found,
                "pending": len(self.pending),
            }


SESSIONS = {}
SESSIONS_LOCK = threading.Lock()


def get_session(session_id):
    with SESSIONS_LOCK:
        if session_id not in SESSIONS:
            SESSIONS[session_id] = Session()
        return SESSIONS[session_id]


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentSwitchConsole/1.0"

    def log_message(self, fmt, *args):
        pass

    def _session(self):
        query = parse_qs(urlparse(self.path).query)
        sid = (query.get("sid") or ["default"])[0]
        return get_session(sid)

    def _send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path):
        try:
            data = path.read_bytes()
        except OSError:
            self.send_error(404)
            return
        ctype = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8"}.get(path.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            return self._send_file(STATIC_DIR / "index.html")
        if parsed.path in ("/style.css", "/app.js"):
            return self._send_file(STATIC_DIR / parsed.path.lstrip("/"))
        if parsed.path == "/api/state":
            return self._send_json(self._session().state())
        self.send_error(404)

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0") or 0)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except Exception:
            return self._send_json({"error": "invalid json"}, 400)
        session = self._session()
        try:
            if parsed.path == "/api/state":
                return self._send_json(session.state())
            if parsed.path == "/api/event":
                return self._send_json(session.user_event(body))
            if parsed.path == "/api/advance":
                return self._send_json(session.advance())
            if parsed.path == "/api/advance_to":
                return self._send_json(session.advance_to(int(body.get("time", session.now))))
            if parsed.path == "/api/reset":
                return self._send_json(session.reset(load_demo=bool(body.get("demo", True))))
            self.send_error(404)
        except Exception as exc:  # surface protocol errors in the console
            return self._send_json({"error": str(exc)}, 400)


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch local web console")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"AgentSwitch 操作台已启动: http://{args.host}:{args.port}")
    print("按 Ctrl+C 退出")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
