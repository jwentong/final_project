"""AgentSwitch 交互操作台：所有状态均来自真实运行的 student.Switch 实例。

启动：python frontend/server.py（默认 127.0.0.1:8000）
仅使用 Python 标准库与教师提供的 baselines.py。
"""
import heapq
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from student import Switch  # noqa: E402

DEFAULT_NODES = [
    dict(id="A", skills=["math", "code"], capacity=2, delay=2, cost=3),
    dict(id="B", skills=["math", "search"], capacity=2, delay=4, cost=2),
    dict(id="C", skills=["code", "analysis"], capacity=1, delay=3, cost=5),
    dict(id="D", skills=["search", "analysis"], capacity=2, delay=5, cost=1),
]


class Console:
    """把离散事件驱动包装成可交互操作台，不修改 Switch 的任何判定逻辑。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.sw = Switch()
        self.now = 0
        self.mode = "custom"
        self.seq = 0
        self.event_seq = 0
        self.pending = []
        self.nodes = {}
        self.log = []
        self.routes = {}
        self.results = {}
        self.finished = set()
        self.auto = False
        for a in DEFAULT_NODES:
            self.nodes[a["id"]] = dict(a)
            self.step_event({"type": "register", "time": 0, "agent": dict(a)})

    def _push(self, event, priority=1):
        self.event_seq += 1
        heapq.heappush(self.pending, (event["time"], priority, self.event_seq, event))

    def _emit(self, event, actions):
        self.now = max(self.now, event["time"])
        for action in actions:
            op, tid, *args = action
            if op == "start":
                node = args[0]
                agent = self.nodes.get(node, {})
                delay = agent.get("delay", 0)
                self.routes[tid] = dict(
                    task=tid, node=node, start=self.now,
                    finish=self.now + delay, cost=agent.get("cost", 0),
                    mode=event.get("mode", self.mode),
                )
                self._push({"type": "done", "time": self.now + delay, "id": tid, "agent": node}, 0)
            elif op in ("result", "reject", "expire", "cancelled"):
                info = self.routes.get(tid, {})
                self.finished.add(tid)
                self.results[tid] = dict(
                    task=tid, outcome=op, node=info.get("node", "-"),
                    start=info.get("start"), finish=self.now,
                    cost=info.get("cost", 0) if op == "result" else 0,
                )
                self.routes.pop(tid, None)
        self.log.append(dict(time=event["time"], type=event["type"],
                             detail=self._brief(event), actions=actions))
        if len(self.log) > 200:
            self.log = self.log[-200:]

    def _brief(self, event):
        kind = event["type"]
        if kind == "register":
            return event["agent"]["id"]
        if kind in ("offline", "cancel"):
            return event.get("id")
        if kind == "request":
            t = event["task"]
            return f"{t['id']} skill={t['skill']} deadline={t['deadline']} deps={t['deps'] or '-'}"
        if kind == "done":
            return f"{event['id']}@{event['agent']}"
        if kind == "tick":
            return event.get("id")
        return ""

    def step_event(self, event, priority=1):
        actions = self.sw.step(dict(event, mode=self.mode))
        self._emit(event, actions)
        return actions

    def register_node(self, body):
        agent = dict(
            id=str(body["id"]).strip(),
            skills=[s.strip() for s in str(body["skills"]).split(",") if s.strip()],
            capacity=max(1, int(body.get("capacity", 1))),
            delay=max(1, int(body.get("delay", 2))),
            cost=max(0, int(body.get("cost", 2))),
        )
        if not agent["id"] or not agent["skills"]:
            raise ValueError("节点 ID 与能力不能为空")
        self.nodes[agent["id"]] = agent
        return self.step_event({"type": "register", "time": self.now, "agent": agent})

    def offline_node(self, node_id):
        self.nodes.pop(node_id, None)
        return self.step_event({"type": "offline", "time": self.now, "id": node_id})

    def submit(self, body):
        self.seq += 1
        tid = f"T{self.seq}"
        deadline = self.now + max(3, int(body.get("deadline", 20)))
        task = dict(
            id=tid, skill=str(body.get("skill", "math")).strip(),
            deadline=deadline,
            deps=[d for d in str(body.get("deps", "")).replace("，", ",").split(",") if d.strip()],
            target=body.get("target") or None,
        )
        self._push({"type": "tick", "time": deadline, "id": tid}, -1)
        return self.step_event({"type": "request", "time": self.now, "task": task})

    def cancel(self, tid):
        return self.step_event({"type": "cancel", "time": self.now, "id": tid})

    def advance(self, steps=1):
        """按时间顺序推进 done 与 tick 事件；steps 为本次处理的最大事件数。"""
        fired = 0
        while self.pending and fired < max(1, min(200, int(steps))):
            time, _, _, event = heapq.heappop(self.pending)
            if event["type"] == "tick" and event.get("id") in self.finished:
                continue
            self.now = max(self.now, time)
            self.step_event(event)
            fired += 1
        return fired

    def state(self):
        snap = self.sw.snapshot()
        online = set(snap["online"])
        nodes = []
        for nid, a in sorted(self.nodes.items()):
            load = sum(1 for v in snap["active"].values() if v == nid)
            nodes.append(dict(a, online=nid in online, load=load))
        return dict(
            now=self.now, mode=self.mode, auto=self.auto,
            online=snap["online"], waiting=snap["waiting"], active=snap["active"],
            nodes=nodes, routes=self.routes, results=list(self.results.values()),
            log=list(reversed(self.log))[:60],
            pending=len(self.pending),
        )


CONSOLE = Console()


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, name):
        path = Path(__file__).resolve().parent / name
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.startswith("/api/state"):
            with CONSOLE.lock:
                self._json(CONSOLE.state())
        else:
            self._send_file("index.html")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        try:
            with CONSOLE.lock:
                op = body.get("op")
                if op == "reset":
                    CONSOLE.reset()
                elif op == "mode":
                    CONSOLE.mode = body.get("mode", "custom")
                    if CONSOLE.sw:
                        CONSOLE.sw.cursor = 0
                elif op == "auto":
                    CONSOLE.auto = bool(body.get("value"))
                elif op == "advance":
                    CONSOLE.advance(body.get("steps", 1))
                elif op == "register":
                    CONSOLE.register_node(body)
                elif op == "offline":
                    CONSOLE.offline_node(body["id"])
                elif op == "request":
                    CONSOLE.submit(body)
                elif op == "cancel":
                    CONSOLE.cancel(body["id"])
                else:
                    raise ValueError("未知操作")
                self._json(CONSOLE.state())
        except (KeyError, ValueError) as exc:
            self._json({"error": str(exc)}, 400)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"AgentSwitch 操作台：http://127.0.0.1:{port}  (Ctrl+C 退出)")
    try:
        while True:
            if CONSOLE.auto:
                with CONSOLE.lock:
                    if CONSOLE.pending:
                        CONSOLE.advance(1)
                    else:
                        CONSOLE.auto = False
            server.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
