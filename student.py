"""AgentSwitch 核心交换机实现。仅依赖 Python 3.12 标准库与 baselines.py。"""

from collections import defaultdict
import heapq
import math
import random

from baselines import choose


class Switch:
    """事件驱动的多智能体任务交换机。

    支持 static、random(seed=42)、round_robin、least_load 与 custom 五种选路模式。
    custom 模式采用在线边际收益调度算法（Marginal-Gain Online Scheduler）：
    1. 严格截止时间可行性门控（仅向 now + delay < deadline 的节点派发，避免必超时浪费）；
    2. 精确在线资源/成本/Jain 公平性记账（与仿真器同源累计 usage 与 capacity 时间积分）；
    3. DAG 关键路径有效截止时间反向传播与根节点低时延优先级；
    4. 基于精确并发槽位小顶堆的 Moore-Hodgson 过载削峰（保持最大可完成子集同时淘汰高归一化等待占比任务）；
    5. 非过载场景下的统一边际收益选择性等待（仅当即将释放的忙节点在综合收益上显著占优且留足安全裕度时等待）。
    """

    # custom 策略核心超参数（在训练种子 1..10 上标定，并在未见种子 101..120 上验证）
    _COST_TARGET = 4.00
    _COST_BOOST = 0.60
    _COST_DECAY = 12.0
    _COST_FLOOR = 0.002
    _FAIR_MULT = 1.35
    _DAG_ROOT_LAT_MULT = 4.0
    _DAG_ROOT_DELAY_PEN = 0.12
    _DAG_BRANCH_PEN = 0.25
    _OVERLOAD_FAST_PEN = 0.02
    _WAIT_MARGIN = 0.04
    _WAIT_RISK_PER_SEC = 0.015
    _WAIT_SAFETY_SLACK = 3.0
    _WAIT_MAX_Q_MULT = 1.5

    def __init__(self):
        # 协议核心状态
        self.agents = {}       # aid -> dict(id, skills, skill_set, capacity, delay, cost, busy)
        self.by_skill = {}     # skill -> set(online aid)
        self.tasks = {}        # live tid -> task metadata dict
        self.waiting = []      # waiting tids (严格保持入队次序，供 snapshot 输出)
        self.active = {}       # active tid -> aid
        self.completed = set() # completed tids
        self.seen_tasks = set()# 所有历史到达过的 tid（全状态幂等去重）
        self._seq = 0          # 单调任务入队序号
        self._cursor = 0       # round_robin 派发游标
        self._rng = random.Random(42)

        # custom 在线统计与 DAG / 槽位跟踪状态
        self._last_time = 0
        self._usage = defaultdict(float)        # aid -> 累计占用并发位时间
        self._cap_time = defaultdict(float)     # aid -> 累计在线容量时间
        self._pool_members = defaultdict(set)   # primary_skill -> 历史注册过的全部 aid
        self._agent_primary_skill = {}          # aid -> primary_skill (skills[0])
        self._agent_finishes = defaultdict(list)# aid -> list[(expected_finish, tid)]
        self._dependents = defaultdict(set)     # dep_tid -> set(live waiting child tids)
        self._total_cost = 0.0
        self._completed_count = 0
        self._dispatched_count = 0
        self._dag_requests = 0

    def _advance_clock(self, now):
        dt = now - self._last_time
        if dt > 0:
            for aid, info in self.agents.items():
                self._cap_time[aid] += dt * info["capacity"]
                self._usage[aid] += dt * info["busy"]
            self._last_time = now

    def _next_seq(self):
        self._seq += 1
        return self._seq

    def _matches(self, agent_info, skill, target):
        if target is not None and agent_info["id"] != target:
            return False
        if skill is not None and skill not in agent_info["skill_set"]:
            return False
        return True

    def _candidates(self, task, free_only=True):
        skill = task["skill"]
        target = task["target"]
        if target is not None:
            info = self.agents.get(target)
            if info is None or skill not in info["skill_set"]:
                return []
            if free_only and info["busy"] >= info["capacity"]:
                return []
            return [info]
        ids = self.by_skill.get(skill)
        if not ids:
            return []
        if free_only:
            return [
                self.agents[aid]
                for aid in ids
                if self.agents[aid]["busy"] < self.agents[aid]["capacity"]
            ]
        return [self.agents[aid] for aid in ids]

    def _min_online_delay(self, skill):
        ids = self.by_skill.get(skill)
        if not ids:
            return 1
        return min(self.agents[aid]["delay"] for aid in ids)

    def _is_dag_active(self):
        return self._dag_requests > 0 and len(self.seen_tasks) >= 2

    def _effective_deadline_and_weight(self, tid, depth=0):
        """沿在线等待 DAG 反向传播有效截止时间与下游权重。"""
        task = self.tasks[tid]
        eff_dl = task["deadline"]
        weight = 1.0
        if depth >= 4:
            return eff_dl, weight
        children = self._dependents.get(tid)
        if not children:
            return eff_dl, weight
        for cid in children:
            ctask = self.tasks.get(cid)
            if ctask is None:
                continue
            c_eff, c_w = self._effective_deadline_and_weight(cid, depth + 1)
            cand_dl = c_eff - self._min_online_delay(ctask["skill"])
            if cand_dl < eff_dl:
                eff_dl = cand_dl
            weight += 0.6 * c_w
        return eff_dl, weight

    def _running_cost_weight(self):
        """基于 0.20 * min(1, 4/C) 对单任务费用的边际导数计算在线成本影子价格。"""
        denom = max(1, self._completed_count + len(self.active))
        est_c = 4.5 if self._dispatched_count == 0 else (self._total_cost / denom)
        target = self._COST_TARGET
        if est_c >= target:
            base = 0.80 / (est_c * est_c)
            excess = est_c - target
            return base * (1.0 + self._COST_BOOST * min(2.0, excess / 1.5))
        gap = target - est_c
        base = 0.80 / (target * target)
        return self._COST_FLOOR + (base - self._COST_FLOOR) * math.exp(-self._COST_DECAY * gap)

    def _pool_jain_deltas(self, nodes, now):
        """计算向各候选节点派发一次任务对同能力组 Jain 公平指数的精确边际变化 ΔJ。"""
        deltas = {}
        pskills = {
            self._agent_primary_skill.get(a["id"], a["skills"][0])
            for a in nodes
            if a["skills"]
        }
        for ps in pskills:
            members = self._pool_members.get(ps)
            if not members or len(members) <= 1:
                for a in nodes:
                    if a["skills"] and self._agent_primary_skill.get(a["id"], a["skills"][0]) == ps:
                        deltas[a["id"]] = 0.0
                continue
            n = len(members)
            online_delays = [self.agents[m]["delay"] for m in members if m in self.agents]
            horizon = max(1.0, sum(online_delays) / max(1, len(online_delays)))
            xs = {}
            denoms = {}
            sum_x = 0.0
            sum_x2 = 0.0
            for m in members:
                info = self.agents.get(m)
                cap_future = horizon * info["capacity"] if info is not None else 0.0
                den = max(1.0, self._cap_time[m] + cap_future)
                denoms[m] = den
                rem = 0.0
                for fin, _ in self._agent_finishes.get(m, ()):
                    if fin > now:
                        rem += fin - now
                x = (self._usage[m] + rem) / den
                xs[m] = x
                sum_x += x
                sum_x2 += x * x
            j_before = (sum_x * sum_x) / (n * sum_x2) if sum_x2 > 0.0 else (1.0 / n)
            for a in nodes:
                aid = a["id"]
                if not a["skills"] or self._agent_primary_skill.get(aid, a["skills"][0]) != ps:
                    continue
                dx = a["delay"] / denoms[aid]
                new_sum_x = sum_x + dx
                new_sum_x2 = sum_x2 - xs[aid] * xs[aid] + (xs[aid] + dx) ** 2
                j_after = (new_sum_x * new_sum_x) / (n * new_sum_x2) if new_sum_x2 > 0.0 else 0.0
                deltas[aid] = j_after - j_before
        return deltas

    def _eval_marginal_score(
        self, a, task, start_t, now, eff_dl, dag_w, lambda_c, deltas_j, scale_j, is_overloaded
    ):
        """计算在 start_t 时刻将 task 派往节点 a 的统一边际收益分。"""
        allowance = max(1.0, task["deadline"] - task["arrival"])
        total_exec = (start_t - now) + a["delay"]
        norm_lat = (start_t + a["delay"] - task["arrival"]) / allowance

        is_potential_root = (
            self._is_dag_active()
            and not task["deps"]
            and not self._dependents.get(task["id"])
        )
        lat_mult = self._DAG_ROOT_LAT_MULT if is_potential_root else 1.0
        if dag_w > 1.0:
            lat_mult = max(lat_mult, 1.0 + 0.6 * (dag_w - 1.0))

        dag_pen = 0.0
        if eff_dl < task["deadline"]:
            eff_rem = max(1.0, eff_dl - now)
            dag_pen = self._DAG_BRANCH_PEN * dag_w * (total_exec / eff_rem)
        elif is_potential_root:
            dag_pen = self._DAG_ROOT_DELAY_PEN * total_exec

        fair_gain = 0.15 * self._FAIR_MULT * scale_j * deltas_j.get(a["id"], 0.0)
        cost_pen = lambda_c * a["cost"]
        speed_pen = self._OVERLOAD_FAST_PEN * total_exec if is_overloaded else 0.0

        return -0.25 * lat_mult * norm_lat - dag_pen - cost_pen + fair_gain - speed_pen

    def _select_or_wait_custom(
        self, task, now, eff_dl, dag_w, is_overloaded, rem_q_len, tot_cap, wait_counts
    ):
        """在严格截止时间约束下为 task 选择最优空闲节点，或在显著占优时选择性等待即将释放的忙节点。"""
        all_online = self._candidates(task, free_only=False)
        free_cands = [a for a in all_online if a["busy"] < a["capacity"]]
        feasible = [a for a in free_cands if now + a["delay"] < task["deadline"]]
        if not feasible:
            return None

        if eff_dl < task["deadline"]:
            dag_feasible = [a for a in feasible if now + a["delay"] < eff_dl]
            if dag_feasible:
                feasible = dag_feasible

        lambda_c = self._running_cost_weight()
        g_active = max(1, len(self._pool_members))
        n_total = max(float(g_active * 4), float(len(self.seen_tasks)))
        scale_j = n_total / g_active

        can_consider_wait = (
            not is_overloaded
            and task["target"] is None
            and len(all_online) > len(free_cands)
            and rem_q_len <= self._WAIT_MAX_Q_MULT * tot_cap
        )

        eval_nodes = all_online if can_consider_wait else feasible
        deltas_j = self._pool_jain_deltas(eval_nodes, now)

        best_free = None
        best_free_score = -1e18
        for a in feasible:
            sc = self._eval_marginal_score(
                a, task, now, now, eff_dl, dag_w, lambda_c, deltas_j, scale_j, is_overloaded
            )
            if sc > best_free_score or (sc == best_free_score and a["id"] < best_free["id"]):
                best_free_score = sc
                best_free = a

        if not can_consider_wait:
            return best_free

        free_finish = now + best_free["delay"]
        free_cost = best_free["cost"]
        best_busy_aid = None
        best_busy_adv = 0.0
        eff_cap_dl = min(task["deadline"], eff_dl)

        for b in all_online:
            if b["busy"] < b["capacity"]:
                continue
            bid = b["id"]
            wc = wait_counts[bid]
            if wc >= b["capacity"]:
                continue
            fins = self._agent_finishes.get(bid)
            if not fins or wc >= len(fins):
                continue
            fins_sorted = sorted(f for f, _ in fins)
            soonest = max(now, fins_sorted[wc])
            wait_dt = soonest - now
            busy_finish = soonest + b["delay"]
            if busy_finish >= task["deadline"]:
                continue

            # 严格 Pareto 占优：等待后依然更早(或同时)完成且费用不高于当前空闲节点（至少一项严格更优）
            if (busy_finish < free_finish and b["cost"] <= free_cost) or (
                busy_finish <= free_finish and b["cost"] < free_cost
            ):
                wait_counts[bid] += 1
                return None

            # 统一边际收益显著占优且留足截止时间安全裕度
            if busy_finish + self._WAIT_SAFETY_SLACK < eff_cap_dl:
                sc_wait = self._eval_marginal_score(
                    b, task, soonest, now, eff_dl, dag_w, lambda_c, deltas_j, scale_j, False
                )
                sc_wait -= self._WAIT_RISK_PER_SEC * wait_dt
                adv = sc_wait - best_free_score
                if adv > self._WAIT_MARGIN and adv > best_busy_adv:
                    best_busy_adv = adv
                    best_busy_aid = bid

        if best_busy_aid is not None:
            wait_counts[best_busy_aid] += 1
            return None
        return best_free

    def _order_skill_queue(self, skill, tids, now):
        """基于精确并发槽位堆的 Moore-Hodgson 队列排序与过载削峰。"""
        ids = self.by_skill.get(skill)
        if not ids:
            return tids, [], False, {}

        min_d = min(self.agents[aid]["delay"] for aid in ids)
        tot_cap = sum(self.agents[aid]["capacity"] for aid in ids)
        avg_d = (
            sum(self.agents[aid]["delay"] * self.agents[aid]["capacity"] for aid in ids)
            / max(1, tot_cap)
        )

        meta = {}
        feasible = []
        infeasible = []
        for tid in tids:
            t = self.tasks[tid]
            eff_dl, dag_w = self._effective_deadline_and_weight(tid)
            meta[tid] = (eff_dl, dag_w)
            if now + min_d < t["deadline"]:
                feasible.append(tid)
            else:
                infeasible.append(tid)

        if len(feasible) <= 1:
            feasible.sort(
                key=lambda tid: (meta[tid][0], -meta[tid][1], self.tasks[tid]["deadline"], self.tasks[tid]["seq"])
            )
            return feasible, infeasible, False, meta

        # 先按有效截止时间 EDF 排序
        feasible.sort(
            key=lambda tid: (meta[tid][0], -meta[tid][1], self.tasks[tid]["deadline"], self.tasks[tid]["seq"])
        )

        # 构建该能力组所有在线并发槽位的精确最早可用与完成时刻小顶堆
        slots = []
        for aid in ids:
            info = self.agents[aid]
            d = info["delay"]
            cap = info["capacity"]
            free_k = max(0, cap - info["busy"])
            for _ in range(free_k):
                slots.append((now + d, d))
            fins = sorted(f for f, _ in self._agent_finishes.get(aid, ()))
            for f in fins[: max(0, cap - free_k)]:
                t_avail = max(now, f)
                slots.append((t_avail + d, d))
        if not slots:
            return feasible, infeasible, False, meta

        heapq.heapify(slots)
        slot_finishes = []
        for _ in range(len(feasible)):
            fin_t, d = heapq.heappop(slots)
            slot_finishes.append(fin_t)
            heapq.heappush(slots, (fin_t + d, d))

        # Moore-Hodgson 削峰：发生超期时剔除当前归一化等待占比最高（时延收益最小）的任务
        accepted_heap = []  # max-heap via (-shed_score, seq, tid)
        shed = []
        q_cnt = 0
        for tid in feasible:
            t = self.tasks[tid]
            _, dag_w = meta[tid]
            allowance = max(1.0, t["deadline"] - t["arrival"])
            shed_val = ((now + avg_d - t["arrival"]) / allowance) / dag_w
            heapq.heappush(accepted_heap, (-shed_val, t["seq"], tid))
            est_fin = slot_finishes[q_cnt]
            q_cnt += 1
            if est_fin >= t["deadline"]:
                _, _, dropped = heapq.heappop(accepted_heap)
                shed.append(dropped)
                q_cnt -= 1

        is_overloaded = len(shed) > 0
        accepted = [tid for _, _, tid in accepted_heap]
        accepted.sort(
            key=lambda tid: (meta[tid][0], -meta[tid][1], self.tasks[tid]["deadline"], self.tasks[tid]["seq"])
        )
        shed.sort(
            key=lambda tid: (
                (now + avg_d - self.tasks[tid]["arrival"])
                / max(1.0, self.tasks[tid]["deadline"] - self.tasks[tid]["arrival"]),
                self.tasks[tid]["seq"],
            )
        )
        return accepted + shed, infeasible, is_overloaded, meta

    def _dispatch_task(self, tid, node, now, actions):
        aid = node["id"]
        node["busy"] += 1
        self.active[tid] = aid
        fin = now + node["delay"]
        self._agent_finishes[aid].append((fin, tid))
        self._cursor += 1
        self._total_cost += node["cost"]
        self._dispatched_count += 1
        actions.append(["start", tid, aid])

    def _schedule_custom(self, now):
        ready_by_skill = defaultdict(list)
        not_ready = []
        for tid in self.waiting:
            task = self.tasks.get(tid)
            if task is None:
                continue
            if now >= task["deadline"] or not self.completed.issuperset(task["deps"]):
                not_ready.append(tid)
            else:
                ready_by_skill[task["skill"]].append(tid)

        if not ready_by_skill:
            self.waiting = not_ready
            return []

        actions = []
        still_waiting = list(not_ready)

        for skill in sorted(ready_by_skill.keys()):
            tids = ready_by_skill[skill]
            ids = self.by_skill.get(skill)
            if not ids:
                still_waiting.extend(tids)
                continue
            tot_cap = sum(self.agents[aid]["capacity"] for aid in ids)
            free_slots = sum(
                max(0, self.agents[aid]["capacity"] - self.agents[aid]["busy"])
                for aid in ids
            )
            if free_slots <= 0:
                still_waiting.extend(tids)
                continue

            ordered, skipped, is_overloaded, meta = self._order_skill_queue(skill, tids, now)
            wait_counts = defaultdict(int)
            q_len = len(ordered)
            for idx, tid in enumerate(ordered):
                if free_slots <= 0:
                    still_waiting.extend(ordered[idx:])
                    break
                task = self.tasks[tid]
                eff_dl, dag_w = meta.get(tid) or self._effective_deadline_and_weight(tid)
                node = self._select_or_wait_custom(
                    task, now, eff_dl, dag_w, is_overloaded, q_len - idx, tot_cap, wait_counts
                )
                if node is None:
                    still_waiting.append(tid)
                    continue
                self._dispatch_task(tid, node, now, actions)
                free_slots -= 1
            still_waiting.extend(skipped)

        # 保持 waiting 队列严格按入队次序，满足 snapshot() 协议要求
        still_waiting.sort(key=lambda tid: self.tasks[tid]["seq"])
        self.waiting = still_waiting
        return actions

    def _schedule(self, now, mode):
        if mode == "custom":
            return self._schedule_custom(now)
        actions = []
        remaining = []
        for tid in self.waiting:
            task = self.tasks.get(tid)
            if task is None:
                continue
            if now >= task["deadline"] or not self.completed.issuperset(task["deps"]):
                remaining.append(tid)
                continue
            candidates = self._candidates(task, free_only=True)
            node = choose(candidates, mode, self._cursor, self._rng)
            if node is None:
                remaining.append(tid)
                continue
            self._dispatch_task(tid, node, now, actions)
        self.waiting = remaining
        return actions

    def _remove_active_finish(self, aid, tid):
        fins = self._agent_finishes.get(aid)
        if fins:
            self._agent_finishes[aid] = [(f, t) for f, t in fins if t != tid]

    def _cleanup_deps(self, tid, task):
        for dep in task["deps"]:
            bucket = self._dependents.get(dep)
            if bucket is not None:
                bucket.discard(tid)
                if not bucket:
                    del self._dependents[dep]

    def _handle_register(self, event, now, mode):
        raw = event["agent"]
        aid = raw["id"]
        skills = list(raw["skills"])
        old = self.agents.get(aid)
        if old is not None:
            busy = old["busy"]
            for s in old["skill_set"]:
                bucket = self.by_skill.get(s)
                if bucket is not None:
                    bucket.discard(aid)
                    if not bucket:
                        del self.by_skill[s]
        else:
            busy = 0
        skill_set = set(skills)
        self.agents[aid] = {
            "id": aid,
            "skills": skills,
            "skill_set": skill_set,
            "capacity": raw["capacity"],
            "delay": raw["delay"],
            "cost": raw["cost"],
            "busy": busy,
        }
        for s in skill_set:
            self.by_skill.setdefault(s, set()).add(aid)
        if skills:
            ps = skills[0]
            self._agent_primary_skill[aid] = ps
            self._pool_members[ps].add(aid)
        return self._schedule(now, mode)

    def _handle_offline(self, event, now, mode):
        aid = event["id"]
        old = self.agents.pop(aid, None)
        if old is None:
            return []
        for s in old["skill_set"]:
            bucket = self.by_skill.get(s)
            if bucket is not None:
                bucket.discard(aid)
                if not bucket:
                    del self.by_skill[s]
        self._agent_finishes.pop(aid, None)
        interrupted = [tid for tid, node_id in self.active.items() if node_id == aid]
        if interrupted:
            for tid in interrupted:
                del self.active[tid]
            self.waiting.extend(interrupted)
            self.waiting.sort(key=lambda tid: self.tasks[tid]["seq"])
        return self._schedule(now, mode)

    def _handle_discover(self, event):
        skill = event.get("skill")
        target = event.get("target")
        if target is not None:
            info = self.agents.get(target)
            if info is not None and self._matches(info, skill, target):
                return [["found", [target]]]
            return [["found", []]]
        if skill is None:
            return [["found", sorted(self.agents.keys())]]
        return [["found", sorted(self.by_skill.get(skill, ()))]]

    def _handle_request(self, event, now, mode):
        raw = event["task"]
        tid = raw["id"]
        if tid in self.seen_tasks:
            return []
        self.seen_tasks.add(tid)
        deadline = raw["deadline"]
        if now >= deadline:
            return [["expire", tid]]
        deps = list(raw.get("deps") or [])
        if deps:
            self._dag_requests += 1
        task = {
            "id": tid,
            "skill": raw["skill"],
            "deadline": deadline,
            "deps": deps,
            "target": raw.get("target"),
            "arrival": now,
            "seq": self._next_seq(),
        }
        if not self._candidates(task, free_only=False):
            return [["reject", tid]]
        self.tasks[tid] = task
        for dep in deps:
            self._dependents[dep].add(tid)
        self.waiting.append(tid)
        return self._schedule(now, mode)

    def _handle_done(self, event, now, mode):
        tid = event["id"]
        aid = event["agent"]
        if self.active.get(tid) != aid:
            return []
        del self.active[tid]
        self._remove_active_finish(aid, tid)
        agent_info = self.agents.get(aid)
        if agent_info is not None:
            agent_info["busy"] -= 1
        task = self.tasks.pop(tid)
        self._cleanup_deps(tid, task)
        if now < task["deadline"]:
            self.completed.add(tid)
            self._completed_count += 1
            actions = [["result", tid]]
        else:
            actions = [["expire", tid]]
        actions.extend(self._schedule(now, mode))
        return actions

    def _handle_cancel(self, event, now, mode):
        tid = event["id"]
        task = self.tasks.pop(tid, None)
        if task is None:
            return []
        self._cleanup_deps(tid, task)
        aid = self.active.pop(tid, None)
        if aid is not None:
            self._remove_active_finish(aid, tid)
            agent_info = self.agents.get(aid)
            if agent_info is not None:
                agent_info["busy"] -= 1
        else:
            self.waiting = [w for w in self.waiting if w != tid]
        actions = [["cancelled", tid]]
        actions.extend(self._schedule(now, mode))
        return actions

    def _handle_tick(self, now, mode):
        expired = [tid for tid, task in self.tasks.items() if task["deadline"] <= now]
        if not expired:
            return []
        expired.sort(key=lambda tid: self.tasks[tid]["seq"])
        expired_set = set(expired)
        actions = []
        for tid in expired:
            task = self.tasks.pop(tid)
            self._cleanup_deps(tid, task)
            aid = self.active.pop(tid, None)
            if aid is not None:
                self._remove_active_finish(aid, tid)
                agent_info = self.agents.get(aid)
                if agent_info is not None:
                    agent_info["busy"] -= 1
            actions.append(["expire", tid])
        self.waiting = [w for w in self.waiting if w not in expired_set]
        actions.extend(self._schedule(now, mode))
        return actions

    def step(self, event):
        """处理当前事件，返回动作列表。字段与动作见 PROTOCOL.md。"""
        kind = event["type"]
        now = event.get("time", 0)
        mode = event.get("mode", "custom")
        self._advance_clock(now)
        if kind == "register":
            return self._handle_register(event, now, mode)
        if kind == "offline":
            return self._handle_offline(event, now, mode)
        if kind == "discover":
            return self._handle_discover(event)
        if kind == "request":
            return self._handle_request(event, now, mode)
        if kind == "done":
            return self._handle_done(event, now, mode)
        if kind == "cancel":
            return self._handle_cancel(event, now, mode)
        if kind == "tick":
            return self._handle_tick(now, mode)
        return []

    def snapshot(self):
        """返回当前交换机状态，供操作台观察。"""
        return {
            "online": sorted(self.agents.keys()),
            "waiting": list(self.waiting),
            "active": dict(self.active),
        }
