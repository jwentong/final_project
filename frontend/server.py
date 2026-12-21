"""AgentSwitch 本地操作台后端。

标准库 http.server，持有一个真实的 student.Switch 实例：
- 每个操作构造真实事件调用 Switch.step(event)，动作写回日志；
- 内置简化时钟：start 时按节点 delay 预约 done，request 时按 deadline 预约 tick，
  推进时钟时按"超时 → 完成 → 其他"的优先级投递，与教师 simulator 的过滤规则一致；
- 界面只用 Switch.snapshot() 与真实事件日志更新。

启动：python frontend/server.py [--port 8000] [--mode custom]
"""

import argparse
import heapq
import json
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parent
ROOT = FRONTEND_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch

MODES = ("static", "random", "round_robin", "least_load", "custom")
DEMO_NODES = [
    {"id": "A", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 3},
    {"id": "B", "skills": ["math", "code"], "capacity": 2, "delay": 4, "cost": 2},
    {"id": "C", "skills": ["code"], "capacity": 1, "delay": 3, "cost": 5},
    {"id": "D", "skills": ["math"], "capacity": 1, "delay": 1, "cost": 6},
]


class Console:
    """操作台状态：一个 Switch、仿真时钟、事件日志与统计。"""

    def __init__(self, mode="custom"):
        self.mode = mode if mode in MODES else "custom"
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.now = 0.0
        self.pending = []
        self.serial = 0
        self.log = []
        self.tasks = {}
        self.node_info = {}
        self.skills = set()
        self.completed = set()
        self.task_seq = 0
        self.stats = {"requests": 0, "starts": 0, "results": 0, "expired": 0,
                      "rejected": 0, "cancelled": 0, "cost": 0, "on_time": 0,
                      "delivered_latency": 0.0}
        for agent in DEMO_NODES:
            self.event({"type": "register", "agent": dict(agent)}, schedule=False)

    def _enqueue(self, event, priority):
        self.serial += 1
        heapq.heappush(self.pending, (event["time"], priority, self.serial, event))

    def _live(self, tid):
        snap = self.switch.snapshot()
        return tid in snap["waiting"] or tid in snap["active"]

    def next_task_id(self):
        while True:
            self.task_seq += 1
            tid = f"T{self.task_seq}"
            if tid not in self.tasks:
                return tid

    def suggest_task_id(self):
        """只读的下一任务编号，供界面预填，不推进计数器。"""
        n = self.task_seq
        while True:
            n += 1
            tid = f"T{n}"
            if tid not in self.tasks:
                return tid

    def event(self, event, schedule=True):
        event = dict(event)
        event["time"] = self.now
        event["mode"] = self.mode
        actions = self.switch.step(event)
        self.log.append({"time": self.now, "event": event, "actions": actions})
        self._observe(event, actions)
        if schedule:
            if event["type"] == "request":
                tid = event["task"]["id"]
                if tid in self.tasks and self.tasks[tid]["scheduled"] is False:
                    self.tasks[tid]["scheduled"] = True
                    if self._live(tid):
                        self._enqueue({"type": "tick", "time": event["task"]["deadline"], "id": tid}, -1)
            for action in actions:
                if action[0] == "start":
                    _, tid, nid = action
                    delay = self.node_info[nid]["delay"]
                    self._enqueue({"type": "done", "time": self.now + delay,
                                   "id": tid, "agent": nid}, 0)
        return actions

    def advance(self, dt):
        target = self.now + max(0.0, float(dt))
        while self.pending and self.pending[0][0] <= target + 1e-9:
            time, _, _, ev = heapq.heappop(self.pending)
            self.now = time
            if ev["type"] == "tick":
                if not self._live(ev["id"]):
                    continue
            elif ev["type"] == "done":
                if self.switch.snapshot()["active"].get(ev["id"]) != ev["agent"]:
                    continue  # 旧回执或已过期任务：与教师仿真器一样直接丢弃
            self.event(ev, schedule=False)
        self.now = max(self.now, target)

    def _observe(self, event, actions):
        kind = event["type"]
        if kind == "register":
            agent = event["agent"]
            self.node_info[agent["id"]] = dict(agent)
            self.skills.update(agent.get("skills") or [])
        elif kind == "request":
            spec = event["task"]
            tid = spec["id"]
            if tid not in self.tasks:
                self.tasks[tid] = {
                    "id": tid, "skill": spec.get("skill"), "deadline": spec.get("deadline"),
                    "deps": list(spec.get("deps") or []), "target": spec.get("target"),
                    "arrival": self.now, "state": "waiting", "node": None,
                    "finished": None, "scheduled": False,
                }
                self.stats["requests"] += 1
        for action in actions:
            op, tid = action[0], action[1]
            if op == "found":
                continue
            task = self.tasks.get(tid)
            if op == "start":
                nid = action[2]
                self.stats["starts"] += 1
                self.stats["cost"] += self.node_info[nid]["cost"]
                if task:
                    task["state"] = "active"
                    task["node"] = nid
            elif op == "result":
                self.stats["results"] += 1
                self.completed.add(tid)
                if task:
                    task["state"] = "done"
                    task["node"] = None
                    task["finished"] = self.now
                    if self.now < task["deadline"]:
                        self.stats["on_time"] += 1
                        self.stats["delivered_latency"] += self.now - task["arrival"]
            elif op == "expire":
                self.stats["expired"] += 1
                if task:
                    task["state"] = "expired"
                    task["node"] = None
                    task["finished"] = self.now
            elif op == "reject":
                self.stats["rejected"] += 1
                if task:
                    task["state"] = "rejected"
                    task["finished"] = self.now
            elif op == "cancelled":
                self.stats["cancelled"] += 1
                if task:
                    task["state"] = "cancelled"
                    task["node"] = None
                    task["finished"] = self.now

    def _brief(self, tid, node=None):
        task = self.tasks.get(tid, {"id": tid})
        return {
            "id": tid,
            "skill": task.get("skill"),
            "deadline": task.get("deadline"),
            "deps": task.get("deps", []),
            "target": task.get("target"),
            "arrival": task.get("arrival"),
            "ready": all(d in self.completed for d in task.get("deps", [])),
            "node": node,
        }

    def state(self):
        snap = self.switch.snapshot()
        nodes = [{
            "id": nid, "skills": sorted(node["skills"]), "capacity": node["capacity"],
            "delay": node["delay"], "cost": node["cost"], "busy": node["busy"],
            "online": node["online"],
        } for nid, node in sorted(self.switch.nodes.items())]
        waiting = [self._brief(tid) for tid in snap["waiting"]]
        active = [self._brief(tid, snap["active"][tid]) for tid in snap["active"]]
        upcoming = [{"time": round(t, 3), "type": ev["type"], "id": ev["id"]}
                    for t, _, _, ev in sorted(self.pending)[:15]]
        s = self.stats
        stats = dict(s)
        stats["on_time_rate"] = round(s["on_time"] / s["requests"], 4) if s["requests"] else None
        stats["avg_latency"] = round(s["delivered_latency"] / s["on_time"], 3) if s["on_time"] else None
        stats["delivered_latency"] = round(s["delivered_latency"], 3)
        return {
            "now": round(self.now, 3),
            "mode": self.mode,
            "snapshot": snap,
            "nodes": nodes,
            "waiting": waiting,
            "active": active,
            "upcoming": upcoming,
            "log": self.log[-150:],
            "stats": stats,
            "skills": sorted(self.skills),
            "next_task_id": self.suggest_task_id(),
        }


def _parse_skills(value):
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [part.strip() for part in str(value or "").split(",") if part.strip()]


class Handler(BaseHTTPRequestHandler):
    console = None
    lock = threading.Lock()

    def log_message(self, fmt, *args):
        sys.stderr.write("[frontend] " + fmt % args + "\n")

    def _json(self, payload, code=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            with self.lock:
                return self._json(self.console.state())
        if path == "/api/traces":
            folder = FRONTEND_DIR / "traces"
            names = sorted(p.name for p in folder.glob("*.json")) if folder.is_dir() else []
            return self._json({"traces": names})
        if path.startswith("/api/trace/"):
            name = path[len("/api/trace/"):]
            if "/" in name or "\\" in name or not name.endswith(".json"):
                return self._json({"error": "bad trace name"}, 404)
            file = FRONTEND_DIR / "traces" / name
            if not file.is_file():
                return self._json({"error": "trace not found"}, 404)
            return self._json(json.loads(file.read_text(encoding="utf-8")))
        return self._static(path)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._body()
        console = self.console
        actions = None
        with self.lock:
            if path == "/api/request":
                skill = str(body.get("skill") or "").strip()
                if not skill:
                    return self._json({"error": "skill 不能为空"}, 400)
                tid = str(body.get("id") or "").strip() or console.next_task_id()
                allowed = float(body.get("allowed") or 20)
                deadline = body.get("deadline")
                if deadline is None:
                    deadline = console.now + allowed
                task = {
                    "id": tid, "skill": skill, "deadline": float(deadline),
                    "deps": _parse_skills(body.get("deps")),
                    "target": (str(body.get("target")).strip() or None) if body.get("target") else None,
                }
                actions = console.event({"type": "request", "task": task})
            elif path == "/api/cancel":
                tid = str(body.get("id") or "").strip()
                if not tid:
                    return self._json({"error": "任务编号不能为空"}, 400)
                actions = console.event({"type": "cancel", "id": tid})
            elif path == "/api/discover":
                actions = console.event({"type": "discover", "skill": str(body.get("skill") or "").strip(),
                                         "target": (str(body.get("target")).strip() or None) if body.get("target") else None})
            elif path == "/api/node/online":
                nid = str(body.get("id") or "").strip()
                if not nid:
                    return self._json({"error": "节点编号不能为空"}, 400)
                agent = {
                    "id": nid,
                    "skills": _parse_skills(body.get("skills")),
                    "capacity": max(1, int(body.get("capacity") or 1)),
                    "delay": max(0, int(body.get("delay") or 0)),
                    "cost": max(0, int(body.get("cost") or 0)),
                }
                actions = console.event({"type": "register", "agent": agent})
            elif path == "/api/node/offline":
                nid = str(body.get("id") or "").strip()
                if not nid:
                    return self._json({"error": "节点编号不能为空"}, 400)
                actions = console.event({"type": "offline", "id": nid})
            elif path == "/api/advance":
                console.advance(float(body.get("dt") or 0))
                actions = []
            elif path == "/api/mode":
                mode = str(body.get("mode") or "")
                if mode not in MODES:
                    return self._json({"error": "未知模式"}, 400)
                console.mode = mode
                actions = []
            elif path == "/api/reset":
                mode = body.get("mode")
                if mode in MODES:
                    console.mode = mode
                console.reset()
                actions = []
            else:
                return self._json({"error": "unknown endpoint"}, 404)
            return self._json({"actions": actions, "state": console.state()})

    def _static(self, path):
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        base = FRONTEND_DIR.resolve()
        file = (FRONTEND_DIR / rel).resolve()
        if base not in file.parents or not file.is_file():
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        data = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 本地操作台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--mode", default="custom", choices=MODES)
    args = parser.parse_args()
    Handler.console = Console(args.mode)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"AgentSwitch 操作台已启动：http://{args.host}:{args.port}/  (Ctrl+C 停止)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
