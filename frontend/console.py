"""本地离散事件操作台。所有选路与任务终态由 student.Switch 决定。"""
from collections import Counter
from copy import deepcopy
import heapq
import itertools
import re

from frontend.routing import ObservedSwitch

MODES = ("static", "random", "round_robin", "least_load", "custom")
TERMINAL = {"result": "success", "expire": "expired", "reject": "rejected",
            "cancelled": "cancelled"}
DEFAULT_NODES = (
    {"id": "A01", "skills": ["math", "code"], "capacity": 2, "delay": 5, "cost": 3},
    {"id": "A02", "skills": ["math", "search"], "capacity": 1, "delay": 3, "cost": 4},
    {"id": "A03", "skills": ["search", "text"], "capacity": 2, "delay": 6, "cost": 2},
    {"id": "A04", "skills": ["code", "text"], "capacity": 1, "delay": 4, "cost": 5},
)
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,24}$")


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}必须为 {low}～{high} 的整数")
    return value


def identifier(value, name):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError(f"{name}限 1～24 个英文字母、数字、下划线或横线")
    return value


def skill_name(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 24:
        raise ValueError("能力名称长度须为 1～24 个字符")
    return value.strip()


class Console:
    """与真实 Switch 联动的事件驱动器；动作记录、时间和费用由驱动器维护。"""

    def __init__(self, demo=False):
        self.reset(demo=demo)

    def reset(self, demo=False):
        self.now = 0
        self.mode = "custom"
        self.catalog = {}
        self.switch = ObservedSwitch(self.catalog)
        self.tasks = {}
        self.logs = []
        self.pending = []
        self.active_attempt = {}
        self._serial = itertools.count()
        self.next_id = 1
        self.latest_discovery = None
        self.cost = 0
        self.usage_seconds = Counter()
        self.capacity_seconds = Counter()
        for node in DEFAULT_NODES:
            self.register(deepcopy(node))
        if demo:
            for skill in ("math", "math", "math", "math", "search", "text"):
                self.request(skill, 24)
            self.advance(1)

    def _clock(self, time):
        if time < self.now:
            raise ValueError("仿真时钟不可倒退")
        dt = time - self.now
        for node_id, node in self.switch.nodes.items():
            self.usage_seconds[node_id] += node["busy"] * dt
            # 缩容不抢占，旧会话保留的并发位在释放之前仍计入有效容量。
            self.capacity_seconds[node_id] += max(node["capacity"], node["busy"]) * dt
        self.now = time

    def _enqueue(self, time, priority, kind, task_id, agent=None, attempt=None):
        heapq.heappush(self.pending, (time, priority, next(self._serial),
                                      kind, task_id, agent, attempt))

    def _log(self, event, actions, source="switch", **extra):
        self.logs.append({"seq": len(self.logs) + 1, "time": self.now,
                          "source": source, "event": deepcopy(event),
                          "actions": deepcopy(actions), **extra})

    def _stop_attempt(self, tid, reason):
        idx = self.active_attempt.pop(tid, None)
        if idx is not None:
            attempt = self.tasks[tid]["attempts"][idx]
            attempt.update(status=reason, end=self.now)

    def _dispatch_event(self, kind, **fields):
        event = {"type": kind, "time": self.now, "mode": self.mode, **fields}
        # 离线中断会使旧回执失效；先记录被中断的实际会话。
        if kind == "offline":
            for tid, owner in self.switch.snapshot()["active"].items():
                if owner == fields["id"]:
                    self._stop_attempt(tid, "interrupted")
        actions = self.switch.step(event)
        for action in actions:
            op = action[0]
            if op == "found":
                self.latest_discovery = {"skill": fields["skill"], "target": fields.get("target"),
                                         "nodes": list(action[1]), "time": self.now}
                continue
            tid = action[1]
            rec = self.tasks[tid]
            if op == "start":
                node_id = action[2]
                node = self.switch.nodes[node_id]
                attempt = {"route": self.switch.decisions.pop(tid),
                           "agent": node_id, "start": self.now,
                           "finish": self.now + node["delay"], "cost": node["cost"],
                           "status": "running", "end": None}
                rec["attempts"].append(attempt)
                idx = len(rec["attempts"]) - 1
                self.active_attempt[tid] = idx
                self.cost += node["cost"]
                self._enqueue(attempt["finish"], 0, "done", tid, node_id, idx)
            elif op in TERMINAL:
                if op == "reject":
                    rec["route"] = self.switch.explain(rec, self.mode, self.now)
                terminal = TERMINAL[op]
                self._stop_attempt(tid, terminal)
                rec["terminal"] = terminal
                rec["end"] = self.now
            else:
                raise RuntimeError(f"无法识别的核心动作: {op}")
        self._log(event, actions)
        return actions

    def _valid_event(self, item):
        _, _, _, kind, tid, agent, attempt = item
        if kind == "tick":
            return self.tasks[tid]["terminal"] is None
        return (kind == "done" and self.active_attempt.get(tid) == attempt
                and self.switch.active.get(tid) == agent)

    def _next_time(self):
        # 堆中保留旧回执，实际跨过它时仍可记日志。读取状态不推进时钟。
        return min((item[0] for item in self.pending if self._valid_event(item)), default=None)

    def _advance_to(self, target):
        while self.pending and self.pending[0][0] <= target:
            item = heapq.heappop(self.pending)
            time, _, _, kind, tid, agent, attempt = item
            self._clock(time)
            if kind == "tick":
                if self._valid_event(item):
                    self._dispatch_event("tick", id=tid)
            elif kind == "done":
                # 与教师仿真器相同，仅送入当前仍然有效的执行回执。
                # 额外展示真实被驱动器丢弃的旧回执，便于课堂说明改路。
                if self._valid_event(item):
                    self._dispatch_event("done", id=tid, agent=agent)
                else:
                    self._log({"type": "discarded_done", "id": tid, "agent": agent,
                               "time": self.now, "mode": self.mode}, [],
                              source="driver", reason="会话已失效，未传入 Switch")
        self._clock(target)

    def advance(self, seconds):
        integer(seconds, "推进秒数", 1, 3600)
        self._advance_to(self.now + seconds)

    def next_event(self):
        target = self._next_time()
        if target is not None:
            self._advance_to(target)

    def register(self, node):
        nid = identifier(node.get("id"), "节点编号")
        if nid not in self.catalog and len(self.catalog) >= 12:
            raise ValueError("操作台最多管理 12 个节点")
        if not isinstance(node.get("skills"), list) or not node["skills"] or len(node["skills"]) > 8:
            raise ValueError("请提供 1～8 项能力")
        val = {"id": nid, "skills": list(dict.fromkeys(skill_name(s) for s in node["skills"])),
               "capacity": integer(node.get("capacity"), "容量", 1, 16),
               "delay": integer(node.get("delay"), "服务时延", 1, 3600),
               "cost": integer(node.get("cost"), "单次费用", 0, 1000)}
        self.catalog[nid] = val
        self._dispatch_event("register", agent=deepcopy(val))

    def offline(self, node_id):
        identifier(node_id, "节点编号")
        if node_id not in self.switch.nodes:
            raise ValueError("该节点当前并非在线")
        self._dispatch_event("offline", id=node_id)

    def recover(self, node_id):
        identifier(node_id, "节点编号")
        if node_id not in self.catalog or node_id in self.switch.nodes:
            raise ValueError("请选择已下线的节点")
        self.register(self.catalog[node_id])

    def capacity(self, node_id, value):
        identifier(node_id, "节点编号")
        if node_id not in self.catalog:
            raise ValueError("节点不存在")
        value = integer(value, "容量", 1, 16)
        node = dict(self.catalog[node_id], capacity=value)
        if node_id in self.switch.nodes:
            self.register(node)
        else:
            # 离线配置仅在恢复注册时正式进入核心。
            self.catalog[node_id] = node
            self._log({"type": "offline_config", "id": node_id, "capacity": value,
                       "time": self.now, "mode": self.mode}, [], source="driver")

    def request(self, skill, duration, target=None, deps=None, task_id=None):
        skill = skill_name(skill)
        duration = integer(duration, "允许时长", 1, 3600)
        if target is not None:
            identifier(target, "指定节点")
            if target not in self.catalog:
                raise ValueError("指定节点不存在")
        if deps is None:
            deps = []
        if not isinstance(deps, list) or len(deps) > 20:
            raise ValueError("前驱任务最多 20 项")
        if any(not isinstance(x, str) or x not in self.tasks for x in deps):
            raise ValueError("前驱任务必须填写已提交的任务编号")
        if len(self.tasks) >= 1000:
            raise ValueError("任务数已达 1000，请重置会话")
        if task_id is None:
            while f"T{self.next_id:03d}" in self.tasks:
                self.next_id += 1
            task_id = f"T{self.next_id:03d}"
            self.next_id += 1
        else:
            identifier(task_id, "任务编号")
            if task_id in self.tasks:
                raise ValueError("任务编号已存在")
        task = {"id": task_id, "skill": skill, "deadline": self.now+duration,
                "target": target, "deps": list(dict.fromkeys(deps))}
        self.tasks[task_id] = {**task, "arrival": self.now, "terminal": None,
                               "end": None, "attempts": []}
        self._enqueue(task["deadline"], -1, "tick", task_id)
        self._dispatch_event("request", task=task)
        return task_id

    def discover(self, skill, target=None):
        skill = skill_name(skill)
        if target is not None:
            identifier(target, "指定节点")
        self._dispatch_event("discover", skill=skill, target=target)

    def cancel(self, task_id):
        if not isinstance(task_id, str) or task_id not in self.tasks:
            raise ValueError("任务不存在")
        if self.tasks[task_id]["terminal"] is not None:
            raise ValueError("任务已经结束")
        self._dispatch_event("cancel", id=task_id)

    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError("未知调度策略")
        self.mode = mode
        self._log({"type": "mode", "mode": mode, "time": self.now}, [], source="driver")

    def workflow(self):
        if len(self.tasks) > 996:
            raise ValueError("任务数量不足以添加四个协作任务")
        root = self.request("math", 35)
        a = self.request("code", 35, deps=[root])
        b = self.request("search", 35, deps=[root])
        self.request("text", 35, deps=[a, b])

    def command(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("请求必须是 JSON 对象")
        action = payload.get("action")
        if action == "reset":
            self.reset()
        elif action == "demo":
            self.reset(demo=True)
        elif action == "advance":
            self.advance(payload.get("seconds"))
        elif action == "next":
            self.next_event()
        elif action == "mode":
            self.set_mode(payload.get("mode"))
        elif action == "request":
            self.request(payload.get("skill"), payload.get("duration"),
                         payload.get("target"), payload.get("deps"))
        elif action == "discover":
            self.discover(payload.get("skill"), payload.get("target"))
        elif action == "offline":
            self.offline(payload.get("id"))
        elif action == "recover":
            self.recover(payload.get("id"))
        elif action == "capacity":
            self.capacity(payload.get("id"), payload.get("capacity"))
        elif action == "register":
            node = payload.get("node")
            if not isinstance(node, dict):
                raise ValueError("节点必须是对象")
            self.register(node)
        elif action == "cancel":
            self.cancel(payload.get("id"))
        elif action == "workflow":
            self.workflow()
        else:
            raise ValueError("未知操作")

    def state(self, full_log=False):
        snap = self.switch.snapshot()
        nodes = [dict(self.catalog[nid], online=nid in self.switch.nodes,
                      busy=self.switch.nodes[nid]["busy"] if nid in self.switch.nodes else 0)
                 for nid in sorted(self.catalog)]
        discovery = deepcopy(self.latest_discovery)
        if discovery:
            discovery["nodes"] = sorted(n["id"] for n in self.switch._matching_nodes(
                discovery["skill"], discovery["target"]))
            discovery["as_of"] = self.now
        tasks = []
        # 前驱只能指向更早提交的任务，按插入顺序即可传递失败根因。
        failures = {}
        for tid, rec in self.tasks.items():
            status = rec["terminal"]
            if status is None:
                status = "running" if tid in snap["active"] else "waiting"
            details = deepcopy(rec)
            causes = {}
            for parent in rec["deps"]:
                causes.update(failures.get(parent, {}))
            if status in ("waiting", "expired") and causes:
                details["blocked_by"] = causes
                failures[tid] = causes
            elif status in ("cancelled", "expired", "rejected"):
                failures[tid] = {tid: status}
            if status == "waiting" and self.switch.completed.issuperset(rec["deps"]):
                details["route"] = self.switch.explain(rec, self.mode, self.now)
            tasks.append({**details, "status": status,
                          "current_agent": snap["active"].get(tid),
                          "total_cost": sum(a["cost"] for a in rec["attempts"])})
        success = [t for t in tasks if t["status"] == "success"]
        capacity = sum(self.capacity_seconds.values())
        metrics = {"submitted": len(tasks), "success": len(success),
                   "running": len(snap["active"]), "waiting": len(snap["waiting"]),
                   "terminal": sum(t["terminal"] is not None for t in tasks),
                   "cost": self.cost,
                   "completion_rate": len(success)/len(tasks) if tasks else None,
                   "cost_per_success": self.cost/len(success) if success else None,
                   "mean_delay": sum(t["end"]-t["arrival"] for t in success)/len(success) if success else None,
                   "utilization": sum(self.usage_seconds.values())/capacity if capacity else None}
        return {"time": self.now, "mode": self.mode, "snapshot": snap, "nodes": nodes,
                "tasks": tasks, "metrics": metrics, "logs": deepcopy(self.logs if full_log else self.logs[-120:]),
                "log_count": len(self.logs), "latest_discovery": discovery,
                "next_event_time": self._next_time()}
