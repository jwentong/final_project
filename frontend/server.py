import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from student import Switch

LOCK = threading.Lock()
STATE = {
    "switch": Switch(),
    "now": 0,
    "mode": "static",
    "log": [],
    "delivered_at": {},
    "next_event_id": 1,
}


def reset_state():
    STATE["switch"] = Switch()
    STATE["now"] = 0
    STATE["mode"] = "static"
    STATE["log"] = []
    STATE["delivered_at"] = {}
    STATE["next_event_id"] = 1


def node_view(node):
    return {
        "id": node.get("id"),
        "online": bool(node.get("online", False)),
        "skills": list(node.get("skills", [])),
        "capacity": int(node.get("capacity", 0)),
        "busy": int(node.get("busy", 0)),
        "delay": node.get("delay", 0),
        "cost": node.get("cost", 0),
    }


def task_view(task):
    return {
        "id": task.get("id"),
        "skill": task.get("skill"),
        "deadline": task.get("deadline"),
        "deps": list(task.get("deps", [])),
        "target": task.get("target"),
        "arrival": task.get("arrival"),
        "seq": task.get("seq"),
        "state": task.get("state"),
        "agent": task.get("agent"),
        "attempts": task.get("attempts", 0),
        "cost_paid": task.get("cost_paid", 0),
        "start_time": task.get("start_time"),
        "expected_finish": task.get("expected_finish"),
    }


def build_stats(sw, delivered_at):
    tasks = list(sw.tasks.values())
    completed = [t for t in tasks if t.get("state") == "completed"]
    expired = [t for t in tasks if t.get("state") == "expired"]
    rejected = [t for t in tasks if t.get("state") == "rejected"]
    cancelled = [t for t in tasks if t.get("state") == "cancelled"]

    total_cost = sum(t.get("cost_paid", 0) for t in tasks)
    total_attempts = sum(t.get("attempts", 0) for t in tasks)

    delays = []
    for t in completed:
        tid = t.get("id")
        if tid in delivered_at and t.get("arrival") is not None:
            delays.append(delivered_at[tid] - t["arrival"])

    avg_delay = (sum(delays) / len(delays)) if delays else None

    return {
        "completed": len(completed),
        "expired": len(expired),
        "rejected": len(rejected),
        "cancelled": len(cancelled),
        "total_cost": total_cost,
        "total_attempts": total_attempts,
        "avg_delivery_delay": avg_delay,
    }


def build_state():
    sw = STATE["switch"]
    snap = sw.snapshot()

    nodes = [node_view(n) for n in sorted(sw.nodes.values(), key=lambda x: x["id"])]
    tasks = [
        task_view(t)
        for t in sorted(sw.tasks.values(), key=lambda x: x.get("seq", 0))
    ]

    return {
        "now": STATE["now"],
        "mode": STATE["mode"],
        "snapshot": snap,
        "nodes": nodes,
        "tasks": tasks,
        "waiting": snap.get("waiting", []),
        "active": snap.get("active", {}),
        "log": STATE["log"][-100:],
        "log_total": len(STATE["log"]),
        "stats": build_stats(sw, STATE["delivered_at"]),
    }


def process_event(event):
    with LOCK:
        sw = STATE["switch"]
        event = dict(event or {})

        if not event.get("type"):
            return {"error": "missing event type"}

        valid_modes = {
            "static",
            "random",
            "round_robin",
            "least_load",
            "custom",
        }
        if event.get("mode") not in valid_modes:
            event["mode"] = STATE["mode"]
        else:
            STATE["mode"] = event["mode"]

        if "time" not in event:
            event["time"] = STATE["now"]

        try:
            event_time = float(event["time"])
        except Exception:
            event_time = float(STATE["now"])
            event["time"] = event_time

        if event_time < STATE["now"]:
            return {
                "error": (
                    f"事件时间 {event_time} 小于当前仿真时间 {STATE['now']}，"
                    "请使用 >= 当前时间"
                )
            }

        STATE["now"] = event_time

        try:
            actions = sw.step(event)
        except Exception as exc:
            return {"error": f"处理事件异常: {type(exc).__name__}: {exc}"}

        if isinstance(actions, list):
            for act in actions:
                if (
                    isinstance(act, list)
                    and len(act) >= 2
                    and act[0] == "result"
                ):
                    tid = act[1]
                    STATE["delivered_at"][tid] = event_time

        entry = {
            "id": STATE["next_event_id"],
            "time": event_time,
            "event": event,
            "actions": actions,
            "snapshot": sw.snapshot(),
        }
        STATE["next_event_id"] += 1
        STATE["log"].append(entry)
        if len(STATE["log"]) > 500:
            STATE["log"] = STATE["log"][-500:]

        return {"actions": actions, "state": build_state()}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, content_type="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")

        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            html = (Path(__file__).resolve().parent / "index.html").read_bytes()
            self._send(200, html, "text/html; charset=utf-8")
            return

        if self.path.startswith("/api/state"):
            with LOCK:
                data = build_state()
            self._send(200, data)
            return

        self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"

        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception as exc:
            self._send(400, {"error": f"invalid json: {exc}"})
            return

        if self.path == "/api/reset":
            with LOCK:
                reset_state()
                data = build_state()
            self._send(200, {"state": data})
            return

        if self.path == "/api/time":
            with LOCK:
                try:
                    t = float(payload.get("now", 0))
                except Exception:
                    self._send(400, {"error": "invalid time"})
                    return
                STATE["now"] = t
                data = build_state()
            self._send(200, {"state": data})
            return

        if self.path == "/api/mode":
            with LOCK:
                mode = payload.get("mode")
                if mode in {
                    "static",
                    "random",
                    "round_robin",
                    "least_load",
                    "custom",
                }:
                    STATE["mode"] = mode
                data = build_state()
            self._send(200, {"state": data})
            return

        if self.path == "/api/event":
            result = process_event(payload)
            status = 400 if "error" in result else 200
            self._send(status, result)
            return

        self._send(404, {"error": "not found"})


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 本地操作台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(
        f"AgentSwitch 操作台已启动: http://{args.host}:{args.port}",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()