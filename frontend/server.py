"""AgentSwitch 本地操作台：同一 Switch 实例、真实事件日志与快照。

启动：python frontend/server.py  然后浏览器打开 http://127.0.0.1:8000
仅使用标准库。"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task  # noqa: E402
from student import Switch  # noqa: E402

PORT = 8000
STATIC = Path(__file__).resolve().parent

HISTORY_LIMIT = 1000


class Console:
    def __init__(self):
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.clock = 0
        self.mode = "custom"
        self.log = []
        self.results = {}
        self.submitted = {}
        self.completed = {}
        self.task_meta = {}
        self.inflight = {}  # tid -> {"node": id, "finish": time}
        self.seed_nodes()

    def seed_nodes(self):
        for a in [
            agent("A", ["math"], capacity=1, delay=3, cost=4),
            agent("B", ["math"], capacity=2, delay=5, cost=2),
            agent("C", ["search", "math"], capacity=2, delay=4, cost=3),
            agent("D", ["code"], capacity=1, delay=6, cost=5),
            agent("E", ["code", "search"], capacity=3, delay=3, cost=4),
        ]:
            self.apply(register(a, 0))

    def apply(self, ev):
        ev = dict(ev)
        ev.setdefault("time", self.clock)
        ev.setdefault("mode", self.mode)
        ev["mode"] = self.mode
        actions = self.switch.step(ev)
        if not isinstance(actions, list):
            raise ValueError("动作必须是列表")
        entry = {"time": ev.get("time"), "event": ev, "actions": actions}
        self.log.append(entry)
        if len(self.log) > HISTORY_LIMIT:
            self.log = self.log[-HISTORY_LIMIT:]
        self._track(ev, actions)
        self._update_inflight(ev, actions)
        return entry

    def _update_inflight(self, ev, actions):
        kind = ev["type"]
        now = ev.get("time", self.clock)
        if kind == "register":
            nid = ev["agent"]["id"]
            node = self.switch.nodes.get(nid)
            for tid, inflight in self.inflight.items():
                if inflight["node"] == nid and node is not None:
                    inflight["finish"] = now + node["delay"]
        if kind == "offline":
            nid = ev.get("id")
            self.inflight = {tid: v for tid, v in self.inflight.items()
                             if v["node"] != nid}
        for action in actions:
            op = action[0]
            tid = action[1] if len(action) > 1 else None
            if op == "start":
                node = self.switch.nodes.get(action[2])
                if node is not None:
                    self.inflight[tid] = {"node": action[2], "finish": now + node["delay"]}
            elif op in ("result", "expire", "cancelled", "reject"):
                self.inflight.pop(tid, None)

    def _track(self, ev, actions):
        kind = ev["type"]
        now = ev.get("time", self.clock)
        if kind == "request":
            t = ev["task"]
            self.submitted.setdefault(t["id"], now)
            self.task_meta[t["id"]] = {
                "skill": t.get("skill"),
                "deadline": t.get("deadline"),
                "target": t.get("target"),
                "deps": t.get("deps", []),
            }
        for action in actions:
            op = action[0]
            tid = action[1] if len(action) > 1 else None
            if op == "start":
                self.results.setdefault(tid, {"status": "running", "trace": []})
                if self.results[tid].get("status") != "done":
                    self.results[tid]["status"] = "running"
                self.results[tid]["trace"].append({"time": now, "node": action[2]})
                self.results[tid]["node"] = action[2]
            elif op in ("result", "expire", "reject", "cancelled"):
                status = {"result": "done", "expire": "expired",
                          "reject": "rejected", "cancelled": "cancelled"}[op]
                self.results.setdefault(tid, {"trace": []})
                self.results[tid]["status"] = status
                self.results[tid]["finished"] = now
                if op == "result":
                    self.completed[tid] = now

    def view(self):
        snap = self.switch.snapshot()
        nodes = []
        for nid in snap["online"]:
            n = self.switch.nodes[nid]
            nodes.append({
                "id": nid, "skills": n["skills"], "capacity": n["capacity"],
                "busy": n["busy"], "delay": n["delay"], "cost": n["cost"],
                "load": round(n["busy"] / max(1, n["capacity"]), 3),
            })
        return {
            "time": self.clock,
            "mode": self.mode,
            "snapshot": snap,
            "nodes": nodes,
            "tasks": self.task_meta,
            "results": self.results,
            "log": self.log[-200:],
            "log_size": len(self.log),
        }


CONSOLE = Console()


def parse_int(value, name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} 必须是整数")


def parse_float(value, name, default=None):
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} 必须是数字")


def _advance(self, dt):
    start, end = self.clock, self.clock + dt
    while True:
        due = [(v["finish"], tid) for tid, v in self.inflight.items()
               if start < v["finish"] <= end]
        if not due:
            break
        finish, tid = min(due)
        inflight = self.inflight[tid]
        start = finish
        self.clock = finish
        if self.switch.active.get(tid) == inflight["node"]:
            self.apply(event("done", finish, id=tid, agent=inflight["node"]))
        else:
            self.inflight.pop(tid, None)
    self.clock = end
    self.apply(event("tick", end))


Console.advance = _advance


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, status, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            try:
                return self._send(200, (STATIC / "index.html").read_bytes(),
                                  "text/html; charset=utf-8")
            except OSError:
                return self._send(404, "index.html 不存在")
        if self.path == "/api/state":
            return self._send(200, json.dumps(CONSOLE.view(), ensure_ascii=False))
        return self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        try:
            length = parse_int(self.headers.get("Content-Length", 0), "Content-Length")
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception as exc:
            return self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False))
        try:
            result = self._handle(body)
        except ValueError as exc:
            return self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False))
        return self._send(200, json.dumps(result, ensure_ascii=False))

    def _handle(self, body):
        action = body.get("action")
        if action == "reset":
            CONSOLE.reset()
            return CONSOLE.view()
        if action == "clock":
            CONSOLE.clock = parse_int(body.get("time"), "time")
            return CONSOLE.view()
        if action == "mode":
            mode = body.get("mode")
            if mode not in ("static", "random", "round_robin", "least_load", "custom"):
                raise ValueError("未知策略")
            CONSOLE.mode = mode
            return CONSOLE.view()
        if action == "register":
            skills = [s.strip() for s in str(body.get("skills", "")).split(",") if s.strip()]
            if not body.get("id"):
                raise ValueError("节点 ID 不能为空")
            if not skills:
                raise ValueError("至少填写一项能力")
            a = agent(str(body["id"]).strip(), skills,
                      parse_int(body.get("capacity", 1), "capacity"),
                      parse_int(body.get("delay", 2), "delay"),
                      parse_int(body.get("cost", 2), "cost"))
            CONSOLE.apply(register(a, CONSOLE.clock))
            return CONSOLE.view()
        if action == "offline":
            nid = str(body.get("id", "")).strip()
            if not nid:
                raise ValueError("节点 ID 不能为空")
            CONSOLE.apply(event("offline", CONSOLE.clock, id=nid))
            return CONSOLE.view()
        if action == "request":
            tid = str(body.get("id", "")).strip()
            if not tid:
                raise ValueError("任务编号不能为空")
            skill = str(body.get("skill", "")).strip()
            if not skill:
                raise ValueError("能力不能为空")
            deadline = parse_float(body.get("deadline"), "deadline")
            if deadline is None:
                raise ValueError("截止时刻不能为空")
            deps = [d.strip() for d in str(body.get("deps", "")).split(",") if d.strip()]
            target = str(body.get("target", "")).strip() or None
            t = task(tid, skill, deadline, deps, target)
            CONSOLE.apply(request(t, CONSOLE.clock))
            return CONSOLE.view()
        if action == "cancel":
            tid = str(body.get("id", "")).strip()
            if not tid:
                raise ValueError("任务编号不能为空")
            CONSOLE.apply(event("cancel", CONSOLE.clock, id=tid))
            return CONSOLE.view()
        if action == "discover":
            skill = str(body.get("skill", "")).strip()
            target = str(body.get("target", "")).strip() or None
            ev = {"type": "discover"}
            if skill:
                ev["skill"] = skill
            if target:
                ev["target"] = target
            CONSOLE.apply(ev)
            return CONSOLE.view()
        if action == "advance":
            dt = parse_int(body.get("dt", 1), "dt")
            if dt <= 0:
                raise ValueError("dt 必须为正整数")
            CONSOLE.advance(dt)
            return CONSOLE.view()
        raise ValueError("未知操作")


def main():
    port = PORT
    args = sys.argv[1:]
    if args:
        port = int(args[0])
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"AgentSwitch 操作台 http://127.0.0.1:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
