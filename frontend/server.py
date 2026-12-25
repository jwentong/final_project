"""AgentSwitch 本地网页操作台后端（仅标准库）。

启动：python frontend/server.py [端口，默认 8060]
打开：http://127.0.0.1:8060
所有操作都真实调用 student.Switch.step 并记录事件日志；推进逻辑时间时会按协议
自动派发 done（start 时刻 + 节点 delay）与到达截止时间的 tick。
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch

INDEX = Path(__file__).resolve().parent / "index.html"


class App:
    def __init__(self):
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.now = 0
        self.mode = "custom"
        self.log = []
        self.scheduled = {}
        self.counters = {"result": 0, "expire": 0, "reject": 0, "cancelled": 0, "start": 0}

    def apply(self, event):
        actions = self.switch.step(event)
        when = event.get("time", self.now)
        self.log.append({"time": when, "event": event, "actions": actions})
        for a in actions:
            op, tid = a[0], a[1]
            if op == "start":
                agent = a[2]
                node = self.switch.nodes.get(agent)
                delay = node["delay"] if node else 0
                self.scheduled[tid] = (when + delay, agent)
                self.counters["start"] += 1
            elif op in ("result", "expire", "reject", "cancelled"):
                self.scheduled.pop(tid, None)
                self.counters[op] += 1
        for tid in list(self.scheduled):
            t = self.switch.tasks.get(tid)
            if t is None or t["state"] != "active":
                self.scheduled.pop(tid, None)
        return actions

    def handle(self, data):
        kind = data.get("type")
        if kind == "RESET":
            self.reset()
            return {"actions": [], "state": self.state()}
        self.mode = data.get("mode") or self.mode
        ev = dict(data)
        ev["time"] = self.now
        ev["mode"] = self.mode
        actions = self.apply(ev)
        return {"actions": actions, "state": self.state()}

    def advance(self, ms):
        target = self.now + ms / 1000.0
        collected = []
        guard = 0
        while guard < 10000:
            guard += 1
            options = []
            for t in self.switch.tasks.values():
                if t["state"] != "ended" and t["deadline"] <= target:
                    options.append((t["deadline"], 0, "tick", t["id"]))
            for tid, (finish, agent) in self.scheduled.items():
                if finish <= target:
                    options.append((finish, 1, "done", tid))
            if not options:
                break
            when, _pri, kind, tid = min(options, key=lambda o: (o[0], o[1]))
            self.now = max(self.now, when)
            if kind == "tick":
                ev = {"type": "tick", "time": self.now, "mode": self.mode, "id": tid}
            else:
                agent = self.scheduled[tid][1]
                ev = {"type": "done", "time": self.now, "mode": self.mode, "id": tid, "agent": agent}
            collected.extend(self.apply(ev))
        self.now = target
        return collected

    def state(self):
        sw = self.switch
        nodes = [{"id": n["id"], "skills": sorted(n["skills"]), "capacity": n["capacity"],
                  "delay": n["delay"], "cost": n["cost"], "busy": n["busy"]}
                 for n in sorted(sw.nodes.values(), key=lambda n: n["id"])]
        tasks = [{"id": t["id"], "skill": t["skill"], "deadline": t["deadline"],
                  "deps": t["deps"], "target": t["target"], "submitted": t["submitted"],
                  "seq": t["seq"], "state": t["state"], "agent": sw.active.get(t["id"])}
                 for t in sw.tasks.values()]
        return {"now": self.now, "mode": self.mode, "snapshot": sw.snapshot(),
                "nodes": nodes, "tasks": tasks, "log": self.log[-120:],
                "scheduled": {k: list(v) for k, v in self.scheduled.items()},
                "counters": dict(self.counters)}


class Handler(BaseHTTPRequestHandler):
    app = App()

    def _send(self, status, body, ctype="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self._send(200, self.app.state())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/reset":
                self.app.reset()
                self._send(200, {"state": self.app.state()})
            elif self.path == "/api/advance":
                actions = self.app.advance(int(data.get("ms", 1000)))
                self._send(200, {"actions": actions, "state": self.app.state()})
            elif self.path == "/api/event":
                self._send(200, self.app.handle(data))
            else:
                self._send(404, {"error": "not found"})
        except Exception as exc:  # 协议错误返回 400，界面显示消息
            self._send(400, {"error": str(exc)})

    def log_message(self, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8060
    print(f"打开 http://127.0.0.1:{port} ，Ctrl+C 停止")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
