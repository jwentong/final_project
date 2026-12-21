import sys
import random
from typing import Any, Dict, List


class Switch:
    def __init__(self):
        # agent_id -> agent dict {id,skills,capacity,delay,cost}
        self.online_agents: Dict[str, Dict[str, Any]] = {}
        # active_tasks: task_id -> agent_id
        self.active_tasks: Dict[str, str] = {}
        # waiting_tasks：【快照要求：只存task_id字符串！】
        self.waiting_tasks: List[str] = []
        # task_meta 记录任务状态：delivered / cancelled / expired / full_task
        self.task_meta: Dict[str, Dict[str, Any]] = {}
        # round‑robin游标
        self.rr_cursor: int = 0
        self.random_seed = 42
        # 固定种子 42 的单一随机源：同一场景内按派发次序连续抽样
        self.rng = random.Random(self.random_seed)
        # 当前仿真时刻，供截止时间相关的选路使用
        self.now: int = 0

    def snapshot(self) -> Dict[str, Any]:
        return {
            "online": sorted(self.online_agents.keys()),
            "waiting": list(self.waiting_tasks),   # 只返回id字符串列表，测试要求
            "active": self.active_tasks.copy()
        }

    def _get_meta(self, tid: str):
        if tid not in self.task_meta:
            self.task_meta[tid] = {
                "delivered": False,
                "cancelled": False,
                "expired": False,
                "full_task": None
            }
        return self.task_meta[tid]

    def _all_deps_satisfied(self, deps: List[str]) -> bool:
        for d in deps:
            m = self._get_meta(d)
            if not m["delivered"]:
                return False
        return True

    def _select_agent(self, candidates: List[str], mode: str, task: Dict[str, Any] = None) -> str:
        cand_sorted = sorted(candidates)
        if len(cand_sorted) == 1:
            return cand_sorted[0]

        if mode == "static":
            return cand_sorted[0]
        elif mode == "random":
            return self.rng.choice(cand_sorted)
        elif mode == "round_robin":
            idx = self.rr_cursor % len(cand_sorted)
            sel = cand_sorted[idx]
            self.rr_cursor += 1
            return sel
        elif mode == "least_load":
            def load_key(aid):
                ag = self.online_agents[aid]
                cap = ag["capacity"]
                used = sum(1 for aid2 in self.active_tasks.values() if aid2 == aid)
                return (used / cap, aid)
            return sorted(cand_sorted, key=load_key)[0]
        elif mode == "custom":
            deadline = task.get("deadline") if task else None
            # 评测公式中对成本项取 min(1, 4/C)：单位成本降到 4 以下不再加分，
            # 因此策略先保证"能按时交付"，再看"成本是否已达标"，最后才比负载与价格，
            # 这样既守住完成率，又不为了省下最后一点费用牺牲节点间均衡。
            budget = 4

            def custom_key(aid):
                ag = self.online_agents[aid]
                cap = ag["capacity"]
                used = sum(1 for aid2 in self.active_tasks.values() if aid2 == aid)
                late = 0
                if deadline is not None and self.now + ag["delay"] >= deadline:
                    late = 1
                over_budget = 1 if ag["cost"] > budget else 0
                return (late, over_budget, used / cap, ag["cost"], ag["delay"], aid)
            return sorted(cand_sorted, key=custom_key)[0]
        return cand_sorted[0]

    def _dispatch_waiting(self, mode: str) -> List[List[Any]]:
        acts: List[List[Any]] = []
        new_wait: List[str] = []
        for tid in self.waiting_tasks:
            meta = self._get_meta(tid)
            if meta["cancelled"] or meta["expired"]:
                continue
            full_task = meta["full_task"]
            if full_task is None:
                continue
            deps = full_task.get("deps", [])
            if not self._all_deps_satisfied(deps):
                new_wait.append(tid)
                continue

            skill = full_task["skill"]
            target = full_task.get("target")
            candidates: List[str] = []
            for aid, ag in self.online_agents.items():
                if target is not None and aid != target:
                    continue
                if skill not in ag["skills"]:
                    continue
                cap = ag["capacity"]
                used = sum(1 for aid2 in self.active_tasks.values() if aid2 == aid)
                if used < cap:
                    candidates.append(aid)

            if len(candidates) > 0:
                sel_aid = self._select_agent(candidates, mode)
                self.active_tasks[tid] = sel_aid
                acts.append(["start", tid, sel_aid])
            else:
                new_wait.append(tid)
        self.waiting_tasks = new_wait
        return acts

    def step(self, event: Dict[str, Any]) -> List[List[Any]]:
        if not isinstance(event, dict) or "type" not in event:
            return []
        typ = event["type"]
        mode = event.get("mode", "static")
        # 记录当前仿真时刻，供截止时间可行性判断使用
        if isinstance(event.get("time"), (int, float)):
            self.now = event["time"]
        acts: List[List[Any]] = []

        if typ == "register":
            ag = event["agent"]
            self.online_agents[ag["id"]] = ag
            # 节点（重新）上线后，残留的等待任务应当立即有机会被调度
            more = self._dispatch_waiting(mode)
            acts.extend(more)

        elif typ == "offline":
            aid_off = event["id"]
            move_back_tids = []
            remove_tids = []
            for tid, aid in self.active_tasks.items():
                if aid == aid_off:
                    move_back_tids.append(tid)
                    remove_tids.append(tid)
            for tid in remove_tids:
                del self.active_tasks[tid]
            # 故障改派：把task_id放回waiting；完整task保存在task_meta
            for tid in move_back_tids:
                if tid not in self.waiting_tasks:
                    self.waiting_tasks.append(tid)
            self.online_agents.pop(aid_off, None)
            more = self._dispatch_waiting(mode)
            acts.extend(more)

        elif typ == "discover":
            skill = event["skill"]
            target = event.get("target")
            candidates = []
            for aid, info in self.online_agents.items():
                if target is not None and aid != target:
                    continue
                if skill in info["skills"]:
                    candidates.append(aid)
            acts.append(["found", sorted(candidates)])

        elif typ == "request":
            task = event["task"]
            tid = task["id"]
            meta = self._get_meta(tid)
            meta["full_task"] = task  # 完整任务存入meta
            # 重复请求同一个task id：直接忽略
            if tid in self.active_tasks or tid in self.waiting_tasks:
                return []
            deps = task.get("deps", [])
            if not self._all_deps_satisfied(deps):
                self.waiting_tasks.append(tid)
                return acts

            skill = task["skill"]
            target = task.get("target")
            candidates: List[str] = []
            has_skill_match = False
            for aid, ag in self.online_agents.items():
                if target is not None and aid != target:
                    continue
                if skill in ag["skills"]:
                    has_skill_match = True
                    cap = ag["capacity"]
                    used = sum(1 for aid2 in self.active_tasks.values() if aid2 == aid)
                    if used < cap:
                        candidates.append(aid)
            if not has_skill_match:
                acts.append(["reject", tid])
                return acts
            if len(candidates) > 0:
                sel_aid = self._select_agent(candidates, mode, task)
                self.active_tasks[tid] = sel_aid
                acts.append(["start", tid, sel_aid])
            else:
                self.waiting_tasks.append(tid)

        elif typ == "done":
            tid = event["id"]
            aid_done = event["agent"]
            meta = self._get_meta(tid)
            if meta["delivered"]:
                return []
            if tid not in self.active_tasks:
                return []
            running_aid = self.active_tasks[tid]
            if running_aid != aid_done:
                return []
            meta["delivered"] = True
            del self.active_tasks[tid]
            acts.append(["result", tid])
            more = self._dispatch_waiting(mode)
            acts.extend(more)

        elif typ == "cancel":
            tid = event["id"]
            meta = self._get_meta(tid)
            # 已结束（交付/超时/已取消）的任务不再响应，避免重复终态
            if meta["cancelled"] or meta["delivered"] or meta["expired"]:
                return []
            # 只有仍在活动或仍在排队的任务才算"活着"，取消必须显式确认
            if tid not in self.active_tasks and tid not in self.waiting_tasks:
                return []
            meta["cancelled"] = True
            if tid in self.active_tasks:
                del self.active_tasks[tid]
            if tid in self.waiting_tasks:
                self.waiting_tasks.remove(tid)
            acts.append(["cancelled", tid])
            more = self._dispatch_waiting(mode)
            acts.extend(more)

        elif typ == "tick":
            now = event["time"]
            expire_ids = []
            # 扫描active任务：从meta.full_task拿deadline
            for tid in list(self.active_tasks.keys()):
                meta = self._get_meta(tid)
                ft = meta["full_task"]
                if ft is None:
                    continue
                dl = ft["deadline"]
                if now >= dl:
                    expire_ids.append(tid)
            # 扫描waiting任务
            for tid in self.waiting_tasks:
                meta = self._get_meta(tid)
                ft = meta["full_task"]
                if ft is None:
                    continue
                dl = ft["deadline"]
                if now >= dl:
                    expire_ids.append(tid)
            for tid in expire_ids:
                meta = self._get_meta(tid)
                if not meta["expired"]:
                    meta["expired"] = True
                    if tid in self.active_tasks:
                        del self.active_tasks[tid]
                    if tid in self.waiting_tasks:
                        self.waiting_tasks.remove(tid)
                    acts.append(["expire", tid])
            more = self._dispatch_waiting(mode)
            acts.extend(more)
        return acts
