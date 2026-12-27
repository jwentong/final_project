"""AgentSwitch 本地交互式可视化操作台后端（仅依赖 Python 3.12 标准库）。

直接驱动项目根目录 student.py 中的真实 Switch 实例，通过 HTTP JSON API 向网页提供
实时拓扑、动态转发路径、节点负载、路由切换、等待队列、故障改路与性能指标。

启动方式（在项目根目录执行）：
    python frontend/server.py --port 8765
随后用浏览器打开 http://127.0.0.1:8765
"""
import argparse
from collections import Counter
import heapq
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402


class LiveSession:
    """封装真实 Switch 实例与离散事件推进引擎，支持在线交互操作。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.mode = "custom"
        self.now = 0
        self.serial = 0
        self.task_seq = 0
        self.pending = []           # (time, priority, serial, event)
        self.all_nodes = {}         # id -> node metadata + online bool
        self.live_tasks = {}        # tid -> task dict
        self.task_meta = {}         # tid -> {submit, deadline, status, node, finish, skill, deps, target}
        self.running = {}           # tid -> (node_id, finish_time)
        self.completed = set()
        self.submitted = {}         # tid -> submit_time
        self.usage = Counter()
        self.capacity = Counter()
        self.load = Counter()
        self.total_cost = 0
        self.latency_sum = 0.0
        self.rejected = 0
        self.expired = 0
        self.cancelled = 0
        self.logs = []              # 最近事件与动作日志
        self.last_flows = []        # 最近一次转发/交付/故障动画记录

    def _accumulate(self, target_time):
        dt = target_time - self.now
        if dt > 0:
            for nid, nd in self.all_nodes.items():
                if nd["online"]:
                    self.capacity[nid] += dt * nd["capacity"]
                    self.usage[nid] += dt * self.load[nid]
            self.now = target_time

    def _enqueue(self, ev, priority=1):
        self.serial += 1
        heapq.heappush(self.pending, (ev["time"], priority, self.serial, ev))

    def _apply_event(self, ev):
        """将事件送入真实 Switch.step() 并按 simulator.py 同等口径更新观测状态。"""
        self._accumulate(ev["time"])
        kind = ev["type"]
        key = ev.get("id")

        # 跳过已失效的计划 tick（任务已结束）
        if kind == "tick" and key is not None and key not in self.live_tasks:
            return []

        if kind == "register":
            a = ev["agent"]
            aid = a["id"]
            was_online = aid in self.all_nodes and self.all_nodes[aid]["online"]
            self.all_nodes[aid] = {
                "id": aid,
                "skills": list(a["skills"]),
                "capacity": int(a["capacity"]),
                "delay": int(a["delay"]),
                "cost": int(a["cost"]),
                "online": True,
                "primary_skill": a["skills"][0] if a["skills"] else "general",
            }
            if not was_online:
                self.load[aid] = 0
        elif kind == "offline":
            if key in self.all_nodes:
                self.all_nodes[key]["online"] = False
            self.load[key] = 0
            for tid, (nid, _) in list(self.running.items()):
                if nid == key:
                    del self.running[tid]
                    if tid in self.task_meta:
                        self.task_meta[tid]["status"] = "waiting"
                        self.task_meta[tid]["node"] = None
                        self.task_meta[tid]["finish"] = None
        elif kind == "request":
            t = ev["task"]
            tid = t["id"]
            if tid not in self.submitted:
                self.live_tasks[tid] = t
                self.submitted[tid] = self.now
                self.task_meta[tid] = {
                    "id": tid,
                    "skill": t["skill"],
                    "deadline": t["deadline"],
                    "deps": list(t["deps"]),
                    "target": t["target"],
                    "submit": self.now,
                    "status": "waiting",
                    "node": None,
                    "finish": None,
                }
                self._enqueue({"type": "tick", "time": t["deadline"], "id": tid}, priority=-1)

        payload = dict(ev, mode=self.mode)
        actions = self.switch.step(payload)

        flows = []
        for act in actions:
            op = act[0]
            if op == "found":
                continue
            tid = act[1]
            if op == "start":
                node_id = act[2]
                nd = self.all_nodes[node_id]
                finish = self.now + nd["delay"]
                self.running[tid] = (node_id, finish)
                self.load[node_id] += 1
                self.total_cost += nd["cost"]
                self.task_meta[tid]["status"] = "active"
                self.task_meta[tid]["node"] = node_id
                self.task_meta[tid]["finish"] = finish
                self._enqueue({"type": "done", "time": finish, "id": tid, "agent": node_id}, priority=0)
                flows.append({"type": "start", "task": tid, "node": node_id, "time": self.now})
            elif op == "result":
                if tid in self.running:
                    old_node = self.running.pop(tid)[0]
                    self.load[old_node] = max(0, self.load[old_node] - 1)
                    flows.append({"type": "result", "task": tid, "node": old_node, "time": self.now})
                self.live_tasks.pop(tid, None)
                self.completed.add(tid)
                allow = max(1, self.task_meta[tid]["deadline"] - self.submitted[tid])
                self.latency_sum += (self.now - self.submitted[tid]) / allow
                self.task_meta[tid]["status"] = "completed"
                self.task_meta[tid]["finish"] = self.now
            elif op == "expire":
                if tid in self.running:
                    old_node = self.running.pop(tid)[0]
                    self.load[old_node] = max(0, self.load[old_node] - 1)
                self.live_tasks.pop(tid, None)
                self.expired += 1
                if tid in self.task_meta:
                    self.task_meta[tid]["status"] = "expired"
                flows.append({"type": "expire", "task": tid, "time": self.now})
            elif op == "reject":
                self.live_tasks.pop(tid, None)
                self.rejected += 1
                if tid in self.task_meta:
                    self.task_meta[tid]["status"] = "rejected"
                flows.append({"type": "reject", "task": tid, "time": self.now})
            elif op == "cancelled":
                if tid in self.running:
                    old_node = self.running.pop(tid)[0]
                    self.load[old_node] = max(0, self.load[old_node] - 1)
                self.live_tasks.pop(tid, None)
                self.cancelled += 1
                if tid in self.task_meta:
                    self.task_meta[tid]["status"] = "cancelled"
                flows.append({"type": "cancelled", "task": tid, "time": self.now})

        if flows:
            self.last_flows = flows
        elif kind == "done":
            # 标记被忽略的过期回执，便于演示故障恢复与旧回执过滤
            self.last_flows = [{"type": "stale_ignored", "task": key, "node": ev.get("agent"), "time": self.now}]

        self.logs.append({
            "time": self.now,
            "mode": self.mode,
            "event": ev,
            "actions": actions,
            "note": "忽略旧回执" if (kind == "done" and not actions) else "",
        })
        if len(self.logs) > 120:
            self.logs = self.logs[-120:]
        return actions

    def _drain_until(self, target_time):
        ran = []
        while self.pending and self.pending[0][0] <= target_time:
            _, _, _, ev = heapq.heappop(self.pending)
            ran.append({"event": ev, "actions": self._apply_event(ev)})
        if target_time > self.now:
            self._accumulate(target_time)
        return ran

    def register_node(self, node_id, skills, capacity, delay, cost):
        with self.lock:
            ev = {
                "type": "register",
                "time": self.now,
                "agent": {
                    "id": node_id,
                    "skills": skills,
                    "capacity": int(capacity),
                    "delay": int(delay),
                    "cost": int(cost),
                },
            }
            return self._apply_event(ev)

    def toggle_node(self, node_id):
        with self.lock:
            nd = self.all_nodes.get(node_id)
            if not nd:
                raise ValueError(f"未知节点 {node_id}")
            if nd["online"]:
                return self._apply_event({"type": "offline", "time": self.now, "id": node_id})
            return self._apply_event({
                "type": "register",
                "time": self.now,
                "agent": {
                    "id": nd["id"],
                    "skills": list(nd["skills"]),
                    "capacity": nd["capacity"],
                    "delay": nd["delay"],
                    "cost": nd["cost"],
                },
            })

    def submit_task(self, skill, allow, deps=None, target=None, task_id=None):
        with self.lock:
            if not task_id:
                self.task_seq += 1
                task_id = f"T{self.task_seq}"
            ev = {
                "type": "request",
                "time": self.now,
                "task": {
                    "id": task_id,
                    "skill": skill,
                    "deadline": self.now + int(allow),
                    "deps": list(deps or []),
                    "target": target if target else None,
                },
            }
            return self._apply_event(ev)

    def cancel_task(self, task_id):
        with self.lock:
            return self._apply_event({"type": "cancel", "time": self.now, "id": task_id})

    def step_time(self, delta=1, to_next=False):
        with self.lock:
            if to_next:
                # 跳过已经结束任务残留的 tick
                while self.pending and self.pending[0][3]["type"] == "tick" and self.pending[0][3].get("id") not in self.live_tasks:
                    heapq.heappop(self.pending)
                if not self.pending:
                    self._accumulate(self.now + 1)
                    return []
                next_t = self.pending[0][0]
                return self._drain_until(next_t)
            return self._drain_until(self.now + int(delta))

    def load_preset(self, name):
        with self.lock:
            self.reset()
            if name == "fault":
                # 故障改路与旧回执过滤经典场景（对应 PPT 第 13–16 页）
                self._apply_event({"type": "register", "time": 0, "agent": {"id": "A", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 2}})
                self._apply_event({"type": "register", "time": 0, "agent": {"id": "B", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 2}})
                self._apply_event({"type": "request", "time": 0, "task": {"id": "T1", "skill": "math", "deadline": 20, "deps": [], "target": None}})
                self.task_seq = 1
                self._drain_until(1)
                self._apply_event({"type": "offline", "time": 1, "id": "A"})
            elif name == "dag":
                # 并行与汇合协作场景（根 -> 双并行分支 -> 汇合）
                self._apply_event({"type": "register", "time": 0, "agent": {"id": "A1", "skills": ["log"], "capacity": 1, "delay": 2, "cost": 3}})
                self._apply_event({"type": "register", "time": 0, "agent": {"id": "A2", "skills": ["log"], "capacity": 1, "delay": 4, "cost": 2}})
                self._apply_event({"type": "register", "time": 0, "agent": {"id": "B1", "skills": ["traffic"], "capacity": 1, "delay": 3, "cost": 2}})
                self._apply_event({"type": "register", "time": 0, "agent": {"id": "C1", "skills": ["merge"], "capacity": 1, "delay": 2, "cost": 3}})
                self._apply_event({"type": "request", "time": 0, "task": {"id": "R0", "skill": "log", "deadline": 25, "deps": [], "target": None}})
                self._apply_event({"type": "request", "time": 0, "task": {"id": "T1", "skill": "log", "deadline": 25, "deps": ["R0"], "target": None}})
                self._apply_event({"type": "request", "time": 0, "task": {"id": "T2", "skill": "traffic", "deadline": 25, "deps": ["R0"], "target": None}})
                self._apply_event({"type": "request", "time": 0, "task": {"id": "J3", "skill": "merge", "deadline": 25, "deps": ["T1", "T2"], "target": None}})
                self.task_seq = 4
            else:
                # 异构多能力网络（快贵 vs 慢便宜 + 突发混合请求）
                nodes = [
                    {"id": "A1", "skills": ["math"], "capacity": 2, "delay": 2, "cost": 7},
                    {"id": "A2", "skills": ["math"], "capacity": 2, "delay": 5, "cost": 2},
                    {"id": "A3", "skills": ["math"], "capacity": 1, "delay": 3, "cost": 4},
                    {"id": "B1", "skills": ["code"], "capacity": 1, "delay": 2, "cost": 6},
                    {"id": "B2", "skills": ["code"], "capacity": 2, "delay": 6, "cost": 2},
                    {"id": "C1", "skills": ["analysis"], "capacity": 2, "delay": 3, "cost": 3},
                ]
                for nd in nodes:
                    self._apply_event({"type": "register", "time": 0, "agent": nd})
                reqs = [
                    ("T1", "math", 6, []),    # 紧时限 -> 优先快节点 A1/A3
                    ("T2", "math", 22, []),   # 松时限 -> 优先便宜节点 A2
                    ("T3", "math", 24, []),   # 松时限 -> 便宜节点 A2
                    ("T4", "code", 18, []),
                    ("T5", "analysis", 20, []),
                    ("T6", "math", 15, ["T1"]),
                ]
                for tid, sk, allow, deps in reqs:
                    self._apply_event({"type": "request", "time": 0, "task": {"id": tid, "skill": sk, "deadline": allow, "deps": deps, "target": None}})
                self.task_seq = len(reqs)

    def get_state(self):
        with self.lock:
            snap = self.switch.snapshot()
            n = len(self.submitted)
            succ = len(self.completed)
            rate = (succ / n) if n else 0.0
            lat = ((self.latency_sum + (n - succ)) / n) if n else 0.0
            cost = (self.total_cost / succ) if succ else None

            pools = {}
            for nid, nd in self.all_nodes.items():
                sk = nd["primary_skill"]
                pools.setdefault(sk, {})[nid] = self.usage[nid] / max(1.0, self.capacity[nid])
            fair_vals = []
            for pool in pools.values():
                xs = list(pool.values())
                if sum(xs) > 0:
                    fair_vals.append((sum(xs) ** 2) / (len(xs) * sum(x * x for x in xs)))
            fairness = (sum(fair_vals) / len(fair_vals)) if fair_vals else 1.0
            if succ and cost is not None:
                P = 0.40 * rate + 0.25 * (1.0 - lat) + rate * (0.20 * min(1.0, 4.0 / cost) + 0.15 * fairness)
            else:
                P = 0.0

            nodes_out = []
            for nid in sorted(self.all_nodes.keys()):
                nd = dict(self.all_nodes[nid])
                nd["busy"] = self.load[nid] if nd["online"] else 0
                nd["active_tasks"] = [t for t, a in snap["active"].items() if a == nid]
                nodes_out.append(nd)

            next_ev = None
            for t_ev, _, _, ev in sorted(self.pending):
                if ev["type"] == "tick" and ev.get("id") not in self.live_tasks:
                    continue
                next_ev = {"time": t_ev, "type": ev["type"], "id": ev.get("id")}
                break

            return {
                "now": self.now,
                "mode": self.mode,
                "snapshot": snap,
                "nodes": nodes_out,
                "tasks": list(self.task_meta.values()),
                "metrics": {
                    "submitted": n,
                    "completed": succ,
                    "expired": self.expired,
                    "rejected": self.rejected,
                    "cancelled": self.cancelled,
                    "rate": round(rate, 4),
                    "latency": round(lat, 4),
                    "cost": round(cost, 2) if cost is not None else None,
                    "fairness": round(fairness, 4),
                    "P": round(P, 4),
                    "total_cost": self.total_cost,
                },
                "next_event": next_ev,
                "last_flows": self.last_flows,
                "logs": list(reversed(self.logs[-30:])),
            }


SESSION = LiveSession()
SESSION.load_preset("hetero")
INDEX_HTML = (Path(__file__).resolve().parent / "index.html").read_text(encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def log_message(self, fmt, *args):
        return  # 静默控制台日志保持清爽

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = INDEX_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/state":
            self._send_json(SESSION.get_state())
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        try:
            body = self._read_json()
            if self.path == "/api/mode":
                mode = body.get("mode", "custom")
                if mode not in ("static", "random", "round_robin", "least_load", "custom"):
                    raise ValueError("不支持的路由策略")
                with SESSION.lock:
                    SESSION.mode = mode
            elif self.path == "/api/preset":
                SESSION.load_preset(body.get("name", "hetero"))
            elif self.path == "/api/reset":
                with SESSION.lock:
                    SESSION.reset()
            elif self.path == "/api/step":
                SESSION.step_time(delta=body.get("delta", 1), to_next=bool(body.get("to_next", False)))
            elif self.path == "/api/node/register":
                skills = [s.strip() for s in str(body.get("skills", "math")).split(",") if s.strip()]
                SESSION.register_node(
                    str(body["id"]).strip(),
                    skills or ["math"],
                    int(body.get("capacity", 1)),
                    int(body.get("delay", 3)),
                    int(body.get("cost", 3)),
                )
            elif self.path == "/api/node/toggle":
                SESSION.toggle_node(str(body["id"]))
            elif self.path == "/api/task/submit":
                deps = [d.strip() for d in str(body.get("deps", "")).split(",") if d.strip()]
                SESSION.submit_task(
                    skill=str(body.get("skill", "math")).strip(),
                    allow=int(body.get("allow", 15)),
                    deps=deps,
                    target=str(body.get("target", "")).strip() or None,
                    task_id=str(body.get("id", "")).strip() or None,
                )
            elif self.path == "/api/task/cancel":
                SESSION.cancel_task(str(body["id"]))
            else:
                self._send_json({"error": "Not found"}, 404)
                return
            self._send_json(SESSION.get_state())
        except Exception as exc:
            self._send_json({"error": str(exc)}, 400)


def main():
    parser = argparse.ArgumentParser(description="AgentSwitch 交互式可视化操作台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"AgentSwitch 操作台已启动：http://{args.host}:{args.port} （Ctrl+C 退出）", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
