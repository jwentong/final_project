# -*- coding: utf-8 -*-
"""AgentSwitch 本地交互操作台：标准库 HTTP 服务 + 真实 student.Switch。

启动（项目根目录）：
    python frontend/server.py
然后浏览器访问 http://127.0.0.1:8765/ 。

界面所有显示来自同一个 Switch 实例：注册、下线、请求、取消、推进时钟都会
转换成协议事件交给 Switch.step；start 动作按节点真实 delay 生成 done 回执，
tick 按任务绝对 deadline 投递。没有预填状态或伪造结果。
"""
import argparse
import heapq
import json
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from student import Switch  # noqa: E402

STATIC = {"index.html": "text/html; charset=utf-8", "style.css": "text/css; charset=utf-8",
          "app.js": "application/javascript; charset=utf-8"}


class ConsoleEngine:
    """小的离散事件驱动器：只生成当前事件，调度与业务动作全部由 Switch 决定。"""

    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.now = 0.0
        self.mode = "custom"
        self.serial = 0
        self.seq = 0
        self.heap = []
        self.nodes = {}
        self.tasks = {}
        self.task_order = []
        self.active_node = {}
        self.results = []
        self.paid_cost = 0.0
        self.log = []
        self.task_counter = 0
        self._record_input("reset", {}, [])

    def _record_input(self, kind, fields, actions):
        self.seq += 1
        self.log.append({"seq": self.seq, "time": self.now, "event": dict(type=kind, time=self.now,
                         mode=self.mode, **fields), "actions": actions})
        if len(self.log) > 400:
            self.log = self.log[-400:]

    def _push(self, when, priority, event):
        self.serial += 1
        heapq.heappush(self.heap, (when, priority, self.serial, event))

    def _step(self, event):
        actions = self.switch.step(event)
        kind = event["type"]
        fields = {k: v for k, v in event.items() if k not in ("type", "time", "mode")}
        self._record_input(kind, fields, actions)
        for action in actions:
            op = action[0]
            if op == "start":
                tid, node = action[1], action[2]
                self.active_node[tid] = node
                info = self.nodes[node]
                self.paid_cost += info["cost"]
                self._push(self.now + info["delay"], 0,
                           {"type": "done", "time": self.now + info["delay"], "mode": self.mode,
                            "id": tid, "agent": node})
            elif op in ("result", "expire", "reject", "cancelled"):
                tid = action[1]
                status = {"result": "已完成", "expire": "已超时", "reject": "已拒绝",
                          "cancelled": "已取消"}[op]
                task = self.tasks.get(tid, {})
                node = self.active_node.pop(tid, None)
                self.results.append({"task": tid, "status": status, "node": node,
                                     "arrived": task.get("arrived"), "finished": self.now,
                                     "window": task.get("window"), "skill": task.get("skill")})
        return actions

    def set_mode(self, mode):
        with self.lock:
            if mode not in ("static", "random", "round_robin", "least_load", "custom"):
                raise ValueError("未知策略")
            self.mode = mode

    def register(self, payload):
        with self.lock:
            aid = str(payload.get("id", "")).strip()
            if not aid or len(aid) > 24:
                raise ValueError("节点编号需为1～24个字符")
            skills = payload.get("skills", [])
            if isinstance(skills, str):
                skills = [s.strip() for s in skills.replace("，", ",").split(",") if s.strip()]
            if not skills:
                raise ValueError("至少声明一种能力")
            capacity = int(payload.get("capacity", 1))
            delay = float(payload.get("delay", 2))
            cost = float(payload.get("cost", 2))
            if not (1 <= capacity <= 64) or not (0.1 <= delay <= 120) or not (0 <= cost <= 1000):
                raise ValueError("容量/时延/费用超出操作台范围")
            if delay.is_integer():
                delay = int(delay)
            if cost.is_integer():
                cost = int(cost)
            agent = {"id": aid, "skills": skills, "capacity": capacity, "delay": delay, "cost": cost}
            self.nodes[aid] = dict(agent)
            return self._step({"type": "register", "time": self.now, "mode": self.mode, "agent": agent})

    def offline(self, payload):
        with self.lock:
            aid = str(payload.get("id", ""))
            if aid not in self.nodes:
                raise ValueError("节点不存在")
            return self._step({"type": "offline", "time": self.now, "mode": self.mode, "id": aid})

    def request(self, payload):
        with self.lock:
            skill = str(payload.get("skill", "")).strip()
            if not skill:
                raise ValueError("请填写任务所需能力")
            window = float(payload.get("window", 12))
            if not (0.5 <= window <= 3600):
                raise ValueError("允许时长超出范围")
            self.task_counter += 1
            tid = "T%d" % self.task_counter
            target = payload.get("target") or None
            deps = payload.get("deps") or []
            task = {"id": tid, "skill": skill, "deadline": self.now + window, "deps": deps,
                    "target": target}
            self.tasks[tid] = {"arrived": self.now, "window": window, "skill": skill,
                               "deadline": self.now + window, "target": target, "deps": deps}
            self.task_order.append(tid)
            actions = self._step({"type": "request", "time": self.now, "mode": self.mode, "task": task})
            # 回执计划在绝对 deadline 到达；即使任务已提前终结，Switch 也会忽略迟到 tick。
            self._push(task["deadline"], -1, {"type": "tick", "time": task["deadline"],
                                              "mode": self.mode, "id": tid})
            return actions

    def cancel(self, payload):
        with self.lock:
            tid = str(payload.get("id", ""))
            if tid not in self.tasks:
                raise ValueError("任务不存在")
            return self._step({"type": "cancel", "time": self.now, "mode": self.mode, "id": tid})

    def advance(self, payload):
        with self.lock:
            dt = float(payload.get("dt", 1))
            if not (0 < dt <= 120):
                raise ValueError("推进步长需在(0,120]秒内")
            target = self.now + dt
            # 先投递目标区间内已排定的 done/tick，顺序为(时刻,优先级,序号)。
            actions = []
            while self.heap and self.heap[0][0] <= target + 1e-9:
                when, _, _, event = heapq.heappop(self.heap)
                self.now = when
                actions.extend(self._step(event))
            self.now = target
            return actions

    def demo(self):
        with self.lock:
            self.reset()
            for a in ({"id": "A", "skills": ["math", "analysis"], "capacity": 1, "delay": 2, "cost": 6},
                      {"id": "B", "skills": ["math", "analysis"], "capacity": 2, "delay": 4, "cost": 2},
                      {"id": "C", "skills": ["code", "search"], "capacity": 1, "delay": 1, "cost": 1},
                      {"id": "D", "skills": ["code", "search"], "capacity": 3, "delay": 6, "cost": 2}):
                self.register(a)

    def state(self):
        with self.lock:
            snap = self.switch.snapshot()
            online = set(snap["online"])
            active = snap["active"]
            waiting = snap["waiting"]
            nodes = []
            for aid in sorted(set(self.nodes) | online):
                info = self.nodes.get(aid, {"id": aid, "skills": [], "capacity": 0, "delay": 0, "cost": 0})
                running = sorted(tid for tid, n in active.items() if n == aid)
                busy = len(running)
                status = "offline" if aid not in online else ("full" if busy >= info["capacity"] else
                                                             ("busy" if busy else "idle"))
                nodes.append({"id": aid, "online": aid in online, "skills": [str(s) for s in sorted(info["skills"])],
                              "capacity": info["capacity"], "delay": info["delay"], "cost": info["cost"],
                              "busy": busy, "load": (busy / info["capacity"]) if info["capacity"] else 0,
                              "status": status, "running": running})
            done = {r["task"] for r in self.results if r["status"] == "已完成"}
            active_cards = []
            for tid in sorted(active, key=lambda x: self.tasks.get(x, {}).get("arrived", 0)):
                task = self.tasks.get(tid, {})
                node = self.nodes.get(active[tid], {})
                active_cards.append({"id": tid, "node": active[tid], "skill": task.get("skill"),
                                     "arrived": task.get("arrived"), "deadline": task.get("deadline"),
                                     "arrival": task.get("arrived"), "window": task.get("window")})
            waiting_cards = []
            for tid in waiting:
                task = self.tasks.get(tid, {})
                blocked = [d for d in task.get("deps", []) if d not in done]
                waiting_cards.append({"id": tid, "skill": task.get("skill"), "arrived": task.get("arrived"),
                                      "deadline": task.get("deadline"), "target": task.get("target"),
                                      "reason": "前驱未完成" if blocked else "等待可用容量",
                                      "blocked_by": blocked})
            success = sum(r["status"] == "已完成" for r in self.results)
            terminated = len(self.results)
            return {"time": self.now, "mode": self.mode, "snapshot": snap, "nodes": nodes,
                    "active_cards": active_cards, "waiting_cards": waiting_cards,
                    "results": list(reversed(self.results[-100:])), "log": list(self.log[-160:]),
                    "summary": {"requests": self.task_counter, "success": success, "terminated": terminated,
                                "active": len(active), "waiting": len(waiting),
                                "completion_pct": (100 * success / self.task_counter) if self.task_counter else 0,
                                "paid_cost": self.paid_cost},
                    "pending_receipts": len(self.heap)}


ENGINE = ConsoleEngine()


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentSwitchConsole/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    def _bytes(self, status, data, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._bytes(status, data, "application/json; charset=utf-8")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            return self._json(200, ENGINE.state())
        name = "index.html" if path == "/" else path.lstrip("/")
        if name in STATIC:
            target = (HERE / name).resolve()
            if target.parent == HERE:
                return self._bytes(200, target.read_bytes(), STATIC[name])
        return self._json(404, {"error": "未找到资源"})

    def do_POST(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return self._json(404, {"error": "未知接口"})
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length > 200000:
                raise ValueError("请求体过大")
            payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            handlers = {"/api/reset": lambda p: ENGINE.reset(), "/api/demo": lambda p: ENGINE.demo(),
                        "/api/register": ENGINE.register, "/api/offline": ENGINE.offline,
                        "/api/request": ENGINE.request, "/api/cancel": ENGINE.cancel,
                        "/api/advance": ENGINE.advance,
                        "/api/mode": lambda p: ENGINE.set_mode(str(p.get("mode", "")))}
            if path not in handlers:
                return self._json(404, {"error": "未知接口"})
            with ENGINE.lock:
                actions = handlers[path](payload)
                state = ENGINE.state()
            return self._json(200, {"ok": True, "actions": actions, "state": state})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            return self._json(400, {"ok": False, "error": str(exc), "state": ENGINE.state()})
        except Exception as exc:  # 操作台把后端异常转为可见错误，不伪造成功状态
            return self._json(500, {"ok": False, "error": type(exc).__name__ + ": " + str(exc)})


def main():
    ap = argparse.ArgumentParser(description="AgentSwitch 本地交互操作台")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"AgentSwitch 操作台：http://{args.host}:{args.port}/  （Ctrl+C 退出）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
