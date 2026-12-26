"""AgentSwitch 交互式操作台后端服务（仅依赖 Python 3.12 标准库）。

直接驱动仓库根目录 `student.py` 中的真实 `Switch` 实例，维护与 `simulator.py`
完全一致的离散事件队列与资源/成本/公平性统计，向浏览器提供只读状态与交互控制 API。

启动方式（仓库根目录或 frontend 目录均可）：
    python frontend/server.py
    python frontend/server.py --port 8765
"""

from __future__ import annotations

import argparse
from collections import Counter
import heapq
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import json
import mimetypes
from pathlib import Path
import random
import sys
import threading
import traceback
from urllib.parse import urlparse
import webbrowser

FRONTEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = FRONTEND_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from public_cases import agent as make_agent
from public_cases import event as make_event
from public_cases import register as make_register
from public_cases import request as make_request
from public_cases import task as make_task
from simulator import scenario as sim_scenario
import student as student_module

VALID_MODES = ("static", "random", "round_robin", "least_load", "custom")


def _build_h8_mini(seed: int = 42) -> list[dict]:
    """构造 H8 风格小规模混合负载：12 个异构节点、32 个含 DAG 突发的任务与随机故障恢复。"""
    rng = random.Random(seed)
    skills = ["math", "search", "code", "analysis", "summary"]
    nodes = [
        make_agent(
            f"N{i:02d}",
            [skills[i % len(skills)]],
            rng.randint(1, 3),
            rng.randint(2, 8),
            rng.randint(1, 9),
        )
        for i in range(12)
    ]
    events = [make_register(a, 0) for a in nodes]
    total = 32
    max_t = 0
    for i in range(total):
        t_arrive = (i // 8) * 10
        max_t = max(max_t, t_arrive)
        skill = rng.choice(skills)
        deps: list[str] = []
        if i % 4 == 1 or i % 4 == 2:
            deps = [f"H{i - (i % 4)}"]
        elif i % 4 == 3:
            deps = [f"H{i - 1}", f"H{i - 2}"]
        allowance = rng.randint(14, 34)
        events.append(make_request(make_task(f"H{i}", skill, t_arrive + allowance, deps), t_arrive))
    # 3 个节点在运行中途随机离线并在 12s 后恢复
    fault_nodes = rng.sample(nodes, 3)
    for idx, a in enumerate(fault_nodes):
        when = 4 + idx * 8 + rng.randint(0, 3)
        events.append(make_event("offline", when, id=a["id"]))
        events.append(make_register(a, when + 12))
    return events


def build_presets() -> dict[str, dict]:
    """返回 5 个内置课堂演示与工程验证预设场景。"""
    # 1. 正常接续与选路对照（Slide 7 风格：A 快但贵 vs B 慢但便宜）
    p1_a = make_agent("A", ["math"], capacity=1, delay=2, cost=6)
    p1_b = make_agent("B", ["math"], capacity=1, delay=5, cost=2)
    p1_events = [
        make_register(p1_a, 0),
        make_register(p1_b, 0),
        make_request(make_task("T1", "math", deadline=4), 0),   # 紧迫(4s): B 必超时，应选 A
        make_request(make_task("T2", "math", deadline=18), 0),  # 宽松(18s): 可走低成本 B
        make_request(make_task("T3", "math", deadline=14), 2),  # A 释放后到达
        make_request(make_task("T4", "math", deadline=6), 3),   # 紧迫(3s): 必须选快节点 A
        make_request(make_task("T5", "math", deadline=22), 5),  # B 释放后到达，宽松
        make_request(make_task("T6", "math", deadline=20), 6),  # 并发测试
        make_request(make_task("T7", "math", deadline=19), 6),  # 满载入队排队
        make_request(make_task("T8", "math", deadline=15), 9),  # 收尾验证
    ]

    # 2. 故障改路与过期回执（PRD 图2 / 用例30）
    p2_a = make_agent("A", ["math"], capacity=1, delay=3, cost=2)
    p2_b = make_agent("B", ["math"], capacity=1, delay=4, cost=4)
    p2_c = make_agent("C", ["code"], capacity=1, delay=2, cost=2)
    p2_events = [
        make_register(p2_a, 0),
        make_register(p2_b, 0),
        make_register(p2_c, 0),
        make_request(make_task("T1", "math", deadline=14), 0),  # 派发至 A (预计 t=3 完成)
        make_event("offline", 1, id="A"),                        # t=1 A 离线 -> T1 立即改派 B (预计 t=5 完成)
        make_request(make_task("T2", "code", deadline=12), 2),   # 独立能力不受影响，派发 C
        # 注：t=3 时原先由 A 产生的 done(T1, A) 将自动到达并被 Switch 忽略（过期回执）
        make_register(p2_a, 6),                                  # t=6 A 恢复上线
        make_request(make_task("T3", "math", deadline=18), 7),   # 恢复后重新承接任务
    ]

    # 3. 并行与汇合 DAG（H7 协作风格）
    p3_nodes = [
        make_agent("A", ["plan", "math"], capacity=1, delay=2, cost=3),
        make_agent("B", ["search", "math"], capacity=2, delay=3, cost=2),
        make_agent("C", ["code", "math"], capacity=2, delay=4, cost=2),
        make_agent("D", ["summary", "math"], capacity=1, delay=2, cost=3),
    ]
    p3_events = [make_register(n, 0) for n in p3_nodes] + [
        make_request(make_task("R1", "plan", deadline=18, deps=[]), 0),
        make_request(make_task("B1_search", "search", deadline=22, deps=["R1"]), 0),
        make_request(make_task("B2_code", "code", deadline=22, deps=["R1"]), 0),
        make_request(make_task("J1_merge", "summary", deadline=28, deps=["B1_search", "B2_code"]), 0),
        make_request(make_task("U1_indep", "math", deadline=16, deps=[]), 1),  # 展示跳过未就绪依赖任务
        make_request(make_task("R2", "plan", deadline=24, deps=[]), 4),
        make_request(make_task("B3_search", "search", deadline=28, deps=["R2"]), 4),
        make_request(make_task("B4_code", "code", deadline=28, deps=["R2"]), 4),
        make_request(make_task("J2_merge", "summary", deadline=34, deps=["B3_search", "B4_code"]), 4),
    ]

    # 4. 满载排队与取消释放（用例 18/19/26 + 无路由拒绝 + 超时）
    p4_a = make_agent("A", ["math"], capacity=1, delay=4, cost=2)
    p4_b = make_agent("B", ["math"], capacity=1, delay=5, cost=3)
    p4_events = [
        make_register(p4_a, 0),
        make_register(p4_b, 0),
        make_request(make_task("T1", "math", deadline=15), 0),      # 占用 A
        make_request(make_task("T2", "math", deadline=15), 0),      # 占用 B
        make_request(make_task("T3_wait", "math", deadline=18), 0), # 满载入队
        make_request(make_task("T4_short", "math", deadline=3), 0), # 短时限入队 -> t=3 超时
        make_request(make_task("T5_no_route", "vision", deadline=15), 1),  # 无匹配能力 -> 立即 reject
        make_event("cancel", 2, id="T1"),                            # 取消 T1 -> 释放 A 并立刻唤醒 T3_wait
        make_request(make_task("T6_next", "math", deadline=16), 4),  # 排队等待 B 释放后接续
    ]

    # 5. H8 混合负载小规模回放
    p5_events = _build_h8_mini(seed=42)

    return {
        "normal_routing": {
            "id": "normal_routing",
            "title": "正常接续与选路对照",
            "short_title": "① 选路对照",
            "tag": "Slide 7",
            "description": "A(快贵: delay=2, cost=6) vs B(慢便宜: delay=5, cost=2)，对比紧迫/宽松截止时间下不同策略的选路、时延与成本差异。",
            "events": p1_events,
        },
        "fault_stale": {
            "id": "fault_stale",
            "title": "故障改路与过期回执",
            "short_title": "② 故障改路",
            "tag": "PRD 图2 / 用例30",
            "description": "A 接单 T1 后于 t=1 下线 -> T1 立即改派 B -> t=3 拦截并忽略 A 的过期旧回执 -> t=5 B 唯一交付 -> t=6 A 恢复上线。",
            "events": p2_events,
        },
        "dag_parallel": {
            "id": "dag_parallel",
            "title": "并行与汇合 DAG",
            "short_title": "③ 并行 DAG",
            "tag": "H7 协作",
            "description": "根任务 R1 -> 双并行分支(search/code) -> 汇合任务 J1，穿插独立任务 U1 展示队列跳过未就绪前驱的能力。",
            "events": p3_events,
        },
        "queue_cancel": {
            "id": "queue_cancel",
            "title": "满载排队与取消释放",
            "short_title": "④ 排队取消",
            "tag": "用例 18/19/26",
            "description": "并发位打满排队、无能力匹配立即 reject、取消执行中任务 T1 释放槽位唤醒队列、以及短截止时间任务 T4 到期 expire。",
            "events": p4_events,
        },
        "h8_mixed": {
            "id": "h8_mixed",
            "title": "H8 混合负载回放",
            "short_title": "⑤ H8 混合回放",
            "tag": "12节点 / 32任务",
            "description": "多能力异构节点、突发波次、四任务并行汇合 DAG 与中途随机节点下线恢复的综合小规模回放。",
            "events": p5_events,
        },
    }


def _compute_metrics_from_state(
    submitted: dict,
    completed: set,
    rejected: int,
    cost: float,
    latency: float,
    service_delay_sum: float,
    usage: Counter,
    capacity: Counter,
    registered_pools: dict[str, set[str]],
    now: int,
    live_count: int,
) -> dict:
    n = len(submitted)
    success = len(completed)
    pools_fairness: list[float] = []
    for node_ids in registered_pools.values():
        xs = [usage[nid] / max(1, capacity[nid]) for nid in node_ids]
        s = sum(xs)
        if s > 0:
            denom = len(xs) * sum(x * x for x in xs)
            if denom > 0:
                pools_fairness.append((s * s) / denom)
    fairness = sum(pools_fairness) / max(1, len(pools_fairness)) if pools_fairness else 0.0
    utilization = sum(usage.values()) / max(1, sum(capacity.values()))
    throughput = success / max(1, now)

    if n == 0:
        return {
            "submitted": 0,
            "completed": 0,
            "live": live_count,
            "rejected": rejected,
            "rate": None,
            "latency": None,
            "avg_service_delay": None,
            "cost": None,
            "total_cost": cost,
            "fairness": fairness,
            "score_p": None,
            "hidden_est": None,
            "blocked": None,
            "throughput": 0.0,
            "utilization": utilization,
        }

    rate = success / n
    norm_latency = (latency + n - success) / n
    avg_service_delay = (service_delay_sum / success) if success else None
    unit_cost = (cost / success) if success else None
    blocked = rejected / n

    if success > 0:
        cost_factor = min(1.0, 4.0 / unit_cost) if (unit_cost and unit_cost > 0) else 1.0
        score_p = 0.40 * rate + 0.25 * (1.0 - norm_latency) + rate * (0.20 * cost_factor + 0.15 * fairness)
        hidden_est = 1.5 + 2.25 * score_p
    else:
        score_p = 0.0
        hidden_est = 0.0

    return {
        "submitted": n,
        "completed": success,
        "live": live_count,
        "rejected": rejected,
        "rate": rate,
        "latency": norm_latency,
        "avg_service_delay": avg_service_delay,
        "cost": unit_cost,
        "total_cost": cost,
        "fairness": fairness,
        "score_p": score_p,
        "hidden_est": hidden_est,
        "blocked": blocked,
        "throughput": throughput,
        "utilization": utilization,
    }


def _describe_action_brief(action: list) -> str:
    op = action[0]
    if op == "start":
        return f"start {action[1]} → {action[2]}"
    if op == "found":
        return f"found [{', '.join(action[1])}]"
    return f"{op} {action[1]}"


class InteractiveEngine:
    """驱动真实 `student.Switch` 的交互式离散事件引擎。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.presets = build_presets()
        self.mode = "custom"
        self.preset_id = "normal_routing"
        self._base_events: list[dict] = []
        self._init_empty_state()
        self.load_preset("normal_routing", mode="custom", bootstrap_registers=True)

    def _init_empty_state(self) -> None:
        self.switch = student_module.Switch()
        self.now = 0
        self.pending: list[tuple[int, int, int, dict]] = []
        self.serial = 0
        self.nodes: dict[str, dict] = {}
        self.node_catalog: dict[str, dict] = {}
        self.registered_pools: dict[str, set[str]] = {}
        self.live: dict[str, dict] = {}
        self.running: dict[str, tuple[str, int]] = {}
        self.completed: set[str] = set()
        self.submitted: dict[str, int] = {}
        self.usage: Counter = Counter()
        self.capacity: Counter = Counter()
        self.load: Counter = Counter()
        self.cost = 0
        self.latency = 0.0
        self.service_delay_sum = 0.0
        self.rejected = 0
        self.expired = 0
        self.cancelled = 0
        self.total_dispatches = 0
        self.retries = 0
        self.stale_receipts = 0
        self.offline_stale_done: set[tuple[str, str, int]] = set()
        self.task_records: dict[str, dict] = {}
        self.event_log: list[dict] = []
        self.log_seq = 0
        self.last_edges: list[dict] = []
        self.last_decision: dict | None = None
        self.last_discover: dict | None = None
        self.protocol_errors: list[str] = []
        self.custom_task_counter = 1
        self._switch_ready = True
        self._switch_error: str | None = None

    def _enqueue(self, ev: dict, priority: int = 1) -> None:
        self.serial += 1
        heapq.heappush(self.pending, (int(ev["time"]), priority, self.serial, ev))

    def _advance_clock(self, target_time: int) -> None:
        if target_time > self.now:
            dt = target_time - self.now
            for nid, a in self.nodes.items():
                self.capacity[nid] += dt * a["capacity"]
                self.usage[nid] += dt * self.load[nid]
            self.now = target_time

    def _safe_snapshot(self) -> tuple[dict | None, bool, list[str]]:
        notes: list[str] = []
        try:
            snap = self.switch.snapshot()
        except Exception as exc:
            self._switch_ready = False
            self._switch_error = f"snapshot() 抛出异常: {exc}"
            return None, False, [self._switch_error]

        if not isinstance(snap, dict):
            self._switch_ready = False
            self._switch_error = "student.py 尚未实现 Switch.snapshot()（当前返回 None 或非字典）"
            return None, False, [self._switch_error]

        expected_online = sorted(self.nodes.keys())
        expected_active = {k: v[0] for k, v in self.running.items()}
        expected_waiting = {k for k in self.live if k not in self.running}

        snap_online = snap.get("online", [])
        snap_active = snap.get("active", {})
        snap_waiting = snap.get("waiting", [])

        if snap_online != expected_online:
            notes.append(f"online 不一致: switch={snap_online}, engine={expected_online}")
        if snap_active != expected_active:
            notes.append(f"active 不一致: switch={snap_active}, engine={expected_active}")
        if set(snap_waiting) != expected_waiting:
            notes.append(f"waiting 集合不一致: switch={snap_waiting}, engine={sorted(expected_waiting)}")

        return snap, len(notes) == 0, notes

    def _clone_event(self, ev: dict) -> dict:
        return json.loads(json.dumps(ev))

    def load_preset(
        self,
        preset_id: str,
        mode: str | None = None,
        bootstrap_registers: bool = True,
    ) -> dict:
        with self._lock:
            if preset_id not in self.presets:
                raise ValueError(f"未知预设场景: {preset_id}")
            if mode is not None:
                if mode not in VALID_MODES:
                    raise ValueError(f"非法策略: {mode}")
                self.mode = mode
            self.preset_id = preset_id
            events = [self._clone_event(e) for e in self.presets[preset_id]["events"]]
            self._base_events = [self._clone_event(e) for e in events]
            self._init_empty_state()
            for e in events:
                self._enqueue(e, priority=1)
            if bootstrap_registers:
                self._bootstrap_initial_registers()
            return self.get_state()

    def load_sim_scenario(
        self,
        group: int,
        seed: int = 42,
        size: int = 40,
        mode: str | None = None,
    ) -> dict:
        with self._lock:
            if group not in range(1, 9):
                raise ValueError("group 必须在 1..8 之间")
            if mode is not None:
                if mode not in VALID_MODES:
                    raise ValueError(f"非法策略: {mode}")
                self.mode = mode
            events = [self._clone_event(e) for e in sim_scenario(group, seed, size)]
            self.preset_id = f"H{group}_s{seed}_n{size}"
            self._base_events = [self._clone_event(e) for e in events]
            self._init_empty_state()
            for e in events:
                self._enqueue(e, priority=1)
            self._bootstrap_initial_registers()
            return self.get_state()

    def reset_blank(self, mode: str | None = None) -> dict:
        with self._lock:
            if mode is not None:
                if mode not in VALID_MODES:
                    raise ValueError(f"非法策略: {mode}")
                self.mode = mode
            self.preset_id = "blank"
            self._base_events = []
            self._init_empty_state()
            return self.get_state()

    def reset_current(self) -> dict:
        with self._lock:
            if self.preset_id in self.presets:
                return self.load_preset(self.preset_id, mode=self.mode, bootstrap_registers=True)
            if self.preset_id == "blank":
                return self.reset_blank(mode=self.mode)
            events = [self._clone_event(e) for e in self._base_events]
            self._init_empty_state()
            for e in events:
                self._enqueue(e, priority=1)
            self._bootstrap_initial_registers()
            return self.get_state()

    def reload_student(self) -> dict:
        with self._lock:
            importlib.reload(student_module)
            return self.reset_current()

    def _bootstrap_initial_registers(self) -> None:
        """执行 t=0 的初始节点注册事件，使预设加载后拓扑立即可见，同时保留全部业务请求待单步演示。"""
        while self.pending:
            t, prio, _, ev = self.pending[0]
            if t == 0 and prio == 1 and ev["type"] == "register":
                heapq.heappop(self.pending)
                try:
                    self._execute_event(ev, is_bootstrap=True)
                except Exception as exc:
                    self.protocol_errors.append(str(exc))
                    break
            else:
                break
        # 清空启动注册阶段的边动画，避免刚打开界面时闪烁
        self.last_edges = []
        if self.preset_id in self.presets:
            p = self.presets[self.preset_id]
            self.last_decision = {
                "time": 0,
                "event_type": "preset",
                "headline": f"已载入场景：{p['title']}（{len(self.nodes)} 个在线节点就绪）",
                "detail": p["description"],
                "candidates": [],
                "actions": [],
            }

    def set_mode(self, mode: str, rerun: bool = False) -> dict:
        with self._lock:
            if mode not in VALID_MODES:
                raise ValueError(f"非法策略: {mode}")
            self.mode = mode
            if rerun:
                return self.reset_current()
            self.last_decision = {
                "time": self.now,
                "event_type": "mode",
                "headline": f"路由策略已实时切换为 {mode}",
                "detail": "后续所有事件将按新策略交由同一 Switch 实例调度，已有在途会话与等待队列保持不变。",
                "candidates": [],
                "actions": [],
            }
            return self.get_state()

    def _record_log(
        self,
        ev: dict,
        actions: list,
        summary: str,
        category: str,
        anomalies: list[str] | None = None,
    ) -> None:
        self.log_seq += 1
        self.event_log.append(
            {
                "seq": self.log_seq,
                "time": self.now,
                "mode": self.mode,
                "event": ev,
                "actions": actions,
                "summary": summary,
                "category": category,
                "anomalies": anomalies or [],
            }
        )
        if len(self.event_log) > 600:
            self.event_log = self.event_log[-600:]

    def _collect_candidates_snapshot(self, skill: str, target: str | None, deadline: int) -> list[dict]:
        cands = []
        for nid in sorted(self.nodes.keys()):
            a = self.nodes[nid]
            if skill not in a["skills"]:
                continue
            if target is not None and nid != target:
                continue
            busy = self.load[nid]
            cap = a["capacity"]
            free = busy < cap
            feasible = (self.now + a["delay"]) < deadline
            cands.append(
                {
                    "id": nid,
                    "busy": busy,
                    "capacity": cap,
                    "delay": a["delay"],
                    "cost": a["cost"],
                    "free": free,
                    "feasible": feasible,
                    "est_finish": self.now + a["delay"],
                }
            )
        return cands

    def _execute_event(self, ev: dict, is_bootstrap: bool = False) -> bool:
        """执行单个事件。返回 True 表示产生了有效处理，False 表示内部过期事件被静默跳过。"""
        ev_time = int(ev["time"])
        if ev_time < self.now:
            ev = dict(ev, time=self.now)
            ev_time = self.now

        kind = ev["type"]
        key = ev.get("id")

        # 检查是否需要静默跳过（对齐 simulator.py 第 51-54 行）
        if kind == "tick" and key is not None and key not in self.live:
            return False

        is_stale_done = False
        if kind == "done":
            expected = self.running.get(key)
            if expected != (ev["agent"], ev_time):
                stale_sig = (key, ev["agent"], ev_time)
                # 仅对因节点下线中断产生的旧回执做显式转发与拦截展示（对应 PRD 图2 / 用例30）；
                # 取消或超时后的已终止任务旧 done 按 simulator.py 静默丢弃。
                if stale_sig in self.offline_stale_done and (expected is None or expected[0] != ev["agent"]):
                    self.offline_stale_done.discard(stale_sig)
                    is_stale_done = True
                else:
                    return False

        self._advance_clock(ev_time)
        self.last_edges = []
        anomalies: list[str] = []

        # 处理过期回执（PRD 图2 / 用例30 真实发给 Switch 验证其忽略并返回 []）
        if is_stale_done:
            payload = dict(ev, mode=self.mode)
            actions = self.switch.step(payload)
            if not isinstance(actions, list):
                msg = f"Switch.step(stale done) 返回非列表: {actions!r}"
                self.protocol_errors.append(msg)
                raise ValueError(msg)
            if actions:
                msg = f"协议错误：过期回执 {ev} 应返回 []，实际返回 {actions}"
                anomalies.append(msg)
                self.protocol_errors.append(msg)
            self.stale_receipts += 1
            stale_agent = ev["agent"]
            self.last_edges.append(
                {
                    "kind": "stale",
                    "from": stale_agent,
                    "to": "switch",
                    "task": key,
                    "label": f"忽略旧回执 {key}",
                }
            )
            current_owner = self.running[key][0] if key in self.running else None
            owner_desc = f"当前已在节点 {current_owner} 执行" if current_owner else "当前不在该节点执行"
            summary = f"拦截过期回执：节点 {stale_agent} 发来 {key} 的旧回执（{owner_desc}），Switch 返回 []"
            self.last_decision = {
                "time": self.now,
                "event_type": "stale",
                "headline": f"过期回执已忽略（{key} ← {stale_agent}）",
                "detail": summary,
                "candidates": [],
                "actions": actions,
            }
            self._record_log(ev, actions, summary, "stale", anomalies)
            return True

        # 记录事件前上下文，用于生成可读解释
        pre_context: dict = {}
        cancelling = False

        if kind == "register":
            a = dict(ev["agent"])
            a["skills"] = list(a["skills"])
            a["capacity"] = int(a["capacity"])
            a["delay"] = int(a["delay"])
            a["cost"] = int(a["cost"])
            ev = dict(ev, agent=a)
            nid = a["id"]
            pre_context["was_online"] = nid in self.nodes
            pre_context["was_offline"] = (nid in self.node_catalog) and (nid not in self.nodes)
            pre_context["old_spec"] = dict(self.node_catalog[nid]) if nid in self.node_catalog else None
            self.nodes[nid] = a
            self.node_catalog[nid] = dict(a)
            if a["skills"]:
                self.registered_pools.setdefault(a["skills"][0], set()).add(nid)
        elif kind == "offline":
            if key not in self.nodes:
                raise ValueError(f"节点 {key} 当前不在线，无法下线")
            disrupted = []
            for k, (owner, fin_t) in self.running.items():
                if owner == key:
                    disrupted.append(k)
                    self.offline_stale_done.add((k, owner, fin_t))
            pre_context["disrupted"] = disrupted
            del self.nodes[key]
            self.load[key] = 0
            self.running = {k: v for k, v in self.running.items() if v[0] != key}
            for tk in disrupted:
                if tk in self.task_records:
                    self.task_records[tk]["status"] = "waiting"
                    self.task_records[tk]["current_node"] = None
                    self.task_records[tk]["last_reason"] = f"t={self.now} 节点 {key} 离线，退回等待队列"
            self.last_edges.append(
                {
                    "kind": "offline",
                    "from": key,
                    "to": "switch",
                    "task": ",".join(disrupted),
                    "label": f"节点 {key} 下线",
                }
            )
        elif kind == "request":
            t = dict(ev["task"])
            t["deps"] = list(t.get("deps") or [])
            t["deadline"] = int(t["deadline"])
            ev = dict(ev, task=t)
            tid = t["id"]
            if tid in self.submitted:
                payload = dict(ev, mode=self.mode)
                actions = self.switch.step(payload)
                if actions != []:
                    msg = f"协议错误：重复请求 {tid} 不得再次派发，实际返回 {actions}"
                    self.protocol_errors.append(msg)
                    raise ValueError(msg)
                summary = f"忽略重复任务请求 {tid}（幂等返回 []）"
                self.last_decision = {
                    "time": self.now,
                    "event_type": "request",
                    "headline": f"重复任务 {tid} 已忽略",
                    "detail": summary,
                    "candidates": [],
                    "actions": [],
                }
                self._record_log(ev, [], summary, "request")
                return True
            pre_context["candidates"] = self._collect_candidates_snapshot(
                t["skill"], t.get("target"), t["deadline"]
            )
            self.live[tid] = t
            self.submitted[tid] = self.now
            self.task_records[tid] = {
                "id": tid,
                "skill": t["skill"],
                "deadline": t["deadline"],
                "deps": list(t["deps"]),
                "target": t.get("target"),
                "submitted_at": self.now,
                "allowance": max(1, t["deadline"] - self.now),
                "status": "waiting",
                "current_node": None,
                "started_at": None,
                "finish_time": None,
                "finished_at": None,
                "attempts": 0,
                "cost_incurred": 0,
                "last_reason": "等待调度",
            }
            self._enqueue(make_event("tick", t["deadline"], id=tid), priority=-1)
        elif kind == "cancel":
            cancelling = key in self.live
            pre_context["cancelling"] = cancelling
            pre_context["was_node"] = self.running[key][0] if key in self.running else None

        # 调用真实 Switch.step()
        payload = dict(ev, mode=self.mode)
        try:
            actions = self.switch.step(payload)
        except Exception as exc:
            self._switch_ready = False
            self._switch_error = f"Switch.step() 异常: {exc}"
            self.protocol_errors.append(self._switch_error)
            raise

        if not isinstance(actions, list):
            self._switch_ready = False
            self._switch_error = f"Switch.step() 必须返回动作列表，当前返回 {actions!r}（请确认 student.py 已实现）"
            self.protocol_errors.append(self._switch_error)
            raise ValueError(self._switch_error)
        self._switch_ready = True
        self._switch_error = None

        # 解析并严格校验每个动作
        if kind == "discover":
            found_ids: list[str] = []
            if len(actions) == 1 and actions[0][0] == "found" and isinstance(actions[0][1], list):
                found_ids = list(actions[0][1])
            else:
                msg = f"discover 响应格式非法: {actions}"
                anomalies.append(msg)
                self.protocol_errors.append(msg)
            self.last_discover = {
                "time": self.now,
                "skill": ev.get("skill"),
                "target": ev.get("target"),
                "found": found_ids,
            }
            summary = (
                f"能力查询 skill={ev.get('skill')}"
                + (f", target={ev.get('target')}" if ev.get("target") else "")
                + f" → 命中 {len(found_ids)} 个在线节点: [{', '.join(found_ids)}]"
            )
            self.last_decision = {
                "time": self.now,
                "event_type": "discover",
                "headline": f"能力发现命中 {len(found_ids)} 个节点",
                "detail": summary,
                "candidates": [],
                "actions": actions,
            }
            self._record_log(ev, actions, summary, "discover", anomalies)
            return True

        dispatched_pairs: list[tuple[str, str]] = []
        for action in actions:
            if not isinstance(action, (list, tuple)) or len(action) < 2:
                msg = f"非法动作格式: {action}"
                self.protocol_errors.append(msg)
                raise ValueError(msg)
            op, k, *args = action
            if k not in self.live:
                msg = f"协议错误：动作 {action} 指向不存在或已结束的任务 {k}"
                self.protocol_errors.append(msg)
                raise ValueError(msg)
            if cancelling and k == key and op != "cancelled":
                msg = f"协议错误：取消请求 {key} 必须先返回 cancelled，实际 {action}"
                self.protocol_errors.append(msg)
                raise ValueError(msg)
            t = self.live[k]
            rec = self.task_records[k]

            if op == "start":
                if len(args) != 1:
                    msg = f"start 动作参数错误: {action}"
                    self.protocol_errors.append(msg)
                    raise ValueError(msg)
                node = args[0]
                if node not in self.nodes:
                    msg = f"协议错误：派发到不在线节点 {node}"
                    self.protocol_errors.append(msg)
                    raise ValueError(msg)
                a = self.nodes[node]
                if (
                    k in self.running
                    or self.load[node] >= a["capacity"]
                    or t["skill"] not in a["skills"]
                    or not self.completed.issuperset(t["deps"])
                    or self.now >= t["deadline"]
                    or t.get("target") not in (None, node)
                ):
                    msg = f"非法调度: start {k} -> {node} @ t={self.now}"
                    self.protocol_errors.append(msg)
                    raise ValueError(msg)
                finish = self.now + a["delay"]
                self.running[k] = (node, finish)
                self.load[node] += 1
                self.cost += a["cost"]
                self.total_dispatches += 1
                if rec["attempts"] >= 1:
                    self.retries += 1
                rec["attempts"] += 1
                rec["cost_incurred"] += a["cost"]
                rec["status"] = "running"
                rec["current_node"] = node
                rec["started_at"] = self.now
                rec["finish_time"] = finish
                rec["last_reason"] = (
                    f"t={self.now} 按 {self.mode} 派发至 {node} (delay={a['delay']}s, cost={a['cost']}, 预计 t={finish} 完成)"
                )
                self._enqueue(make_event("done", finish, id=k, agent=node), priority=0)
                dispatched_pairs.append((k, node))
                self.last_edges.append(
                    {
                        "kind": "start",
                        "from": "switch",
                        "to": node,
                        "task": k,
                        "label": f"start {k} → {node}",
                    }
                )
                continue

            if args:
                msg = f"终态动作只包含动作名和任务编号: {action}"
                self.protocol_errors.append(msg)
                raise ValueError(msg)

            if op == "result" and kind == "done" and k == key and self.now < t["deadline"]:
                self.completed.add(k)
                allow = max(1, t["deadline"] - self.submitted[k])
                self.latency += (self.now - self.submitted[k]) / allow
                self.service_delay_sum += self.now - self.submitted[k]
                rec["status"] = "completed"
                rec["finished_at"] = self.now
                rec["current_node"] = None
                rec["last_reason"] = f"t={self.now} 由 {ev['agent']} 按时交付（总耗时 {self.now - self.submitted[k]}s）"
                self.last_edges.append(
                    {
                        "kind": "result",
                        "from": ev["agent"],
                        "to": "switch",
                        "task": k,
                        "label": f"result {k}",
                    }
                )
            elif op == "reject" and k not in self.running:
                self.rejected += 1
                rec["status"] = "rejected"
                rec["finished_at"] = self.now
                rec["current_node"] = None
                rec["last_reason"] = f"t={self.now} 无匹配在线节点，拒绝接续"
                self.last_edges.append(
                    {
                        "kind": "reject",
                        "from": "requester",
                        "to": "switch",
                        "task": k,
                        "label": f"reject {k}",
                    }
                )
            elif op == "expire" and self.now >= t["deadline"]:
                self.expired += 1
                prev_node = self.running[k][0] if k in self.running else "switch"
                rec["status"] = "expired"
                rec["finished_at"] = self.now
                rec["current_node"] = None
                rec["last_reason"] = f"t={self.now} 到达截止时间 {t['deadline']}，超时释放"
                self.last_edges.append(
                    {
                        "kind": "expire",
                        "from": prev_node,
                        "to": "switch",
                        "task": k,
                        "label": f"expire {k}",
                    }
                )
            elif op == "cancelled" and cancelling and k == key:
                self.cancelled += 1
                prev_node = self.running[k][0] if k in self.running else "switch"
                rec["status"] = "cancelled"
                rec["finished_at"] = self.now
                rec["current_node"] = None
                rec["last_reason"] = f"t={self.now} 任务被撤销并释放资源"
                self.last_edges.append(
                    {
                        "kind": "cancelled",
                        "from": prev_node,
                        "to": "switch",
                        "task": k,
                        "label": f"cancelled {k}",
                    }
                )
            else:
                msg = f"非法终态动作: {action} @ event={ev}"
                self.protocol_errors.append(msg)
                raise ValueError(msg)

            if k in self.running:
                self.load[self.running.pop(k)[0]] -= 1
            del self.live[k]

        if (kind in ("done", "tick") and key is not None and key in self.live) or (
            cancelling and key in self.live
        ):
            msg = f"协议错误：未处理回执、超时或取消 ({kind} {key})"
            anomalies.append(msg)
            self.protocol_errors.append(msg)
            raise ValueError(msg)

        # 生成人类可读的路由决策说明
        summary, decision = self._build_decision_summary(ev, actions, pre_context, dispatched_pairs)
        if not is_bootstrap:
            self.last_decision = decision
        self._record_log(ev, actions, summary, kind, anomalies)
        return True

    def _build_decision_summary(
        self,
        ev: dict,
        actions: list,
        pre: dict,
        dispatched: list[tuple[str, str]],
    ) -> tuple[str, dict]:
        kind = ev["type"]
        act_text = "、".join(_describe_action_brief(a) for a in actions) if actions else "无动作 []"

        if kind == "register":
            a = ev["agent"]
            nid = a["id"]
            if pre.get("was_online"):
                old = pre.get("old_spec") or {}
                cap_diff = f"容量 {old.get('capacity')} → {a['capacity']}" if old.get("capacity") != a["capacity"] else f"容量 {a['capacity']}"
                headline = f"节点 {nid} 热更新配置（{cap_diff}，保留在途占用 {self.load[nid]}）"
            elif pre.get("was_offline"):
                headline = f"节点 {nid} 恢复上线（cap={a['capacity']}, delay={a['delay']}s, cost={a['cost']}）"
            else:
                headline = f"注册节点 {nid}（技能 {'/'.join(a['skills'])}, cap={a['capacity']}, delay={a['delay']}s, cost={a['cost']}）"
            detail = headline + (f"；立即唤醒队列：{act_text}" if actions else "；当前无待派发就绪任务。")
            return detail, {
                "time": self.now,
                "event_type": kind,
                "headline": headline,
                "detail": detail,
                "candidates": [],
                "actions": actions,
            }

        if kind == "offline":
            nid = ev["id"]
            disrupted = pre.get("disrupted") or []
            if disrupted:
                headline = f"节点 {nid} 下线：在途任务 {', '.join(disrupted)} 退回队列"
                if dispatched:
                    detail = f"{headline}，并按 {self.mode} 立即改路：{act_text}（原已发起计算仍计费）。"
                else:
                    detail = f"{headline}，当前无可用空闲节点，保持等待队列排队（原已发起计算仍计费）。"
            else:
                headline = f"节点 {nid} 下线（无在途任务受影响）"
                detail = headline
            return detail, {
                "time": self.now,
                "event_type": kind,
                "headline": headline,
                "detail": detail,
                "candidates": [],
                "actions": actions,
            }

        if kind == "request":
            t = ev["task"]
            tid = t["id"]
            cands = pre.get("candidates") or []
            if dispatched:
                chosen_node = dispatched[0][1]
                a = self.nodes[chosen_node]
                headline = f"请求 {tid} [{t['skill']}] → 路由至节点 {chosen_node}（策略：{self.mode}）"
                detail = (
                    f"截止 t={t['deadline']}（允许 {t['deadline'] - self.now}s），候选在线节点 {len(cands)} 个；"
                    f"选中 {chosen_node}（delay={a['delay']}s, cost={a['cost']}, 预计 t={self.now + a['delay']} 完成）。"
                )
            elif any(a[0] == "reject" for a in actions):
                headline = f"请求 {tid} [{t['skill']}] 被拒绝（无匹配在线节点）"
                detail = f"当前无在线节点同时满足 skill={t['skill']}" + (
                    f" 且 target={t['target']}" if t.get("target") else ""
                ) + "，立即返回 reject。"
            elif any(a[0] == "expire" for a in actions):
                headline = f"请求 {tid} 到达时已过期（t={self.now} ≥ deadline {t['deadline']}）"
                detail = headline
            else:
                unready_deps = [d for d in t["deps"] if d not in self.completed]
                if unready_deps:
                    reason = f"前驱尚未完成（等待 {', '.join(unready_deps)}）"
                elif not any(c["free"] for c in cands):
                    reason = "全部匹配节点并发位已满"
                elif not any(c["feasible"] for c in cands if c["free"]):
                    reason = "空闲节点时延将超过截止时间（custom 可行性保护或暂缓派发）"
                else:
                    reason = "由策略暂留等待队列"
                if tid in self.task_records:
                    self.task_records[tid]["last_reason"] = f"排队：{reason}"
                headline = f"请求 {tid} [{t['skill']}] 进入等待队列"
                detail = f"{reason}，截止 t={t['deadline']}；当前等待队列深度 {len(self.live) - len(self.running)}。"
            return detail, {
                "time": self.now,
                "event_type": kind,
                "headline": headline,
                "detail": detail,
                "candidates": cands,
                "actions": actions,
            }

        if kind == "done":
            tid = ev["id"]
            nid = ev["agent"]
            elapsed = self.now - self.submitted.get(tid, self.now)
            headline = f"节点 {nid} 完成任务 {tid} 并释放并发位"
            if dispatched:
                detail = f"任务 {tid} 按时交付（耗时 {elapsed}s）并释放 {nid}，紧接着唤醒队列：{', '.join(f'{k}→{n}' for k, n in dispatched)}。"
            elif any(a[0] == "expire" for a in actions):
                detail = f"任务 {tid} 完成回执到达时已超时（t={self.now}），按 expire 释放节点 {nid}。"
            else:
                detail = f"节点 {nid} 按时交付任务 {tid}（耗时 {elapsed}s）并释放并发位。"
            return detail, {
                "time": self.now,
                "event_type": kind,
                "headline": headline,
                "detail": detail,
                "candidates": [],
                "actions": actions,
            }

        if kind == "cancel":
            tid = ev["id"]
            if pre.get("cancelling"):
                was_node = pre.get("was_node")
                headline = f"撤销任务 {tid}" + (f"（释放节点 {was_node} 并发位）" if was_node else "（移出等待队列）")
                detail = f"动作序列：{act_text}"
            else:
                headline = f"撤销任务 {tid}（任务不存在或已终态，忽略）"
                detail = headline
            return detail, {
                "time": self.now,
                "event_type": kind,
                "headline": headline,
                "detail": detail,
                "candidates": [],
                "actions": actions,
            }

        if kind == "tick":
            headline = f"时钟检查 t={self.now}" + (f"（触发任务 {ev.get('id')}）" if ev.get("id") else "")
            detail = f"动作：{act_text}" if actions else f"t={self.now} 无到期任务。"
            return detail, {
                "time": self.now,
                "event_type": kind,
                "headline": headline,
                "detail": detail,
                "candidates": [],
                "actions": actions,
            }

        return f"{kind}: {act_text}", {
            "time": self.now,
            "event_type": kind,
            "headline": f"{kind}",
            "detail": act_text,
            "candidates": [],
            "actions": actions,
        }

    def step_next(self, count: int = 1) -> dict:
        with self._lock:
            executed = 0
            while executed < count and self.pending:
                _, _, _, ev = heapq.heappop(self.pending)
                if self._execute_event(ev):
                    executed += 1
            return self.get_state()

    def advance_time(self, delta: int = 1) -> dict:
        with self._lock:
            delta = max(1, int(delta))
            target = self.now + delta
            while self.pending and self.pending[0][0] <= target:
                _, _, _, ev = heapq.heappop(self.pending)
                self._execute_event(ev)
            if self.now < target:
                self._advance_clock(target)
                self._execute_event(make_event("tick", target))
            return self.get_state()

    def run_all(self, max_steps: int = 2000) -> dict:
        with self._lock:
            steps = 0
            while self.pending and steps < max_steps:
                _, _, _, ev = heapq.heappop(self.pending)
                if self._execute_event(ev):
                    steps += 1
            return self.get_state()

    def register_node(self, node_id: str, skills: list[str], capacity: int, delay: int, cost: int) -> dict:
        with self._lock:
            node_id = node_id.strip()
            if not node_id:
                raise ValueError("节点 ID 不能为空")
            clean_skills = [s.strip() for s in skills if s and s.strip()]
            if not clean_skills:
                raise ValueError("至少需要指定一个能力标签")
            capacity = int(capacity)
            delay = int(delay)
            cost = int(cost)
            if capacity < 1 or delay < 1 or cost < 0:
                raise ValueError("参数非法：capacity >= 1, delay >= 1, cost >= 0")
            ev = make_register(make_agent(node_id, clean_skills, capacity, delay, cost), self.now)
            self._execute_event(ev)
            return self.get_state()

    def set_node_offline(self, node_id: str) -> dict:
        with self._lock:
            ev = make_event("offline", self.now, id=node_id)
            self._execute_event(ev)
            return self.get_state()

    def set_node_online(self, node_id: str) -> dict:
        with self._lock:
            if node_id not in self.node_catalog:
                raise ValueError(f"未知节点 {node_id}")
            spec = dict(self.node_catalog[node_id])
            ev = make_register(spec, self.now)
            self._execute_event(ev)
            return self.get_state()

    def discover(self, skill: str, target: str | None = None) -> dict:
        with self._lock:
            skill = skill.strip()
            if not skill:
                raise ValueError("查询能力 skill 不能为空")
            tgt = target.strip() if isinstance(target, str) and target.strip() else None
            ev = make_event("discover", self.now, skill=skill, target=tgt)
            self._execute_event(ev)
            return self.get_state()

    def submit_task(
        self,
        task_id: str | None,
        skill: str,
        allowance: int | None = None,
        deadline: int | None = None,
        deps: list[str] | None = None,
        target: str | None = None,
    ) -> dict:
        with self._lock:
            skill = skill.strip()
            if not skill:
                raise ValueError("任务所需能力 skill 不能为空")
            tid = (task_id or "").strip()
            if not tid:
                while f"U{self.custom_task_counter}" in self.submitted:
                    self.custom_task_counter += 1
                tid = f"U{self.custom_task_counter}"
                self.custom_task_counter += 1
            if deadline is not None:
                dl = int(deadline)
            else:
                allow = int(allowance) if allowance is not None else 15
                dl = self.now + allow
            clean_deps = [d.strip() for d in (deps or []) if d and d.strip()]
            tgt = target.strip() if isinstance(target, str) and target.strip() else None
            ev = make_request(make_task(tid, skill, dl, clean_deps, tgt), self.now)
            self._execute_event(ev)
            return self.get_state()

    def cancel_task(self, task_id: str) -> dict:
        with self._lock:
            ev = make_event("cancel", self.now, id=task_id)
            self._execute_event(ev)
            return self.get_state()

    def compare_all_policies(self) -> dict:
        """在全新独立的 Switch 实例上对当前预设运行全部 5 种策略，返回横向对比结果。"""
        with self._lock:
            source_events = [self._clone_event(e) for e in self._base_events]
            preset_title = (
                self.presets[self.preset_id]["title"]
                if self.preset_id in self.presets
                else self.preset_id
            )

        results = []
        for mode in VALID_MODES:
            try:
                tmp = InteractiveEngine.__new__(InteractiveEngine)
                tmp._lock = threading.RLock()
                tmp.presets = {}
                tmp.mode = mode
                tmp.preset_id = "compare"
                tmp._base_events = []
                tmp._init_empty_state()
                for e in source_events:
                    tmp._enqueue(json.loads(json.dumps(e)), priority=1)
                steps = 0
                while tmp.pending and steps < 5000:
                    _, _, _, ev = heapq.heappop(tmp.pending)
                    if tmp._execute_event(ev):
                        steps += 1
                metrics = _compute_metrics_from_state(
                    tmp.submitted,
                    tmp.completed,
                    tmp.rejected,
                    tmp.cost,
                    tmp.latency,
                    tmp.service_delay_sum,
                    tmp.usage,
                    tmp.capacity,
                    tmp.registered_pools,
                    tmp.now,
                    len(tmp.live),
                )
                results.append(
                    {
                        "mode": mode,
                        "ok": True,
                        "metrics": metrics,
                        "dispatches": tmp.total_dispatches,
                        "retries": tmp.retries,
                        "expired": tmp.expired,
                        "cancelled": tmp.cancelled,
                        "stale_receipts": tmp.stale_receipts,
                        "sim_end_time": tmp.now,
                    }
                )
            except Exception as exc:
                results.append({"mode": mode, "ok": False, "error": str(exc)})
        return {"preset_id": self.preset_id, "preset_title": preset_title, "results": results}

    def _peek_next_actionable(self) -> dict | None:
        for t, prio, serial, ev in sorted(self.pending):
            kind = ev["type"]
            key = ev.get("id")
            if kind == "tick" and key is not None and key not in self.live:
                continue
            if kind == "done":
                expected = self.running.get(key)
                if expected != (ev["agent"], t):
                    stale_sig = (key, ev["agent"], t)
                    if not (stale_sig in self.offline_stale_done and (expected is None or expected[0] != ev["agent"])):
                        continue
            return ev
        return None

    def _count_actionable_pending(self) -> int:
        cnt = 0
        for t, _, _, ev in self.pending:
            kind = ev["type"]
            key = ev.get("id")
            if kind == "tick" and key is not None and key not in self.live:
                continue
            if kind == "done":
                expected = self.running.get(key)
                if expected != (ev["agent"], t):
                    stale_sig = (key, ev["agent"], t)
                    if not (stale_sig in self.offline_stale_done and (expected is None or expected[0] != ev["agent"])):
                        continue
            cnt += 1
        return cnt

    def get_state(self) -> dict:
        with self._lock:
            snap, consistent, snap_notes = self._safe_snapshot()
            metrics = _compute_metrics_from_state(
                self.submitted,
                self.completed,
                self.rejected,
                self.cost,
                self.latency,
                self.service_delay_sum,
                self.usage,
                self.capacity,
                self.registered_pools,
                self.now,
                len(self.live),
            )
            metrics["expired"] = self.expired
            metrics["cancelled"] = self.cancelled
            metrics["dispatches"] = self.total_dispatches
            metrics["retries"] = self.retries
            metrics["stale_receipts"] = self.stale_receipts

            # 合并在线与离线节点目录（按 ID 升序）
            node_list = []
            for nid in sorted(self.node_catalog.keys()):
                spec = self.nodes.get(nid) or self.node_catalog[nid]
                online = nid in self.nodes
                busy = self.load[nid] if online else 0
                cap_time = self.capacity[nid]
                util = (self.usage[nid] / cap_time) if cap_time > 0 else 0.0
                active_tasks = [
                    {"id": tid, "finish_time": fin, "deadline": self.live[tid]["deadline"]}
                    for tid, (owner, fin) in self.running.items()
                    if owner == nid and tid in self.live
                ]
                node_list.append(
                    {
                        "id": nid,
                        "online": online,
                        "skills": list(spec["skills"]),
                        "capacity": spec["capacity"],
                        "busy": busy,
                        "delay": spec["delay"],
                        "cost": spec["cost"],
                        "utilization": util,
                        "active_tasks": sorted(active_tasks, key=lambda x: x["finish_time"]),
                    }
                )

            # 精确按 switch.snapshot() 组织 active 与 waiting 视图
            waiting_ids = snap.get("waiting", []) if isinstance(snap, dict) else []
            active_map = snap.get("active", {}) if isinstance(snap, dict) else {}

            waiting_list = []
            for tid in waiting_ids:
                rec = self.task_records.get(tid, {})
                deps_status = [
                    {"id": d, "done": d in self.completed}
                    for d in rec.get("deps", [])
                ]
                waiting_list.append(
                    {
                        "id": tid,
                        "skill": rec.get("skill", "?"),
                        "deadline": rec.get("deadline", 0),
                        "remaining": rec.get("deadline", 0) - self.now,
                        "submitted_at": rec.get("submitted_at", 0),
                        "deps": deps_status,
                        "ready": all(d["done"] for d in deps_status),
                        "target": rec.get("target"),
                        "attempts": rec.get("attempts", 0),
                        "reason": rec.get("last_reason", ""),
                    }
                )

            active_list = []
            for tid, nid in sorted(active_map.items()):
                rec = self.task_records.get(tid, {})
                fin = self.running[tid][1] if tid in self.running else rec.get("finish_time")
                dl = rec.get("deadline", 0)
                active_list.append(
                    {
                        "id": tid,
                        "node": nid,
                        "skill": rec.get("skill", "?"),
                        "submitted_at": rec.get("submitted_at", 0),
                        "started_at": rec.get("started_at", 0),
                        "finish_time": fin,
                        "deadline": dl,
                        "remaining": dl - self.now,
                        "will_meet_deadline": (fin is not None and fin < dl),
                        "attempts": rec.get("attempts", 1),
                        "cost_incurred": rec.get("cost_incurred", 0),
                    }
                )

            all_skills = sorted({s for n in node_list for s in n["skills"]})
            preset_summaries = [
                {
                    "id": p["id"],
                    "title": p["title"],
                    "short_title": p["short_title"],
                    "tag": p["tag"],
                    "description": p["description"],
                }
                for p in self.presets.values()
            ]

            return {
                "now": self.now,
                "mode": self.mode,
                "modes": list(VALID_MODES),
                "preset_id": self.preset_id,
                "presets": preset_summaries,
                "switch_ready": self._switch_ready,
                "switch_error": self._switch_error,
                "snapshot": snap,
                "snapshot_consistent": consistent,
                "snapshot_notes": snap_notes,
                "nodes": node_list,
                "skills": all_skills,
                "active_sessions": active_list,
                "waiting_queue": waiting_list,
                "task_history": list(self.task_records.values())[-60:],
                "metrics": metrics,
                "pending_count": self._count_actionable_pending(),
                "next_event": self._peek_next_actionable(),
                "event_log": list(reversed(self.event_log[-120:])),
                "last_edges": self.last_edges,
                "last_decision": self.last_decision,
                "last_discover": self.last_discover,
                "protocol_errors": self.protocol_errors[-20:],
            }


ENGINE = InteractiveEngine()


class WorkbenchHandler(BaseHTTPRequestHandler):
    server_version = "AgentSwitchWorkbench/1.0"

    def log_message(self, fmt: str, *args) -> None:
        # 仅将简洁访问日志输出到 stderr，保持 stdout 干净
        sys.stderr.write(f"[workbench] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, rel_path: str) -> None:
        target = (FRONTEND_DIR / rel_path).resolve()
        if not str(target).startswith(str(FRONTEND_DIR)) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime = f"{mime}; charset=utf-8"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send_static("index.html")
            return
        if path in ("/style.css", "/app.js"):
            self._send_static(path.lstrip("/"))
            return
        if path == "/api/state":
            self._send_json(ENGINE.get_state())
            return
        if path == "/api/health":
            self._send_json({"ok": True, "repo_root": str(REPO_ROOT)})
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
            if path == "/api/preset":
                if "group" in body:
                    data = ENGINE.load_sim_scenario(
                        int(body["group"]),
                        int(body.get("seed", 42)),
                        int(body.get("size", 40)),
                        body.get("mode"),
                    )
                else:
                    data = ENGINE.load_preset(
                        str(body["preset_id"]),
                        mode=body.get("mode"),
                        bootstrap_registers=bool(body.get("bootstrap_registers", True)),
                    )
                self._send_json(data)
                return
            if path == "/api/reset":
                if body.get("blank"):
                    data = ENGINE.reset_blank(mode=body.get("mode"))
                else:
                    data = ENGINE.reset_current()
                self._send_json(data)
                return
            if path == "/api/reload":
                self._send_json(ENGINE.reload_student())
                return
            if path == "/api/mode":
                self._send_json(ENGINE.set_mode(str(body["mode"]), rerun=bool(body.get("rerun", False))))
                return
            if path == "/api/step":
                self._send_json(ENGINE.step_next(int(body.get("count", 1))))
                return
            if path == "/api/advance":
                self._send_json(ENGINE.advance_time(int(body.get("delta", 1))))
                return
            if path == "/api/run_all":
                self._send_json(ENGINE.run_all(int(body.get("max_steps", 2000))))
                return
            if path == "/api/node/register":
                raw_skills = body.get("skills", [])
                if isinstance(raw_skills, str):
                    skills = [s.strip() for s in raw_skills.replace("，", ",").split(",") if s.strip()]
                else:
                    skills = list(raw_skills)
                data = ENGINE.register_node(
                    str(body["id"]),
                    skills,
                    int(body["capacity"]),
                    int(body["delay"]),
                    int(body["cost"]),
                )
                self._send_json(data)
                return
            if path == "/api/node/offline":
                self._send_json(ENGINE.set_node_offline(str(body["id"])))
                return
            if path == "/api/node/online":
                self._send_json(ENGINE.set_node_online(str(body["id"])))
                return
            if path == "/api/discover":
                self._send_json(ENGINE.discover(str(body["skill"]), body.get("target")))
                return
            if path == "/api/task/submit":
                raw_deps = body.get("deps", [])
                if isinstance(raw_deps, str):
                    deps = [d.strip() for d in raw_deps.replace("，", ",").split(",") if d.strip()]
                else:
                    deps = list(raw_deps or [])
                data = ENGINE.submit_task(
                    body.get("id"),
                    str(body["skill"]),
                    allowance=body.get("allowance"),
                    deadline=body.get("deadline"),
                    deps=deps,
                    target=body.get("target"),
                )
                self._send_json(data)
                return
            if path == "/api/task/cancel":
                self._send_json(ENGINE.cancel_task(str(body["id"])))
                return
            if path == "/api/compare":
                self._send_json(ENGINE.compare_all_policies())
                return
            self._send_json({"error": f"未知接口: {path}"}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            sys.stderr.write(traceback.format_exc())
            self._send_json(
                {"error": str(exc), "state": ENGINE.get_state()},
                status=HTTPStatus.BAD_REQUEST,
            )


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentSwitch 交互式操作台服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument("--open", action="store_true", help="启动后自动打开默认浏览器")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}/"
    server = ReusableThreadingHTTPServer((args.host, args.port), WorkbenchHandler)
    print(f"AgentSwitch Workbench 已启动: {url}")
    print(f"绑定交换机模块: {Path(student_module.__file__).resolve()}")
    print("按 Ctrl+C 停止服务。")
    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭 AgentSwitch Workbench...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
