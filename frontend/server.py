"""AgentSwitch 操作台后端：标准库 HTTP 服务，同一个 Switch 实例驱动界面。

启动：
    .\\.venv\\Scripts\\python.exe frontend\\server.py --port 8765
"""

import argparse
import heapq
import itertools
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"


class Console:
    """虚拟时钟 + 事件堆，把 Switch 的 start 动作转成未来的 done 事件。"""

    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        self.sw = Switch()
        self.now = 0.0
        self.seq = itertools.count()
        self.pending = []
        self.log = []
        self.known = {}
        self.meta = {}
        self.counter = 0
        self.stats = dict(requests=0, done=0, ontime=0, expired=0,
                          rejected=0, cancelled=0, dispatches=0, cost=0.0)

    # ---------------------------------------------------------------- 事件驱动

    def _push(self, event, priority=1):
        heapq.heappush(self.pending, (event["time"], priority, next(self.seq), event))

    def _apply(self, event):
        event = dict(event, time=self.now, mode="custom")
        actions = self.sw.step(event)
        if not isinstance(actions, list):
            actions = []
        for action in actions:
            op = action[0]
            if op == "start":
                tid, node_id = action[1], action[2]
                node = self.sw.nodes.get(node_id) or self.known.get(node_id, {})
                delay = node.get("delay", 0)
                self.stats["dispatches"] += 1
                self.stats["cost"] += node.get("cost", 0)
                self._push({"type": "done", "time": self.now + delay,
                            "id": tid, "agent": node_id}, 0)
            elif op == "result":
                self.stats["done"] += 1
                meta = self.meta.get(action[1], {})
                if self.now < meta.get("deadline", 0):
                    self.stats["ontime"] += 1
            elif op == "expire":
                self.stats["expired"] += 1
            elif op == "reject":
                self.stats["rejected"] += 1
            elif op == "cancelled":
                self.stats["cancelled"] += 1
        self._log(event, actions)

    def _log(self, event, actions):
        kind = event["type"]
        detail = ""
        if kind == "request":
            t = event["task"]
            target = f'，指定 {t["target"]}' if t.get("target") else ""
            deps = f'，依赖 {"/".join(t.get("deps") or [])}' if t.get("deps") else ""
            detail = f'{t["id"]} 需要 {t["skill"]}，截止 {t["deadline"]:.1f}s{target}{deps}'
        elif kind == "register":
            a = event["agent"]
            detail = f'{a["id"]} 上线 {"/".join(a["skills"])} 容量{a["capacity"]} 耗时{a["delay"]} 费用{a["cost"]}'
        elif kind == "offline":
            detail = f'{event["id"]} 下线'
        elif kind == "done":
            detail = f'{event["id"]} 回执来自 {event["agent"]}'
        elif kind == "cancel":
            detail = f'{event["id"]} 请求取消'
        elif kind == "tick":
            detail = "时钟检查到期任务"
        self.log.append({"time": round(self.now, 2), "type": kind,
                         "detail": detail or kind, "actions": [list(a) for a in actions]})
        if len(self.log) > 80:
            del self.log[:-80]

    def step_next(self):
        if not self.pending:
            return False
        t, _, _, event = heapq.heappop(self.pending)
        self.now = max(self.now, float(t))
        self._apply(event)
        return True

    def drain_now(self):
        while self.pending and self.pending[0][0] <= self.now + 1e-9:
            self.step_next()

    def advance(self, seconds):
        limit = self.now + float(seconds)
        while self.pending and self.pending[0][0] <= limit + 1e-9:
            self.step_next()
        self.now = max(self.now, limit)

    # ---------------------------------------------------------------- 操作

    def register(self, node_id, skills, capacity, delay, cost):
        agent = {"id": node_id, "skills": skills, "capacity": int(capacity),
                 "delay": int(delay), "cost": int(cost)}
        self.known[node_id] = dict(agent, online=True)
        self._push({"type": "register", "time": self.now, "agent": agent}, 1)
        self.drain_now()
        return node_id

    def offline(self, node_id):
        if node_id in self.known:
            self.known[node_id]["online"] = False
        self._push({"type": "offline", "time": self.now, "id": node_id}, 1)
        self.drain_now()

    def request(self, skill, duration, target=None, deps=None):
        self.counter += 1
        tid = f"T{self.counter}"
        deadline = round(self.now + float(duration), 2)
        self.meta[tid] = {"deadline": deadline, "skill": skill, "arrival": self.now}
        self.stats["requests"] += 1
        self._push({"type": "request", "time": self.now,
                    "task": {"id": tid, "skill": skill, "deadline": deadline,
                             "deps": deps or [], "target": target or None}}, 1)
        self._push({"type": "tick", "time": deadline, "id": tid}, -1)
        self.drain_now()
        return tid

    def cancel(self, task_id):
        self._push({"type": "cancel", "time": self.now, "id": task_id}, 1)
        self.drain_now()

    # ---------------------------------------------------------------- 状态

    def state(self):
        snap = self.sw.snapshot()
        nodes = []
        for nid in sorted(set(snap["online"]) | set(self.known)):
            live = self.sw.nodes.get(nid)
            info = live or self.known.get(nid, {})
            nodes.append({"id": nid, "online": live is not None,
                          "skills": info.get("skills", []),
                          "capacity": info.get("capacity", 0),
                          "busy": live["busy"] if live else 0,
                          "delay": info.get("delay", 0),
                          "cost": info.get("cost", 0)})
        waiting = []
        for tid in snap["waiting"]:
            meta = self.meta.get(tid, {})
            waiting.append({"id": tid, "skill": meta.get("skill", ""),
                            "deadline": meta.get("deadline", 0)})
        active = [{"id": tid, "node": node,
                   "deadline": self.meta.get(tid, {}).get("deadline", 0)}
                  for tid, node in snap["active"].items()]
        stats = dict(self.stats)
        stats["ontime_rate"] = (stats["ontime"] / stats["requests"]) if stats["requests"] else 0.0
        stats["cost_per_success"] = (stats["cost"] / stats["done"]) if stats["done"] else 0.0
        return {"time": round(self.now, 2), "nodes": nodes, "waiting": waiting,
                "active": active, "log": list(reversed(self.log[-40:])),
                "stats": stats, "pending": len(self.pending)}


CONSOLE = Console()


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentSwitchConsole/1.0"

    def log_message(self, *args):
        pass

    def _send(self, code, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, (STATIC / "index.html").read_bytes(),
                              "text/html; charset=utf-8")
        if path == "/api/state":
            with CONSOLE.lock:
                return self._send(200, CONSOLE.state())
        target = (STATIC / path.lstrip("/")).resolve()
        if STATIC in target.parents and target.is_file():
            suffix = target.suffix
            ctype = {"css": "text/css; charset=utf-8",
                     "js": "application/javascript; charset=utf-8"}.get(
                         suffix.lstrip("."), "application/octet-stream")
            return self._send(200, target.read_bytes(), ctype)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "bad json"})
        op = payload.get("op")
        with CONSOLE.lock:
            try:
                if op == "reset":
                    CONSOLE.reset()
                elif op == "register":
                    CONSOLE.register(str(payload["id"]).strip(),
                                     [s.strip() for s in str(payload.get("skills", "math"))
                                      .replace("，", ",").split(",") if s.strip()],
                                     payload.get("capacity", 1),
                                     payload.get("delay", 2),
                                     payload.get("cost", 2))
                elif op == "offline":
                    CONSOLE.offline(str(payload["id"]))
                elif op == "request":
                    deps = [d.strip() for d in str(payload.get("deps", ""))
                            .replace("，", ",").split(",") if d.strip()]
                    CONSOLE.request(str(payload.get("skill", "math")).strip() or "math",
                                    payload.get("duration", 20),
                                    payload.get("target") or None, deps)
                elif op == "cancel":
                    CONSOLE.cancel(str(payload["id"]))
                elif op == "next":
                    CONSOLE.step_next()
                elif op == "advance":
                    CONSOLE.advance(payload.get("seconds", 5))
                else:
                    return self._send(400, {"error": f"unknown op {op}"})
            except KeyError as exc:
                return self._send(400, {"error": f"missing field {exc}"})
            return self._send(200, CONSOLE.state())


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 交互操作台")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"操作台已启动：http://127.0.0.1:{args.port}/   （Ctrl+C 结束）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()