"""AgentSwitch 本地网页操作台后端（仅 Python 3.12 标准库）。

启动（在项目根目录）：
    python frontend/server.py --port 8000
然后浏览器访问 http://127.0.0.1:8000/

操作台与仿真器使用同一个 student.Switch：每次界面操作都会转换成协议事件
交给 Switch.step()，界面状态由 Switch.snapshot() 与真实事件日志生成。
本模块还维护一个轻量离散事件时钟：start 动作按节点 delay 安排 done，
request 按 deadline 安排 tick，严格遵循“同一时刻先到期、再完成、后其他输入”。
"""
import argparse
import heapq
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402

HERE = Path(__file__).resolve().parent
MODES = ("static", "random", "round_robin", "least_load", "custom")
PRESET_NODES = [
    {"id": "A", "skills": ["math"], "capacity": 2, "delay": 2, "cost": 6},
    {"id": "B", "skills": ["math"], "capacity": 1, "delay": 5, "cost": 2},
    {"id": "C", "skills": ["log"], "capacity": 2, "delay": 1, "cost": 1},
    {"id": "D", "skills": ["code", "log"], "capacity": 1, "delay": 3, "cost": 4},
]


class InteractiveLab:
    def __init__(self):
        self.lock = threading.RLock()
        self.reset(preset=True)

    # ------------------------------------------------------------------ 基础
    def reset(self, preset=True, mode="custom"):
        self.switch = Switch()
        self.mode = mode if mode in MODES else "custom"
        self.now = 0
        self.nodes = {}
        self.tasks = {}
        self.heap = []
        self.serial = 0
        self.log = []
        self.log_seq = 0
        self.task_seq = 0
        self.results = []
        if preset:
            for spec in PRESET_NODES:
                self._register(spec, now=0, quiet=False)

    def _push(self, when, priority, kind, payload):
        self.serial += 1
        heapq.heappush(self.heap, (when, priority, self.serial, kind, payload))

    def _log(self, time, kind, summary, actions, mode=None):
        self.log_seq += 1
        self.log.append({
            "seq": self.log_seq, "time": time, "type": kind,
            "summary": summary, "actions": actions,
            "mode": mode or self.mode,
        })
        if len(self.log) > 400:
            del self.log[:-400]

    @staticmethod
    def _expand(action):
        op = action[0]
        if op == "start":
            return f"start {action[1]} → {action[2]}"
        if op == "found":
            return f"found {action[1]}"
        return f"{op} {action[1]}"

    # ------------------------------------------------------------------ 动作后处理
    def _process_actions(self, actions, now):
        for action in actions:
            op = action[0]
            if op == "start":
                tid, nid = action[1], action[2]
                task = self.tasks.get(tid)
                rec = self.nodes.get(nid)
                delay = rec["delay"] if rec else 1
                cost = rec["cost"] if rec else 0
                if task is not None:
                    task["status"] = "running"
                    task["agent"] = nid
                    task["start"] = now
                    task["cost"] = task.get("cost", 0) + cost
                    task["route"].append({"node": nid, "time": now})
                    task["expected_finish"] = now + delay
                self._push(now + delay, 0, "done", {"id": tid, "agent": nid})
            elif op == "result":
                tid = action[1]
                task = self.tasks.get(tid)
                if task is not None:
                    task["status"] = "done"
                    task["finish"] = now
                    task["last_agent"] = task.get("agent")
                    wait = now - task["arrival"]
                    task["service_latency"] = wait
                    self.results.append({
                        "id": tid, "finish": now, "agent": task["last_agent"],
                        "latency": wait,
                    })
            elif op == "expire":
                task = self.tasks.get(action[1])
                if task is not None:
                    task["status"] = "expired"
                    task["last_agent"] = task.get("agent")
                    task["finish"] = now
            elif op == "reject":
                task = self.tasks.get(action[1])
                if task is not None:
                    task["status"] = "rejected"
            elif op == "cancelled":
                task = self.tasks.get(action[1])
                if task is not None:
                    task["status"] = "cancelled"
                    task["last_agent"] = task.get("agent")
            elif op == "found":
                pass

    def _send(self, etype, now, summary=None, **fields):
        event = {"type": etype, "time": now, "mode": self.mode}
        event.update(fields)
        actions = self.switch.step(event)
        if actions is None:
            actions = []
        self._process_actions(actions, now)
        self._reconcile()
        if summary is None:
            summary = etype
        self._log(now, etype, summary, actions)
        return actions

    def _reconcile(self):
        """以 Switch 快照为准校正本地任务状态（如节点下线导致执行中任务被改派）。"""
        snap = self.switch.snapshot()
        active = snap["active"]
        for tid, task in self.tasks.items():
            if task["status"] == "running" and tid not in active:
                task["status"] = "waiting"
                task["agent"] = None
                task["start"] = None
                task["expected_finish"] = None
            elif task["status"] == "running":
                task["agent"] = active[tid]

    # ------------------------------------------------------------------ 时钟推进
    def _drain_until(self, target):
        while self.heap and self.heap[0][0] <= target:
            when, _, _, kind, payload = heapq.heappop(self.heap)
            self.now = when
            if kind == "done":
                tid, agent = payload["id"], payload["agent"]
                task = self.tasks.get(tid)
                # 与 simulator.py 一致：仅当前执行者且完成时刻匹配的回执才送达交换机
                if (task is None or task.get("status") != "running"
                        or task.get("agent") != agent
                        or task.get("expected_finish") != when):
                    continue
                self._send("done", when, summary=f"节点 {agent} 完成 {tid} 的回执",
                           id=tid, agent=agent)
            elif kind == "tick":
                tid = payload["id"]
                task = self.tasks.get(tid)
                if task is None or task.get("status") not in ("waiting", "running"):
                    continue
                self._send("tick", when, summary=f"截止时刻 {when}s 检查到期任务（{tid}）",
                           id=tid)

    # ------------------------------------------------------------------ 用户操作
    def set_mode(self, mode):
        with self.lock:
            if mode not in MODES:
                raise ValueError("不支持的策略")
            self.mode = mode
            self._log(self.now, "mode", f"切换路由策略为 {mode}", [])
            return self.state()

    def advance(self, dt):
        with self.lock:
            if not isinstance(dt, (int, float)) or dt <= 0:
                raise ValueError("推进时间必须大于 0")
            target = self.now + int(dt)
            self._drain_until(target)
            self.now = target
            return self.state()

    def _check_node(self, node):
        nid = str(node.get("id", "")).strip()
        if not nid:
            raise ValueError("节点编号不能为空")
        if len(nid) > 24:
            raise ValueError("节点编号不超过 24 个字符")
        skills = node.get("skills")
        if isinstance(skills, str):
            skills = [s.strip() for s in skills.replace("，", ",").split(",")]
        skills = [s for s in (skills or []) if s]
        if not skills:
            raise ValueError("至少填写一项服务能力")
        try:
            capacity = int(node.get("capacity", 1))
            delay = int(node.get("delay", 1))
            cost = int(node.get("cost", 1))
        except (TypeError, ValueError) as exc:
            raise ValueError("容量、耗时、成本必须为整数") from exc
        if not (1 <= capacity <= 20):
            raise ValueError("容量需在 1–20 之间")
        if not (1 <= delay <= 120):
            raise ValueError("执行耗时需在 1–120 秒之间")
        if not (0 <= cost <= 999):
            raise ValueError("单次成本需在 0–999 之间")
        return {"id": nid, "skills": skills, "capacity": capacity,
                "delay": delay, "cost": cost}

    def _register(self, node, now, quiet=False):
        spec = self._check_node(node)
        self.nodes[spec["id"]] = dict(spec)
        summary = (f"注册/更新节点 {spec['id']}：能力 {','.join(spec['skills'])}，"
                   f"容量 {spec['capacity']}，耗时 {spec['delay']}s，成本 {spec['cost']}")
        return self._send("register", now, summary=summary, agent=dict(spec))

    def register(self, node):
        with self.lock:
            self._register(node, self.now)
            return self.state()

    def toggle_node(self, node_id):
        with self.lock:
            nid = str(node_id or "").strip()
            snap = self.switch.snapshot()
            if nid not in self.nodes:
                raise ValueError(f"节点 {nid} 不存在")
            if nid in snap["online"]:
                self._send("offline", self.now, summary=f"节点 {nid} 下线，按其原顺序改派执行中任务",
                           id=nid)
            else:
                self._register(self.nodes[nid], self.now)
            return self.state()

    def submit_request(self, data):
        with self.lock:
            tid = str(data.get("id") or "").strip()
            if not tid:
                self.task_seq += 1
                tid = f"T{self.task_seq}"
                while tid in self.tasks:
                    self.task_seq += 1
                    tid = f"T{self.task_seq}"
            if len(tid) > 24:
                raise ValueError("任务编号不超过 24 个字符")
            if tid in self.tasks:
                raise ValueError(f"任务编号 {tid} 已提交过，重复请求将被交换机忽略")
            skill = str(data.get("skill") or "").strip()
            if not skill:
                raise ValueError("请填写所需服务能力")
            try:
                offset = int(data.get("deadline_offset", 20))
            except (TypeError, ValueError) as exc:
                raise ValueError("截止偏移必须为整数秒") from exc
            if offset <= 0:
                raise ValueError("截止偏移必须大于 0")
            deps = data.get("deps") or []
            if isinstance(deps, str):
                deps = [d.strip() for d in deps.replace("，", ",").split(",") if d.strip()]
            target = data.get("target")
            target = str(target).strip() if target not in (None, "", "null", "None") else None
            deadline = self.now + offset
            task = {
                "id": tid, "skill": skill, "deadline": deadline,
                "deps": list(deps), "target": target, "arrival": self.now,
                "status": "waiting", "agent": None, "start": None, "finish": None,
                "cost": 0, "route": [], "expected_finish": None,
            }
            self.tasks[tid] = task
            self._push(deadline, -1, "tick", {"id": tid})
            deps_txt = f"，依赖 {','.join(deps)}" if deps else ""
            target_txt = f"，指定 {target}" if target else ""
            self._send(
                "request", self.now,
                summary=(f"请求 {tid}：能力 {skill}，截止 t={deadline}s"
                         f"（允许 {offset}s）{deps_txt}{target_txt}"),
                task={"id": tid, "skill": skill, "deadline": deadline,
                      "deps": list(deps), "target": target},
            )
            return self.state()

    def cancel_task(self, task_id):
        with self.lock:
            tid = str(task_id or "").strip()
            if tid not in self.tasks:
                raise ValueError(f"任务 {tid} 不存在")
            self._send("cancel", self.now, summary=f"取消任务 {tid}", id=tid)
            return self.state()

    def discover(self, data):
        with self.lock:
            skill = str(data.get("skill") or "").strip()
            target = data.get("target")
            target = str(target).strip() if target not in (None, "", "null", "None") else None
            actions = self._send("discover", self.now,
                                 summary=f"查询能力 {skill}" + (f"（目标 {target}）" if target else ""),
                                 skill=skill, target=target)
            found = actions[0][1] if actions and actions[0][0] == "found" else []
            return {"found": found, "state": self.state()}

    def demo_tasks(self):
        """注入一组演示任务：并发、排队、依赖与故障改路。"""
        with self.lock:
            specs = [
                {"skill": "math", "deadline_offset": 20},
                {"skill": "math", "deadline_offset": 18},
                {"skill": "log", "deadline_offset": 15},
                {"skill": "code", "deadline_offset": 25},
            ]
            for spec in specs:
                self.submit_request(spec)
            # 若 A 在线，提交两个 math 任务后将其下线，演示故障改路
            snap = self.switch.snapshot()
            if "A" in snap["online"]:
                self.toggle_node("A")
            return self.state()

    # ------------------------------------------------------------------ 状态
    def state(self):
        with self.lock:
            snap = self.switch.snapshot()
            online = set(snap["online"])
            busy = {nid: 0 for nid in self.nodes}
            for tid, agent in snap["active"].items():
                if agent in busy:
                    busy[agent] += 1
            nodes = []
            for nid in sorted(self.nodes):
                rec = self.nodes[nid]
                b = busy.get(nid, 0)
                nodes.append({
                    **rec, "online": nid in online, "busy": b,
                    "load": round(b / rec["capacity"], 3) if rec["capacity"] else 0,
                    "active_tasks": sorted(t for t, a in snap["active"].items() if a == nid),
                })

            def task_view(tid):
                t = self.tasks[tid]
                return {
                    "id": tid, "skill": t["skill"], "deadline": t["deadline"],
                    "deps": t["deps"], "target": t["target"], "arrival": t["arrival"],
                    "status": t["status"], "agent": t.get("agent"),
                    "start": t.get("start"), "finish": t.get("finish"),
                    "cost": t.get("cost", 0), "route": t["route"],
                    "wait_left": t["deadline"] - self.now,
                }

            waiting_detail = [task_view(tid) for tid in snap["waiting"] if tid in self.tasks]
            active_detail = []
            for tid, agent in snap["active"].items():
                view = task_view(tid)
                view["agent"] = agent
                if tid in self.tasks:
                    view["start"] = self.tasks[tid].get("start")
                    rs = self.nodes.get(agent, {})
                    finish = self.tasks[tid].get("expected_finish")
                    view["expected_finish"] = finish
                    view["node_delay"] = rs.get("delay")
                active_detail.append(view)
            active_detail.sort(key=lambda x: x["id"])

            done_tasks = [t for t in self.tasks.values() if t["status"] == "done"]
            total = len(self.tasks)
            completed = len(done_tasks)
            total_cost = sum(t.get("cost", 0) for t in self.tasks.values())
            latencies = [t["finish"] - t["arrival"] for t in done_tasks if t.get("finish") is not None]
            metrics = {
                "now": self.now,
                "mode": self.mode,
                "total_tasks": total,
                "completed": completed,
                "rejected": sum(1 for t in self.tasks.values() if t["status"] == "rejected"),
                "expired": sum(1 for t in self.tasks.values() if t["status"] == "expired"),
                "cancelled": sum(1 for t in self.tasks.values() if t["status"] == "cancelled"),
                "waiting": len(snap["waiting"]),
                "active": len(snap["active"]),
                "total_cost": total_cost,
                "avg_latency": round(sum(latencies) / len(latencies), 2) if latencies else None,
                "completion_rate": round(completed / total * 100, 1) if total else 0,
                "unit_cost": round(total_cost / completed, 2) if completed else None,
                "pending_timers": len(self.heap),
            }
            recent_results = []
            for item in reversed(self.results[-30:]):
                t = self.tasks.get(item["id"], {})
                recent_results.append({
                    **item,
                    "skill": t.get("skill"),
                    "route": [r["node"] for r in t.get("route", [])],
                })
            history = []
            for t in sorted(self.tasks.values(), key=lambda x: x.get("arrival", 0), reverse=True)[:80]:
                history.append({
                    "id": t["id"], "skill": t["skill"], "status": t["status"],
                    "arrival": t["arrival"], "deadline": t["deadline"],
                    "finish": t.get("finish"), "cost": t.get("cost", 0),
                    "route": [r["node"] for r in t.get("route", [])],
                    "agent": t.get("agent") or t.get("last_agent"),
                })
            return {
                "snapshot": snap,
                "nodes": nodes,
                "waiting": waiting_detail,
                "active": active_detail,
                "results": recent_results,
                "history": history,
                "log": self.log[-160:],
                "metrics": metrics,
                "modes": list(MODES),
            }


LAB = InteractiveLab()


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentSwitchConsole/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[console] " + fmt % args + "\n")

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            data = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/state":
            self._json(200, {"ok": True, "state": LAB.state()})
            return
        self._json(404, {"ok": False, "error": "未找到资源"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/api/action":
            self._json(404, {"ok": False, "error": "未找到接口"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 131072:
                raise ValueError("请求体过大")
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8") or "{}")
            op = payload.get("op")
            message = ""
            extra = {}
            with LAB.lock:
                if op == "reset":
                    LAB.reset(preset=bool(payload.get("preset", True)),
                              mode=payload.get("mode", LAB.mode))
                    message = "操作台已重置"
                elif op == "register":
                    LAB.register(payload.get("node") or payload)
                    message = "节点已注册/更新"
                elif op == "toggle":
                    LAB.toggle_node(payload.get("id"))
                    message = "节点状态已切换"
                elif op == "request":
                    LAB.submit_request(payload)
                    message = "请求已提交"
                elif op == "cancel":
                    LAB.cancel_task(payload.get("id"))
                    message = "取消事件已处理"
                elif op == "discover":
                    extra = LAB.discover(payload)
                    message = "查询完成"
                elif op == "advance":
                    LAB.advance(payload.get("dt", 1))
                    message = "时间已推进"
                elif op == "set_mode":
                    LAB.set_mode(payload.get("mode"))
                    message = "策略已切换"
                elif op == "demo_tasks":
                    LAB.demo_tasks()
                    message = "已注入演示任务并下线 A 节点"
                else:
                    raise ValueError("未知操作")
                state = LAB.state()
            resp = {"ok": True, "message": message, "state": state}
            if "found" in extra:
                resp["found"] = extra["found"]
            self._json(200, resp)
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"ok": False, "error": str(exc)})


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 网页操作台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"AgentSwitch 操作台已启动：http://{args.host}:{args.port}/  （Ctrl+C 退出）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
