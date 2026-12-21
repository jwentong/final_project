"""AgentSwitch 操作台。

启动：python frontend/console.py [--port 8000] [--no-browser]
只用标准库。页面显示的在线、排队、执行状态全部取自同一个 Switch 的 snapshot()，
结果、路径和费用取自真实的事件日志。
"""
import argparse
import heapq
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task  # noqa: E402
from simulator import scenario  # noqa: E402
from student import Switch  # noqa: E402

MODES = ["custom", "static", "random", "round_robin", "least_load"]
TERMINAL = {"result", "reject", "expire", "cancelled"}


class Session:
    """一次演示：一个 Switch、一个仿真时钟、一份事件日志。

    模拟节点按登记的 delay 定时发回执。节点下线后，已经发出的旧回执照样会到，
    由交换机判断要不要理会。
    """

    def __init__(self, mode="custom"):
        self.switch = Switch()
        self.mode = mode
        self.now = 0
        self.agents = {}        # 登记资料，只用来画节点和计算回执时刻
        self.tasks = {}         # 请求资料
        self.log = []
        self.pending = []       # 未来事件：(时刻, 优先级, 序号, 事件)
        self.serial = 0

    def schedule(self, e, priority):
        self.serial += 1
        heapq.heappush(self.pending, (e["time"], priority, self.serial, e))

    def feed(self, e):
        """送入一个事件，记录动作和处理后的快照。"""
        kind = e["type"]
        if kind == "register":
            self.agents[e["agent"]["id"]] = e["agent"]
        elif kind == "request" and e["task"]["id"] not in self.tasks:
            t = e["task"]
            self.tasks[t["id"]] = dict(t, arrived=e["time"])
            self.schedule(event("tick", max(t["deadline"], e["time"]), id=t["id"]), -1)
        actions = self.switch.step(dict(e, mode=self.mode))
        for action in actions:
            if action[0] == "start":
                node = self.agents[action[2]]
                self.schedule(event("done", e["time"] + node["delay"], id=action[1], agent=action[2]), 0)
        self.log.append(dict(n=len(self.log) + 1, time=e["time"], event=e, actions=actions,
                             snapshot=self.switch.snapshot()))
        return actions

    def advance(self, seconds):
        """推进时钟。同一时刻先到期，再回执，最后是预先排好的外部输入。"""
        end = self.now + seconds
        while self.pending and self.pending[0][0] <= end:
            when, _, _, e = heapq.heappop(self.pending)
            self.now = max(self.now, when)
            if e["type"] == "tick" and not self.alive(e["id"]):
                continue
            self.feed(e)
        self.now = end

    def next_event(self):
        """直接跳到下一个有事情发生的时刻。"""
        while self.pending:
            when, _, _, e = self.pending[0]
            if e["type"] == "tick" and not self.alive(e["id"]):
                heapq.heappop(self.pending)
                continue
            self.advance(max(0, when - self.now))
            return

    def alive(self, key):
        snap = self.switch.snapshot()
        return key in snap["active"] or key in snap["waiting"]

    def play(self, events):
        """载入预设事件，按时间排队，不立即执行。"""
        for e in events:
            self.schedule(e, 1)
        self.advance(0)

    def state(self):
        """页面需要的全部数据。终态、路径和费用由日志逐条推出。"""
        results, routes, bill = [], {}, 0
        for row in self.log:
            for op, *rest in row["actions"]:
                if op == "start":
                    key, node = rest
                    cost = next(r["event"]["agent"]["cost"] for r in reversed(self.log[:row["n"]])
                                if r["event"]["type"] == "register" and r["event"]["agent"]["id"] == node)
                    routes.setdefault(key, []).append(dict(node=node, time=row["time"], cost=cost))
                    bill += cost
                elif op in TERMINAL:
                    results.append(dict(id=rest[0], outcome=op, time=row["time"],
                                        arrived=self.tasks[rest[0]]["arrived"]))
        for item in results:
            item["route"] = routes.get(item["id"], [])
        return dict(now=self.now, mode=self.mode, modes=MODES, snapshot=self.switch.snapshot(),
                    agents=sorted(self.agents.values(), key=lambda a: (len(a["id"]), a["id"])),
                    tasks=self.tasks, routes=routes, results=results, bill=bill,
                    submitted=len(self.tasks), log=self.log[-200:], pending=len(self.pending))


def preset(name):
    """任务书图 2 的两条路径，以及教师场景的小规模版本。"""
    start = [register(agent("A", delay=4, cost=3)), register(agent("B", delay=4, cost=2)),
             request(task("T1", deadline=10), 1)]
    if name == "normal":
        return start, "static"
    if name == "failover":
        return start + [event("offline", 3, id="A")], "static"
    if name == "parallel":
        return [register(agent("A", delay=3)), register(agent("B", delay=5)), request(task("root")),
                request(task("left", deps=["root"])), request(task("right", deps=["root"])),
                request(task("join", deadline=30, deps=["left", "right"]))], "custom"
    if name.startswith("group") and name[5:] in set("12345678"):
        return scenario(int(name[5:]), 42, 40), "custom"
    raise ValueError("没有这个预设场景")


def positive(value, label, low=1):
    number = int(value)
    if number < low:
        raise ValueError(f"{label}不能小于 {low}")
    return number


class Console:
    """把页面操作翻译成交换机事件。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.session = Session()
        self.session.play([register(agent("A", ["math"], 2, 3, 4)), register(agent("B", ["math", "code"], 1, 5, 2)),
                           register(agent("C", ["code", "search"], 2, 4, 3))])

    def handle(self, op, data):
        with self.lock:
            s = self.session
            if op == "request":
                key = str(data.get("id") or "").strip() or f"T{len(s.tasks) + 1}"
                skill = str(data.get("skill") or "").strip()
                if not skill:
                    raise ValueError("请填写需要的能力")
                s.feed(request(task(key, skill, s.now + positive(data.get("window", 20), "允许时长"),
                                    [d.strip() for d in str(data.get("deps") or "").replace("，", ",").split(",") if d.strip()],
                                    data.get("target") or None), s.now))
            elif op == "register":
                key = str(data.get("id") or "").strip()
                skills = [x.strip() for x in str(data.get("skills") or "").replace("，", ",").split(",") if x.strip()]
                if not key or not skills:
                    raise ValueError("请填写节点编号和至少一种能力")
                s.feed(register(agent(key, skills, positive(data.get("capacity", 1), "容量"),
                                      positive(data.get("delay", 3), "耗时"), positive(data.get("cost", 2), "费用", 0)), s.now))
            elif op == "online":
                s.feed(register(s.agents[data["id"]], s.now))
            elif op == "offline":
                s.feed(event("offline", s.now, id=data["id"]))
            elif op == "cancel":
                s.feed(event("cancel", s.now, id=data["id"]))
            elif op == "discover":
                s.feed(event("discover", s.now, skill=str(data.get("skill") or ""), target=data.get("target") or None))
            elif op == "advance":
                s.advance(positive(data.get("seconds", 1), "推进秒数"))
            elif op == "next":
                s.next_event()
            elif op == "mode":
                if data.get("mode") not in MODES:
                    raise ValueError("没有这种策略")
                s.mode = data["mode"]
            elif op == "preset":
                events, mode = preset(str(data.get("name")))
                self.session = Session(data["mode"] if data.get("mode") in MODES else mode)
                self.session.play(events)
            elif op == "reset":
                self.session = Session(s.mode)
            elif op != "state":
                raise ValueError("不支持的操作")
            return self.session.state()


def make_server(port):
    console = Console()
    page = (Path(__file__).with_name("index.html")).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, kind="application/json; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(200, page, "text/html; charset=utf-8")
            else:
                self.reply(404, b"{}")

        def do_POST(self):
            # 只接受 JSON，其他网页无法用普通表单替用户操作
            if self.headers.get("Content-Type") != "application/json":
                return self.reply(415, b"{}")
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                answer, code = console.handle(self.path.strip("/"), data), 200
            except (ValueError, KeyError, TypeError) as exc:
                answer, code = {"error": str(exc)}, 400
            self.reply(code, json.dumps(answer, ensure_ascii=False).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.console = console
    return server


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 操作台")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = make_server(args.port)
    url = f"http://127.0.0.1:{server.server_port}/"
    print("操作台已启动：", url, "（按 Ctrl+C 结束）")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
