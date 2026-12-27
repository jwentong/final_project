"""AgentSwitch 核心交换机实现（仅依赖 Python 3.12 标准库与 baselines.py）。"""
import random
from baselines import choose


class Switch:
    """应用层 AI 智能体任务交换机（初版 v1：实现完整协议状态机与基线调度）。"""

    def __init__(self):
        self.nodes = {}          # id -> {"id", "skills", "capacity", "delay", "cost", "busy"}
        self.live = {}           # task_id -> task dict
        self.waiting = []        # 等待队列（按入队顺序存放 task_id）
        self.active = {}         # task_id -> node_id
        self.completed = set()   # 已按时交付的 task_id
        self.seen = set()        # 已提交过的 task_id（防重复请求）
        self.rng = random.Random(42)
        self.cursor = 0

    def _eligible_online(self, task):
        skill = task["skill"]
        target = task.get("target")
        return [
            node for node in self.nodes.values()
            if skill in node["skills"] and (target is None or node["id"] == target)
        ]

    def _free_candidates(self, task):
        return [
            node for node in self._eligible_online(task)
            if node["busy"] < node["capacity"]
        ]

    def _select_node(self, task, free, mode):
        if not free:
            return None
        if mode in ("random", "round_robin", "least_load", "static"):
            return choose(free, mode, self.cursor, self.rng)
        # v1 初版 custom 暂用最简静态/低成本启发式，待后续基于自拟测试与 H1-H8 基准调优
        return min(free, key=lambda a: (a["cost"], a["delay"], a["id"]))

    def _dispatch_ready(self, now, mode):
        actions = []
        remaining = []
        for tid in self.waiting:
            task = self.live.get(tid)
            if task is None:
                continue
            if now >= task["deadline"]:
                remaining.append(tid)
                continue
            if not self.completed.issuperset(task["deps"]):
                remaining.append(tid)
                continue
            free = self._free_candidates(task)
            chosen = self._select_node(task, free, mode)
            if chosen is None:
                remaining.append(tid)
                continue
            chosen["busy"] += 1
            self.active[tid] = chosen["id"]
            self.cursor += 1
            actions.append(["start", tid, chosen["id"]])
        self.waiting = remaining
        return actions

    def _expire_due(self, now):
        actions = []
        expired_ids = [
            tid for tid, task in self.live.items()
            if task["deadline"] <= now
        ]
        if not expired_ids:
            return actions
        expired_set = set(expired_ids)
        self.waiting = [tid for tid in self.waiting if tid not in expired_set]
        for tid in expired_ids:
            node_id = self.active.pop(tid, None)
            if node_id is not None and node_id in self.nodes:
                self.nodes[node_id]["busy"] = max(0, self.nodes[node_id]["busy"] - 1)
            del self.live[tid]
            actions.append(["expire", tid])
        return actions

    def step(self, event):
        """处理当前事件，返回动作列表。"""
        kind = event["type"]
        now = event["time"]
        mode = event.get("mode", "static")

        if kind == "register":
            a = event["agent"]
            aid = a["id"]
            prev_busy = self.nodes[aid]["busy"] if aid in self.nodes else 0
            self.nodes[aid] = {
                "id": aid,
                "skills": list(a["skills"]),
                "capacity": a["capacity"],
                "delay": a["delay"],
                "cost": a["cost"],
                "busy": prev_busy,
            }
            return []

        if kind == "offline":
            aid = event["id"]
            self.nodes.pop(aid, None)
            interrupted = [tid for tid, nid in self.active.items() if nid == aid]
            for tid in interrupted:
                del self.active[tid]
                if tid in self.live:
                    self.waiting.append(tid)
            return self._dispatch_ready(now, mode)

        if kind == "discover":
            skill = event.get("skill")
            target = event.get("target")
            matched = sorted(
                aid for aid, node in self.nodes.items()
                if (skill is None or skill in node["skills"])
                and (target is None or aid == target)
            )
            return [["found", matched]]

        if kind == "request":
            task = event["task"]
            tid = task["id"]
            if tid in self.seen:
                return []
            self.seen.add(tid)
            if now >= task["deadline"]:
                return [["expire", tid]]
            if not self._eligible_online(task):
                return [["reject", tid]]
            self.live[tid] = task
            self.waiting.append(tid)
            return self._dispatch_ready(now, mode)

        if kind == "done":
            tid = event["id"]
            aid = event["agent"]
            if self.active.get(tid) != aid or tid not in self.live:
                return []
            task = self.live[tid]
            del self.active[tid]
            if aid in self.nodes:
                self.nodes[aid]["busy"] = max(0, self.nodes[aid]["busy"] - 1)
            del self.live[tid]
            if now >= task["deadline"]:
                actions = [["expire", tid]]
            else:
                self.completed.add(tid)
                actions = [["result", tid]]
            actions.extend(self._dispatch_ready(now, mode))
            return actions

        if kind == "cancel":
            tid = event["id"]
            if tid not in self.live:
                return []
            node_id = self.active.pop(tid, None)
            if node_id is not None and node_id in self.nodes:
                self.nodes[node_id]["busy"] = max(0, self.nodes[node_id]["busy"] - 1)
            self.waiting = [x for x in self.waiting if x != tid]
            del self.live[tid]
            actions = [["cancelled", tid]]
            actions.extend(self._dispatch_ready(now, mode))
            return actions

        if kind == "tick":
            actions = self._expire_due(now)
            if actions:
                actions.extend(self._dispatch_ready(now, mode))
            return actions

        return []

    def snapshot(self):
        """返回当前交换机状态：在线节点升序、等待队列按入队顺序、活动会话映射。"""
        return {
            "online": sorted(self.nodes.keys()),
            "waiting": list(self.waiting),
            "active": dict(self.active),
        }
