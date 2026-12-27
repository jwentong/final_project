"""AgentSwitch 核心交换机实现（仅依赖 Python 3.12 标准库与 baselines.py）。

实现完整的事件状态机、基线路由策略（static / random / round_robin / least_load）
以及面向综合评分目标 P 的自主调度算法 custom（DUM-Sched：截止期可行性门控 +
DAG 关键路径优先 + 精确同量纲在线边际效用选路 + 低价忙节点保守等待策略）。
"""
from collections import defaultdict
import random
from baselines import choose


class Switch:
    """应用层 AI 智能体任务交换机。"""

    def __init__(self):
        self.nodes = {}          # id -> {"id", "skills", "capacity", "delay", "cost", "busy"}
        self.live = {}           # task_id -> task dict（保留插入即入队顺序）
        self.waiting = []        # 等待队列（按入队顺序存放 task_id）
        self.active = {}         # task_id -> node_id
        self.completed = set()   # 已按时交付的 task_id
        self.seen = set()        # 已提交过的 task_id（防重复请求）
        self.rng = random.Random(42)
        self.cursor = 0

        # 在线观测统计（严格基于已到达事件在线累加，用于 custom 策略决策）
        self._last_time = 0
        self._cap_time = defaultdict(float)      # node_id -> 累计在线容量时间
        self._use_time = defaultdict(float)      # node_id -> 累计并发占用时间
        self._node_primary = {}                  # node_id -> 主能力标识（用于匹配 Jain 池）
        self._skill_pools = defaultdict(set)     # primary_skill -> 该池历史注册节点集合
        self._pool_dispatches = defaultdict(int) # primary_skill -> 该池累计已派发任务数
        self._ever_skills = set()                # 历史上注册过的能力集合
        self._ever_nodes = set()                 # 历史上注册过的节点 ID 集合
        self._submit_time = {}                   # task_id -> 到达时刻
        self._active_finish = {}                 # task_id -> 预计完成时刻
        self._node_finishes = defaultdict(list)  # node_id -> 当前执行任务的预计完成时刻列表
        self._total_cost = 0.0
        self._est_success = 0                    # 已完成任务数

    def _advance_clock(self, now):
        dt = now - self._last_time
        if dt > 0:
            for aid, node in self.nodes.items():
                self._cap_time[aid] += dt * node["capacity"]
                if node["busy"] > 0:
                    self._use_time[aid] += dt * node["busy"]
            self._last_time = now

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

    def _start_task(self, tid, node, now):
        aid = node["id"]
        node["busy"] += 1
        self.active[tid] = aid
        finish = now + node["delay"]
        self._active_finish[tid] = finish
        self._node_finishes[aid].append(finish)
        self._total_cost += node["cost"]
        pool_skill = self._node_primary.get(aid)
        if pool_skill is not None:
            self._pool_dispatches[pool_skill] += 1
        self.cursor += 1

    def _release_active(self, tid):
        aid = self.active.pop(tid, None)
        finish = self._active_finish.pop(tid, None)
        if aid is not None:
            if aid in self.nodes:
                self.nodes[aid]["busy"] = max(0, self.nodes[aid]["busy"] - 1)
            fin_list = self._node_finishes.get(aid)
            if fin_list and finish is not None:
                try:
                    fin_list.remove(finish)
                except ValueError:
                    pass
        return aid

    # ------------------------------------------------------------------
    # custom（DUM-Sched）：DAG 关键路径 + 截止期可行性门控 + 同量纲边际 P 选路
    # ------------------------------------------------------------------
    def _build_dag_urgency(self):
        """基于当前等待任务动态反推每个任务的下游后继数与有效截止期。"""
        children = defaultdict(list)
        for tid in self.waiting:
            t = self.live.get(tid)
            if t is None:
                continue
            for dep in t["deps"]:
                if dep not in self.completed:
                    children[dep].append(tid)

        min_skill_delay = {}
        for node in self.nodes.values():
            d = node["delay"]
            for sk in node["skills"]:
                prev = min_skill_delay.get(sk)
                if prev is None or d < prev:
                    min_skill_delay[sk] = d

        memo_desc = {}
        memo_eff = {}

        def compute(tid, visiting):
            if tid in memo_eff:
                return memo_desc[tid], memo_eff[tid]
            t = self.live.get(tid)
            if t is None:
                return 0, 10**9
            eff_dl = t["deadline"]
            desc = 0
            visiting.add(tid)
            for ch in children.get(tid, ()):
                if ch in visiting:
                    continue
                c_desc, c_eff = compute(ch, visiting)
                desc += 1 + c_desc
                ch_task = self.live.get(ch)
                ch_d = min_skill_delay.get(ch_task["skill"], 1) if ch_task else 1
                if c_eff - ch_d < eff_dl:
                    eff_dl = c_eff - ch_d
            visiting.remove(tid)
            memo_desc[tid] = desc
            memo_eff[tid] = eff_dl
            return desc, eff_dl

        for tid in self.waiting:
            compute(tid, set())
        return memo_desc, memo_eff

    def _pool_jain_delta(self, pool_skill, target_aid, add_delay, now):
        """计算将 add_delay 派往 target_aid 对该能力池 Jain 公平指数带来的增量 ΔJ。"""
        pool_nodes = self._skill_pools.get(pool_skill)
        if not pool_nodes or len(pool_nodes) <= 1:
            return 0.0
        m = len(pool_nodes)
        # 计算当前基础利用率向量与派发后利用率向量
        base_s = 0.0
        base_s2 = 0.0
        new_s = 0.0
        new_s2 = 0.0
        horizon = max(float(add_delay), 4.0)
        for nid in sorted(pool_nodes):
            node = self.nodes.get(nid)
            u = self._use_time[nid]
            c = self._cap_time[nid]
            if node is not None:
                c += horizon * node["capacity"]
                for fin in self._node_finishes.get(nid, ()):
                    rem = fin - now
                    if rem > 0:
                        u += rem
            denom = c if c > 1.0 else 1.0
            x0 = u / denom
            base_s += x0
            base_s2 += x0 * x0
            x1 = (u + add_delay) / denom if nid == target_aid else x0
            new_s += x1
            new_s2 += x1 * x1
        j0 = (base_s * base_s) / (m * base_s2) if base_s2 > 1e-12 else 1.0
        j1 = (new_s * new_s) / (m * new_s2) if new_s2 > 1e-12 else 1.0
        return j1 - j0

    def _score_candidate(self, task, node, now, wait_extra, descendants):
        """按目标函数 P 的精确每任务一阶边际增量 N·ΔP 评估候选节点。"""
        tid = task["id"]
        sub = self._submit_time.get(tid, now)
        allow = max(1.0, float(task["deadline"] - sub))
        total_time = (now - sub) + wait_extra + node["delay"]
        norm_lat = total_time / allow

        # 1) 归一化时延边际项：0.25 * (1 - l_i)，DAG 父节点按后继数增强时延敏感度
        lat_weight = 0.25 * (1.0 + 0.50 * min(descendants, 3))
        lat_score = lat_weight * (1.0 - norm_lat)

        # 2) 单位成功成本边际项：精确对齐 N * ∂[0.20 * R * min(1, 4/C)] / ∂c_i
        est_n = self._est_success + len(self.active)
        cost = float(node["cost"])
        # 使用真实在线总成本（带轻微先验稳定首 2 个任务）
        c_est = (self._total_cost + 8.0) / (est_n + 2.0)
        if c_est > 4.0:
            # 精确梯度 -0.80 / C^2
            cost_pen = (0.80 / (c_est * c_est)) * cost
        else:
            # 若累计均价已在 4.0 以下，则超过 4.0 的边际增幅按是否逼近 4.0 折算
            c_next = (self._total_cost + cost) / (est_n + 1.0)
            if c_next <= 3.7:
                cost_pen = 0.008 * cost
            elif c_next <= 4.0:
                cost_pen = 0.020 * cost
            else:
                # 即将跨越 4.0 拐点，按跨过后的真实代价惩罚
                cost_pen = 0.050 * (cost - 4.0) + 0.015 * 4.0

        # 3) Jain 公平性同量纲边际项：N * (0.15 / G) * ΔJ_g ≈ 0.15 * n_pool * ΔJ_g
        pool_skill = self._node_primary.get(node["id"], task["skill"])
        delta_j = self._pool_jain_delta(pool_skill, node["id"], node["delay"], now)
        n_pool = max(4.0, float(self._pool_dispatches.get(pool_skill, 0) + 4))
        fair_score = 0.15 * n_pool * delta_j

        # 4) 轻度负载均衡偏置，保护高并发节点的剩余空位以应对突发
        free_ratio = (node["capacity"] - node["busy"]) / float(node["capacity"])
        cap_bonus = 0.010 * free_ratio

        return lat_score - cost_pen + fair_score + cap_bonus

    def _should_defer_for_cheaper(self, task, best_free, eligible_all, now, eff_dl, descendants):
        """当仅剩高价节点空闲且同能力更便宜忙节点很快释放、截止期充裕时，保守等待。"""
        if descendants > 0:
            return False
        if best_free["cost"] <= 4:
            return False
        if eff_dl - now - best_free["delay"] <= 4:
            return False

        best_now_score = self._score_candidate(task, best_free, now, 0.0, descendants)
        for node in eligible_all:
            if node["busy"] < node["capacity"]:
                continue
            if node["cost"] >= best_free["cost"] - 1:
                continue
            fin_list = self._node_finishes.get(node["id"])
            if not fin_list:
                continue
            earliest_free = min(fin_list)
            wait_extra = earliest_free - now
            if wait_extra <= 0 or wait_extra > 8:
                continue
            if earliest_free + node["delay"] + 2 >= eff_dl:
                continue
            if earliest_free + node["delay"] >= task["deadline"]:
                continue
            wait_score = self._score_candidate(task, node, now, wait_extra, descendants)
            if wait_score > best_now_score + 0.04:
                return True
        return False

    def _dispatch_custom(self, now):
        actions = []
        if not self.waiting:
            return actions

        desc_map, eff_dl_map = self._build_dag_urgency()

        ready = []
        not_ready = []
        for idx, tid in enumerate(self.waiting):
            task = self.live.get(tid)
            if task is None:
                continue
            if now >= task["deadline"] or not self.completed.issuperset(task["deps"]):
                not_ready.append((idx, tid))
                continue
            ready.append((idx, tid, task))

        if not ready:
            return actions

        def task_priority(item):
            idx, tid, task = item
            eligible = self._eligible_online(task)
            min_d = min((n["delay"] for n in eligible), default=10**6)
            eff_dl = eff_dl_map.get(tid, task["deadline"])
            slack = eff_dl - now - min_d
            desc = desc_map.get(tid, 0)
            allow = task["deadline"] - self._submit_time.get(tid, now)
            return (-desc, slack, allow, idx)

        ready.sort(key=task_priority)

        skill_backlog = defaultdict(int)
        for _, _, task in ready:
            skill_backlog[task["skill"]] += 1

        still_waiting = list(not_ready)
        for idx, tid, task in ready:
            eligible = self._eligible_online(task)
            free_feasible = [
                n for n in eligible
                if n["busy"] < n["capacity"] and now + n["delay"] < task["deadline"]
            ]
            if not free_feasible:
                still_waiting.append((idx, tid))
                continue

            desc = desc_map.get(tid, 0)
            eff_dl = eff_dl_map.get(tid, task["deadline"])

            best_node = max(
                free_feasible,
                key=lambda n: (
                    self._score_candidate(task, n, now, 0.0, desc),
                    -n["cost"],
                    -n["delay"],
                    n["id"],
                ),
            )

            total_free_cap = sum(n["capacity"] - n["busy"] for n in eligible)
            if skill_backlog[task["skill"]] <= total_free_cap + 1:
                if self._should_defer_for_cheaper(task, best_node, eligible, now, eff_dl, desc):
                    still_waiting.append((idx, tid))
                    continue

            self._start_task(tid, best_node, now)
            skill_backlog[task["skill"]] = max(0, skill_backlog[task["skill"]] - 1)
            actions.append(["start", tid, best_node["id"]])

        still_waiting.sort(key=lambda pair: pair[0])
        self.waiting = [tid for _, tid in still_waiting]
        return actions

    def _dispatch_ready(self, now, mode):
        if mode == "custom":
            return self._dispatch_custom(now)

        actions = []
        remaining = []
        for tid in self.waiting:
            task = self.live.get(tid)
            if task is None:
                continue
            if now >= task["deadline"] or not self.completed.issuperset(task["deps"]):
                remaining.append(tid)
                continue
            free = self._free_candidates(task)
            chosen = choose(free, mode, self.cursor, self.rng) if free else None
            if chosen is None:
                remaining.append(tid)
                continue
            self._start_task(tid, chosen, now)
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
            self._release_active(tid)
            del self.live[tid]
            actions.append(["expire", tid])
        return actions

    def step(self, event):
        """处理当前事件，返回动作列表。"""
        kind = event["type"]
        now = event["time"]
        mode = event.get("mode", "static")
        self._advance_clock(now)

        if kind == "register":
            a = event["agent"]
            aid = a["id"]
            prev_busy = self.nodes[aid]["busy"] if aid in self.nodes else 0
            skills = list(a["skills"])
            self.nodes[aid] = {
                "id": aid,
                "skills": skills,
                "capacity": a["capacity"],
                "delay": a["delay"],
                "cost": a["cost"],
                "busy": prev_busy,
            }
            self._ever_nodes.add(aid)
            for sk in skills:
                self._ever_skills.add(sk)
            if skills:
                primary = skills[0]
                old_primary = self._node_primary.get(aid)
                if old_primary is not None and old_primary != primary:
                    self._skill_pools[old_primary].discard(aid)
                self._node_primary[aid] = primary
                self._skill_pools[primary].add(aid)
            return self._dispatch_ready(now, mode)

        if kind == "offline":
            aid = event["id"]
            self.nodes.pop(aid, None)
            self._node_finishes.pop(aid, None)
            interrupted = [tid for tid, nid in self.active.items() if nid == aid]
            for tid in interrupted:
                self.active.pop(tid, None)
                self._active_finish.pop(tid, None)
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
            self._submit_time[tid] = now
            if now >= task["deadline"]:
                return [["expire", tid]]

            eligible = self._eligible_online(task)
            if not eligible:
                can_recover = (
                    mode == "custom"
                    and task["skill"] in self._ever_skills
                    and (task.get("target") is None or task["target"] in self._ever_nodes)
                )
                if not can_recover:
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
            self._release_active(tid)
            del self.live[tid]
            if now >= task["deadline"]:
                actions = [["expire", tid]]
            else:
                self.completed.add(tid)
                self._est_success += 1
                actions = [["result", tid]]
            actions.extend(self._dispatch_ready(now, mode))
            return actions

        if kind == "cancel":
            tid = event["id"]
            if tid not in self.live:
                return []
            self._release_active(tid)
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
