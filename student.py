"""AgentSwitch：面向 AI Agents 的应用层任务交换机（学生实现）。

仅使用 Python 3.12 标准库；对外接口为 class Switch 的 step(event) 与 snapshot()。
协议字段与动作定义见 PROTOCOL.md。
"""
import os
import random

try:                      # 评测环境会把 baselines.py 与 worker.py 一起放入
    from baselines import choose as _baseline_choose
except Exception:         # 作为单文件导入时也不影响 Switch 工作
    _baseline_choose = None


# ---------------------------------------------------------------------------
# custom 策略参数（可由 results/tune.py 通过环境变量调参；默认值为最终选定值）
# ---------------------------------------------------------------------------
W_DELAY = float(os.environ.get("AS_W_DELAY", "1.0"))   # 时延项：delay / 剩余时间
W_COST = float(os.environ.get("AS_W_COST", "0.35"))    # 成本项：cost / 4
W_LOAD = float(os.environ.get("AS_W_LOAD", "0.30"))    # 瞬时负载均衡：load / capacity
W_UTIL = float(os.environ.get("AS_W_UTIL", "12.0"))    # 累计利用率均衡（用于 Jain 公平）


class Switch:
    def __init__(self):
        self.nodes = {}        # id -> {"id","skills","capacity","delay","cost"}
        self.load = {}         # id -> 已占用并发位
        self.tasks = {}        # id -> {"task","arrival","seq","state"}
        self.waiting = []      # 等待队列（task id，入队顺序）
        self.active = {}       # task id -> node id
        self.completed = set() # 已成功交付的任务
        self.seen = set()      # 出现过的任务 id（重复请求判定）
        self.cursor = 0        # round_robin 游标
        self.rng = random.Random(42)
        self.seq = 0
        self.mode = "custom"
        # 时间加权的累计占用/容量（用于公平性评估的辅助量）
        self.usage = {}
        self.cap_time = {}
        self.last_time = 0

    def _account(self, now):
        dt = now - self.last_time
        if dt > 0:
            for nid, n in self.nodes.items():
                self.usage[nid] = self.usage.get(nid, 0) + dt * self.load.get(nid, 0)
                self.cap_time[nid] = self.cap_time.get(nid, 0) + dt * n["capacity"]
            self.last_time = now

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------
    def snapshot(self):
        return {"online": sorted(self.nodes),
                "waiting": list(self.waiting),
                "active": dict(self.active)}

    def step(self, event):
        now = event.get("time", 0)
        self._account(now)
        mode = event.get("mode")
        if mode is not None:
            self.mode = mode
        kind = event.get("type")
        if kind == "register":
            return self._on_register(event, now)
        if kind == "offline":
            return self._on_offline(event, now)
        if kind == "discover":
            return self._on_discover(event)
        if kind == "request":
            return self._on_request(event, now)
        if kind == "done":
            return self._on_done(event, now)
        if kind == "cancel":
            return self._on_cancel(event, now)
        if kind == "tick":
            return self._on_tick(now)
        return []

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------
    def _on_register(self, event, now):
        a = event["agent"]
        nid = a["id"]
        self.nodes[nid] = {"id": nid,
                           "skills": list(a.get("skills", [])),
                           "capacity": int(a.get("capacity", 1)),
                           "delay": a.get("delay", 0),
                           "cost": a.get("cost", 0)}
        self.load.setdefault(nid, 0)     # 重复注册保留已有占用
        self.usage.setdefault(nid, 0)
        self.cap_time.setdefault(nid, 0)
        return self._dispatch(now)

    def _on_offline(self, event, now):
        nid = event.get("id")
        if nid not in self.nodes:
            return []
        del self.nodes[nid]
        pre = [tid for tid, node in self.active.items() if node == nid]
        for tid in pre:
            del self.active[tid]
            self.tasks[tid]["state"] = "waiting"
        self.load[nid] = 0
        if pre:
            pre.sort(key=lambda tid: self.tasks[tid]["seq"])
            self.waiting = pre + self.waiting      # 中断的任务排到队首
        return self._dispatch(now)

    def _on_discover(self, event):
        skill = event.get("skill")
        target = event.get("target")
        ids = [nid for nid, n in self.nodes.items()
               if (target is None or nid == target) and skill in n["skills"]]
        return [["found", sorted(ids)]]

    def _on_request(self, event, now):
        task = event["task"]
        tid = task["id"]
        if tid in self.seen:
            return []
        self.seen.add(tid)
        self.seq += 1
        self.tasks[tid] = {"task": task, "arrival": now, "seq": self.seq,
                           "state": "waiting"}
        if not self._has_match(task):
            self.tasks[tid]["state"] = "rejected"
            return [["reject", tid]]
        self.waiting.append(tid)
        return self._dispatch(now)

    def _on_done(self, event, now):
        tid = event.get("id")
        agent = event.get("agent")
        if tid not in self.active or self.active[tid] != agent:
            return []                      # 陈旧回执：忽略
        task = self.tasks[tid]["task"]
        if now >= task["deadline"]:
            return self._expire(tid) + self._dispatch(now)
        del self.active[tid]
        self.load[agent] -= 1
        self.tasks[tid]["state"] = "done"
        self.completed.add(tid)
        actions = [["result", tid]]
        actions.extend(self._dispatch(now))
        return actions

    def _on_cancel(self, event, now):
        tid = event.get("id")
        info = self.tasks.get(tid)
        if info is None:
            return []
        if tid in self.active:
            nid = self.active.pop(tid)
            self.load[nid] -= 1
            info["state"] = "cancelled"
            actions = [["cancelled", tid]]
            actions.extend(self._dispatch(now))
            return actions
        if tid in self.waiting:
            self.waiting.remove(tid)
            info["state"] = "cancelled"
            return [["cancelled", tid]]
        return []

    def _on_tick(self, now):
        expired = [tid for tid, info in self.tasks.items()
                   if info["state"] in ("waiting", "running")
                   and info["task"]["deadline"] <= now]
        expired.sort(key=lambda tid: self.tasks[tid]["seq"])
        actions = []
        for tid in expired:
            actions.extend(self._expire(tid))
        actions.extend(self._dispatch(now))
        return actions

    def _expire(self, tid):
        info = self.tasks[tid]
        if tid in self.active:
            nid = self.active.pop(tid)
            self.load[nid] -= 1
        if tid in self.waiting:
            self.waiting.remove(tid)
        info["state"] = "expired"
        return [["expire", tid]]

    # ------------------------------------------------------------------
    # 查询辅助
    # ------------------------------------------------------------------
    def _has_match(self, task):
        """是否存在（在线、能力匹配、满足 target 的）节点（不管忙闲）。"""
        tgt = task.get("target")
        skill = task["skill"]
        for nid, n in self.nodes.items():
            if tgt is not None and nid != tgt:
                continue
            if skill in n["skills"]:
                return True
        return False

    def _free_nodes(self, task):
        """在线、能力匹配、target 兼容且仍有空闲并发位的节点。"""
        out = []
        tgt = task.get("target")
        skill = task["skill"]
        for nid, n in self.nodes.items():
            if tgt is not None and nid != tgt:
                continue
            if skill not in n["skills"]:
                continue
            if self.load.get(nid, 0) < n["capacity"]:
                out.append(nid)
        return out

    def _deps_ok(self, task):
        return all(d in self.completed for d in task.get("deps", ()))

    # ------------------------------------------------------------------
    # 调度
    # ------------------------------------------------------------------
    def _dispatch(self, now):
        actions = []
        while True:
            if self.mode == "custom":
                pick = self._pick_custom(now)
            else:
                pick = self._pick_basic(now)
            if pick is None:
                break
            tid, nid = pick
            self.waiting.remove(tid)
            self.active[tid] = nid
            self.load[nid] += 1
            self.tasks[tid]["state"] = "running"
            actions.append(["start", tid, nid])
            self.cursor += 1          # 每次成功派发游标递增
        return actions

    def _pick_basic(self, now):
        """static / random / round_robin / least_load：先到先服务。"""
        for tid in self.waiting:
            task = self.tasks[tid]["task"]
            if task["deadline"] <= now:
                continue
            if not self._deps_ok(task):
                continue
            cands = [{"id": nid, "busy": self.load.get(nid, 0),
                      "capacity": self.nodes[nid]["capacity"]}
                     for nid in self._free_nodes(task)]
            if not cands:
                continue
            node = _baseline_choose(cands, self.mode, self.cursor, self.rng)
            if node is None:
                continue
            return tid, node["id"]
        return None

    def _pick_custom(self, now):
        """custom：可行性过滤 + 代价/时延/负载综合评分 + EDF 任务优先级。"""
        best = None
        best_key = None
        for tid in self.waiting:
            info = self.tasks[tid]
            task = info["task"]
            deadline = task["deadline"]
            if deadline <= now:
                continue
            if not self._deps_ok(task):
                continue
            rem = deadline - now
            for nid in self._free_nodes(task):
                n = self.nodes[nid]
                delay = n["delay"]
                if now + delay >= deadline:        # 来不及，不派发（等超时/等待更合适时机）
                    continue
                util = self.usage.get(nid, 0) / max(1, self.cap_time.get(nid, 0))
                score = (W_DELAY * delay / rem
                         + W_COST * n["cost"] / 4.0
                         + W_LOAD * (self.load.get(nid, 0) + 1) / n["capacity"]
                         + W_UTIL * util)
                key = (deadline, score, nid)      # EDF：截止时间早的任务优先
                if best_key is None or key < best_key:
                    best_key = key
                    best = (tid, nid)
        return best
