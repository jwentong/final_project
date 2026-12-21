"""本机单用户实验操作台。网页、命令行回放共用同一个事件引擎。"""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import argparse
import heapq
import json
import re
import sys
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from student import Switch

MODES = ("custom", "static", "random", "round_robin", "least_load")


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w.-]{1,24}", value):
        raise ValueError("标识只能含文字、数字、点、下划线或短线，长度 1 至 24。")
    return value


def number(value, upper=999):
    n = int(value)
    if not 1 <= n <= upper:
        raise ValueError(f"数值须在 1 到 {upper} 之间。")
    return n


class Lab:
    def __init__(self, mode="custom"):
        self.switch = Switch()
        self.mode = mode
        self.clock = self.seq = self.cost = 0
        self.pending, self.log = [], []
        self.nodes, self.tasks, self.ends = {}, {}, {}
        self.register("A", "math", 1, 4, 3)
        self.register("B", "math", 1, 4, 6)
        self.register("C", "code", 2, 3, 2)

    def register(self, name, skills, capacity, delay, cost):
        a = dict(id=name, skills=skills.split(","), capacity=capacity, delay=delay, cost=cost)
        self.nodes[name] = a
        self.fire("register", agent=a)

    def schedule(self, time, kind, **fields):
        self.seq += 1
        heapq.heappush(self.pending, (time, int(kind == "done"), self.seq, kind, fields))

    def fire(self, kind, **fields):
        event = dict(type=kind, time=self.clock, mode=self.mode, **fields)
        actions = self.switch.step(event)
        for action in actions:
            op, key, *args = action
            if op == "start":
                node = self.nodes[args[0]]
                self.cost += node["cost"]
                # 保留旧回执以演示交换机如何处理改路前的返回消息。
                self.schedule(self.clock + node["delay"], "done", id=key, agent=node["id"])
            elif op != "found":
                self.ends[key] = [op, self.clock]
        self.log.append(dict(event=event, actions=actions, snapshot=self.switch.snapshot(),
                             cost=self.cost))

    def command(self, data):
        op = data["op"]
        if op == "reset":
            if data.get("mode") not in MODES:
                raise ValueError("未知策略")
            self.__init__(data["mode"])
        elif op == "advance":
            until = self.clock + number(data["seconds"])
            while self.pending and self.pending[0][0] <= until:
                self.clock, _, _, kind, fields = heapq.heappop(self.pending)
                if kind != "tick" or fields["id"] not in self.ends:
                    self.fire(kind, **fields)
            self.clock = until
            self.fire("tick")
        elif op == "register":
            skills = ",".join(identifier(s.strip()) for s in data["skills"].split(","))
            self.register(identifier(data["id"]), skills, number(data["capacity"], 32),
                          number(data["delay"]), number(data["cost"]))
        elif op in ("offline", "cancel"):
            self.fire(op, id=identifier(data["id"]))
        elif op in ("discover", "request"):
            skill = identifier(data["skill"])
            target = identifier(data["target"]) if data.get("target") else None
            if op == "discover":
                self.fire(op, skill=skill, target=target)
            else:
                key = identifier(data["id"])
                deps = [identifier(t.strip()) for t in data.get("deps", "").split(",") if t.strip()]
                task = dict(id=key, skill=skill, deadline=self.clock + number(data["ttl"]),
                            target=target, deps=deps)
                if key not in self.tasks:
                    self.tasks[key] = task
                    self.schedule(task["deadline"], "tick", id=key)
                self.fire("request", task=task)
        else:
            raise ValueError("未知操作")
        return self.state()

    def state(self):
        return dict(now=self.clock, mode=self.mode, nodes=self.nodes, tasks=self.tasks,
                    ends=self.ends, cost=self.cost, snapshot=self.switch.snapshot(), log=self.log[-80:])


def demo():
    lab = Lab("static")
    lab.command(dict(op="discover", skill="math"))
    lab.command(dict(op="request", id="T1", skill="math", target="A", ttl=10))
    lab.command(dict(op="advance", seconds=4))
    assert lab.ends == {"T1": ["result", 4]} and not lab.switch.snapshot()["active"]
    print(json.dumps(dict(path="direct", trace=lab.log), ensure_ascii=False))
    for fail in (False, True):
        lab = Lab("static")
        lab.command(dict(op="advance", seconds=1))
        lab.command(dict(op="request", id="T1", skill="math", ttl=9))
        lab.command(dict(op="advance", seconds=2))
        if fail:
            lab.command(dict(op="offline", id="A"))
        lab.command(dict(op="advance", seconds=4))
        assert lab.ends == {"T1": ["result", 7 if fail else 5]}
        assert lab.cost == (9 if fail else 3)
        assert not lab.switch.snapshot()["active"]
        print(json.dumps(dict(path="failover" if fail else "normal", trace=lab.log),
                         ensure_ascii=False))


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200, mime="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/":
            return self.reply((HERE / "index.html").read_bytes(), mime="text/html")
        if self.path == "/state":
            return self.reply(self.server.lab.state())
        self.reply({}, 404)

    def do_POST(self):
        if self.path != "/command" or self.headers.get_content_type() != "application/json":
            return self.reply({}, 400)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 4096:
                raise ValueError("请求过长")
            data = json.loads(self.rfile.read(size))
            self.reply(self.server.lab.command(data))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self.reply({"error": str(exc)}, 400)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--open", action="store_true")
    p.add_argument("--port", default=8765, type=int)
    args = p.parse_args()
    if args.demo:
        demo()
    else:
        server = HTTPServer(("127.0.0.1", args.port), Handler)
        server.lab = Lab()
        url = f"http://127.0.0.1:{server.server_port}/"
        print("AgentSwitch", url, "  Ctrl+C 停止", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
