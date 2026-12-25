"""本地事件驱动操作台。在项目根目录执行 py -3.12 -m frontend.app。"""

import argparse
import heapq
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from student import Switch


MODES = ("static", "random", "round_robin", "least_load", "custom")
SCENES = ("demo", "fault", "queue", "join", "timeout", "empty")
FILES = {"/": ("index.html", "text/html"),
         "/app.js": ("app.js", "text/javascript"),
         "/style.css": ("style.css", "text/css")}
ROOT = Path(__file__).parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Console:
    """一个场景只有一台交换机。操作台仅推进时间、投递事件和记录输出。"""

    def __init__(self, scene="demo", mode="custom"):
        require(scene in SCENES and mode in MODES, "未知场景或策略")
        self.switch = Switch()
        self.scene, self.mode, self.now = scene, mode, 0
        self.jobs, self.nodes = {}, {}
        self.history, self.receipts = [], []
        self.total_cost = 0
        self.dispatch_no = 0
        for aid, skills, capacity, delay, cost in [
            ("A", ["math"], 1, 4, 6),
            ("B", ["math"], 1, 4, 2),
            ("C", ["text"], 2, 3, 3),
            ("D", ["image", "text"], 2, 5, 4)
        ]:
            node = dict(id=aid, skills=skills, capacity=capacity, delay=delay, cost=cost)
            self.nodes[aid] = node
            self.event("register", agent=node.copy())

        if scene == "demo":
            self.request("text", 15)
            self.advance(3)
            self.request("math", 15)
            self.advance(1)
            self.request("math", 15)
            self.request("math", 15)
            self.request("image", 15)
        elif scene == "fault":
            self.advance(1)
            self.request("math", 9)
        elif scene == "queue":
            for _ in range(4):
                self.request("math", 20)
        elif scene == "join":
            self.request("math", 25)
            self.request("text", 25, deps=["T1"])
            self.request("image", 25, deps=["T1"])
            self.request("math", 25, deps=["T2", "T3"])
        elif scene == "timeout":
            self.request("math", 4, "A")
            self.request("math", 15, "A")

    def request(self, skill, ttl, target=None, deps=None):
        require(skill in ("math", "text", "image"), "请选择服务能力")
        require(type(ttl) is int and 1 <= ttl <= 120, "允许时长应为 1 至 120 的整数")
        require(target is None or target in self.nodes, "未知目标")
        tid = f"T{len(self.jobs) + 1}"
        task = dict(id=tid, skill=skill, target=target, deps=deps or [],
                    deadline=self.now + ttl)
        self.jobs[tid] = dict(**task, arrival=self.now, routes=[], cost=0,
                              end=None, result=None)
        self.event("request", task=task)
        return tid

    def event(self, kind, **fields):
        event = dict(type=kind, time=self.now, mode=self.mode, **fields)
        actions = self.switch.step(event)
        for action in actions:
            op, tid = action[:2]
            job = self.jobs[tid]
            if op == "start":
                aid = action[2]
                node = self.nodes[aid]
                finish = self.now + node["delay"]
                # 保留故障前的回执，按原完成时刻送达，交由交换机判断是否有效。
                self.dispatch_no += 1
                heapq.heappush(self.receipts, (finish, self.dispatch_no, tid, aid))
                job["routes"].append(dict(node=aid, start=self.now, due=finish,
                                           dispatch=self.dispatch_no,
                                           mode=self.mode, cost=node["cost"]))
                job["cost"] += node["cost"]
                self.total_cost += node["cost"]
            elif op in ("result", "reject", "expire", "cancelled"):
                job.update(end=self.now, result=op)
        self.history.append(dict(event=event, actions=actions, snapshot=self.switch.snapshot()))

    def advance(self, seconds):
        for _ in range(seconds):
            self.now += 1
            self.event("tick")
            while self.receipts and self.receipts[0][0] <= self.now:
                _, version, tid, aid = heapq.heappop(self.receipts)
                # 若又改派回同一节点，旧的同名回执无法用协议字段区分。
                # 在本地事件源丢弃已失效的同节点定时器，异节点旧回执照常送达。
                latest = self.jobs[tid]["routes"][-1]
                if latest["dispatch"] != version and latest["node"] == aid:
                    continue
                self.event("done", id=tid, agent=aid)

    def control(self, data):
        op = data.get("op")
        if op == "advance":
            seconds = data.get("seconds", 1)
            require(type(seconds) is int and 1 <= seconds <= 30, "无效的时间步长")
            self.advance(seconds)
        elif op == "submit":
            count = data.get("count", 1)
            require(type(count) is int and 1 <= count <= 10, "每次可发起 1 至 10 个任务")
            for _ in range(count):
                self.request(data.get("skill"), data.get("ttl"), data.get("target"))
        elif op == "cancel":
            tid = data.get("id")
            require(tid in self.jobs and not self.jobs[tid]["result"], "任务已结束或不存在")
            self.event("cancel", id=tid)
        elif op in ("online", "offline", "capacity"):
            aid = data.get("id")
            require(aid in self.nodes, "无效节点")
            if op == "offline":
                self.event("offline", id=aid)
            else:
                if op == "capacity":
                    n = data.get("capacity")
                    snap = self.switch.snapshot()
                    require(aid in snap["online"], "请先上线节点")
                    require(type(n) is int and 1 <= n <= 6, "容量范围为 1 至 6")
                    require(n >= list(snap["active"].values()).count(aid), "容量不能低于当前占用")
                    self.nodes[aid]["capacity"] = n
                self.event("register", agent=self.nodes[aid].copy())
        elif op == "mode":
            require(data.get("mode") in MODES, "未知策略")
            self.mode = data["mode"]
        else:
            raise ValueError("未知操作")

    def state(self):
        # 常规刷新只传输近期事件，完整输入、输出和快照可由导出功能获取。
        recent = []
        for entry in reversed(self.history):
            if entry["event"]["type"] == "tick" and not entry["actions"]:
                continue
            recent.append(entry)
            if len(recent) == 60:
                break
        return dict(time=self.now, mode=self.mode, scene=self.scene,
                    nodes=self.nodes, jobs=list(self.jobs.values()),
                    snapshot=self.switch.snapshot(), cost=self.total_cost,
                    logs=recent, pending=len(self.receipts))


class Handler(BaseHTTPRequestHandler):
    def send_data(self, body, mime="application/json", status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.path == "/export":
            self.send_header("Content-Disposition", 'attachment; filename="agentswitch-log.json"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        lab = self.server.lab
        if self.path in FILES:
            name, mime = FILES[self.path]
            self.send_data((ROOT / name).read_bytes(), mime)
        elif self.path == "/state":
            self.send_data(lab.state())
        elif self.path == "/export":
            self.send_data(dict(state=lab.state(), history=lab.history))
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/control":
            return self.send_error(404)
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if self.headers.get("Origin") != origin or self.headers.get_content_type() != "application/json":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            require(0 < size <= 4096, "请求长度无效")
            data = json.loads(self.rfile.read(size))
            require(isinstance(data, dict), "无效请求")
            if data.get("op") == "reset":
                self.server.lab = Console(data.get("scene"), data.get("mode"))
            else:
                self.server.lab.control(data)
            self.send_data(self.server.lab.state())
        except (ValueError, TypeError, KeyError) as exc:
            self.send_data({"error": str(exc)}, status=400)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.lab = Console()
        print(f"AgentSwitch   http://127.0.0.1:{server.server_port}   Ctrl+C 停止", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
