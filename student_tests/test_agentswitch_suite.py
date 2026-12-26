"""AgentSwitch 自拟综合测试套件（涵盖协议边界、DAG、故障恢复、custom 策略与性能回归）。

兼容运行方式：
- 标准库 unittest：python student_tests/test_agentswitch_suite.py
- unittest 发现：  python -m unittest discover -s student_tests -v
- pytest：         pytest -v student_tests
"""

from __future__ import annotations

import ast
import json
import os
import sys
import time
import tracemalloc
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from channel import Channel
from public_cases import agent, event, register, request, task
from simulator import scenario, simulate
from student import Switch


REMOVED_IN_PY312 = {"asynchat", "asyncore", "distutils", "imp", "smtpd"}


def compute_p(metrics: dict) -> float:
    """按 SCORING.md 计算综合性能指标 P。"""
    rate = metrics["rate"]
    latency = metrics["latency"]
    cost = metrics["cost"]
    fairness = metrics["fairness"]
    if not rate or not cost:
        return 0.0
    return (
        0.40 * rate
        + 0.25 * (1.0 - latency)
        + rate * (0.20 * min(1.0, 4.0 / cost) + 0.15 * fairness)
    )


def make_inprocess_sender():
    """构造与 worker.py 等价的内存适配器，供 simulator.simulate 调用。"""
    holder = {"sw": Switch()}

    def send(ev):
        kind = ev["type"]
        if kind == "reset":
            holder["sw"] = Switch()
            return []
        if kind == "snapshot":
            return holder["sw"].snapshot()
        return holder["sw"].step(ev)

    return send


class TestAgentSwitchSuite(unittest.TestCase):
    """AgentSwitch 协议边界与 custom 路由策略自拟测试集（T1–T8）。"""

    def test_t1_reregister_preserves_busy_and_discover_includes_busy(self):
        """T1: 重复注册保留 busy 占用并更新能力/容量/时延/成本；discover 返回含忙节点的升序列表。"""
        sw = Switch()
        mode = "static"

        self.assertEqual(sw.step(dict(register(agent("A", ["math"], capacity=1, delay=2, cost=5), 0), mode=mode)), [])
        self.assertEqual(sw.step(dict(register(agent("B", ["math"], capacity=1, delay=3, cost=4), 0), mode=mode)), [])

        # A、B 全部占满
        self.assertEqual(
            sw.step(dict(request(task("T1", "math", deadline=20), 0), mode=mode)),
            [["start", "T1", "A"]],
        )
        self.assertEqual(
            sw.step(dict(request(task("T2", "math", deadline=20), 0), mode=mode)),
            [["start", "T2", "B"]],
        )

        # discover 必须包含忙节点且按 ID 升序
        self.assertEqual(
            sw.step(dict(event("discover", 0, skill="math", target=None), mode=mode)),
            [["found", ["A", "B"]]],
        )
        self.assertEqual(
            sw.step(dict(event("discover", 0, skill="math", target="B"), mode=mode)),
            [["found", ["B"]]],
        )

        # T3 满载排队
        self.assertEqual(sw.step(dict(request(task("T3", "math", deadline=20), 0), mode=mode)), [])
        self.assertEqual(sw.snapshot(), {"online": ["A", "B"], "waiting": ["T3"], "active": {"T1": "A", "T2": "B"}})

        # 重复注册 A：扩容至 capacity=2 并新增 code 能力，保留原有 busy=1 -> 恰好释放 1 个空位，立即唤醒 T3
        updated_a = agent("A", ["math", "code"], capacity=2, delay=4, cost=1)
        self.assertEqual(sw.step(dict(register(updated_a, 1), mode=mode)), [["start", "T3", "A"]])

        # 若 busy 被错误清零，T4 会被立刻派发；正确行为应是 A 已达 2/2 满载，T4 排队等待
        self.assertEqual(sw.step(dict(request(task("T4", "code", deadline=25), 1), mode=mode)), [])
        self.assertEqual(
            sw.snapshot(),
            {"online": ["A", "B"], "waiting": ["T4"], "active": {"T1": "A", "T2": "B", "T3": "A"}},
        )
        self.assertEqual(
            sw.step(dict(event("discover", 1, skill="code", target=None), mode=mode)),
            [["found", ["A"]]],
        )
        self.assertEqual(
            sw.step(dict(event("discover", 1, skill="code", target="B"), mode=mode)),
            [["found", []]],
        )

        # 再次重复注册 A：缩容为 capacity=1 且移除 math 能力，busy 仍为 2
        shrunk_a = agent("A", ["code"], capacity=1, delay=4, cost=1)
        self.assertEqual(sw.step(dict(register(shrunk_a, 1), mode=mode)), [])
        self.assertEqual(
            sw.step(dict(event("discover", 1, skill="math", target=None), mode=mode)),
            [["found", ["B"]]],
        )

        # T1 完成 -> A 的 busy 从 2 降为 1，仍未低于 capacity=1，不得提前派发 T4
        self.assertEqual(
            sw.step(dict(event("done", 2, id="T1", agent="A"), mode=mode)),
            [["result", "T1"]],
        )
        # T3 完成 -> A 的 busy 从 1 降为 0，低于 capacity=1，立即派发等待中的 T4
        self.assertEqual(
            sw.step(dict(event("done", 5, id="T3", agent="A"), mode=mode)),
            [["result", "T3"], ["start", "T4", "A"]],
        )

        # 仿真器核验：重复注册更新 delay/cost 后计费与完成时刻严格生效
        sim_events = [
            register(agent("A", ["math"], capacity=1, delay=2, cost=9), 0),
            request(task("S1", "math", deadline=20), 0),
            register(agent("A", ["math"], capacity=2, delay=4, cost=1), 1),
            request(task("S2", "math", deadline=20), 1),
        ]
        metrics = simulate(make_inprocess_sender(), sim_events, mode="static")
        self.assertEqual(metrics["rate"], 1.0)
        # S1 费用 9 + S2 费用 1 = 10 -> 单位成本 5.0
        self.assertAlmostEqual(metrics["cost"], 5.0, places=6)

    def test_t2_same_timestamp_ordering_multi_expire_and_cancel_skip_unready(self):
        """T2: 同刻多任务按入队顺序批量超时、tick<done<request 优先级，以及 cancel 释放后跳过未就绪 DAG 任务。"""
        # 2A: 同一 tick 触发多个任务到期（含运行中与排队中），须按入队序先输出全部 expire，再调度就绪任务
        sw = Switch()
        mode = "static"
        sw.step(dict(register(agent("A", ["math"], capacity=1, delay=10, cost=2), 0), mode=mode))
        self.assertEqual(sw.step(dict(request(task("T1", "math", deadline=5), 0), mode=mode)), [["start", "T1", "A"]])
        self.assertEqual(sw.step(dict(request(task("T2", "math", deadline=5), 0), mode=mode)), [])
        self.assertEqual(sw.step(dict(request(task("T3", "math", deadline=5), 0), mode=mode)), [])
        self.assertEqual(sw.step(dict(request(task("T4", "math", deadline=20), 0), mode=mode)), [])

        actions = sw.step(dict(event("tick", 5, id="T1"), mode=mode))
        self.assertEqual(
            actions,
            [["expire", "T1"], ["expire", "T2"], ["expire", "T3"], ["start", "T4", "A"]],
        )
        self.assertEqual(sw.snapshot(), {"online": ["A"], "waiting": [], "active": {"T4": "A"}})

        # 2B: 仿真器内验证同刻顺序：t=5 时 tick(-1) 先于 done(0) 先于 request(1)
        sim_events = [
            register(agent("A", ["math"], capacity=1, delay=5, cost=3), 0),
            register(agent("B", ["math"], capacity=1, delay=5, cost=3), 0),
            # T_eq 于 t=5 完成且 deadline=5，必须超时（tick 先于 done）
            request(task("T_eq", "math", deadline=5), 0),
            # T_ok 于 t=5 完成且 deadline=6，必须按时交付并释放 B
            request(task("T_ok", "math", deadline=6), 0),
            # t=5 新到达的两任务应立即占用被 tick 与 done 释放的 A、B
            request(task("T_n1", "math", deadline=20), 5),
            request(task("T_n2", "math", deadline=20), 5),
        ]
        metrics = simulate(make_inprocess_sender(), sim_events, mode="static")
        self.assertAlmostEqual(metrics["rate"], 0.75, places=6)
        self.assertAlmostEqual(metrics["cost"], 4.0, places=6)

        # 2C: cancel 先返回终态并释放资源，随后调度等待队列时跳过排在前面的未就绪 DAG 任务
        sw2 = Switch()
        sw2.step(dict(register(agent("A", ["math"], capacity=1, delay=5, cost=2), 0), mode=mode))
        sw2.step(dict(register(agent("B", ["math"], capacity=1, delay=5, cost=2), 0), mode=mode))
        self.assertEqual(sw2.step(dict(request(task("T_act", "math", deadline=20), 0), mode=mode)), [["start", "T_act", "A"]])
        self.assertEqual(sw2.step(dict(request(task("T_dep", "math", deadline=20), 0), mode=mode)), [["start", "T_dep", "B"]])
        self.assertEqual(sw2.step(dict(request(task("T_blocked", "math", deadline=20, deps=["T_dep"]), 0), mode=mode)), [])
        self.assertEqual(sw2.step(dict(request(task("T_ready", "math", deadline=20, deps=[]), 0), mode=mode)), [])

        self.assertEqual(
            sw2.step(dict(event("cancel", 1, id="T_act"), mode=mode)),
            [["cancelled", "T_act"], ["start", "T_ready", "A"]],
        )
        self.assertEqual(
            sw2.snapshot(),
            {"online": ["A", "B"], "waiting": ["T_blocked"], "active": {"T_dep": "B", "T_ready": "A"}},
        )
        # 取消等待中的任务与重复取消
        self.assertEqual(sw2.step(dict(event("cancel", 2, id="T_blocked"), mode=mode)), [["cancelled", "T_blocked"]])
        self.assertEqual(sw2.step(dict(event("cancel", 2, id="T_blocked"), mode=mode)), [])
        self.assertEqual(sw2.snapshot(), {"online": ["A", "B"], "waiting": [], "active": {"T_dep": "B", "T_ready": "A"}})

    def test_t3_fault_rerouting_stale_receipt_recovery_and_double_cost(self):
        """T3: 故障改路、旧回执忽略、唯一交付、离线节点恢复唤醒等待任务及二次派发精确计费。"""
        # 3A: 故障立即改路 + 旧回执忽略 + 重复回执忽略
        sw = Switch()
        mode = "static"
        sw.step(dict(register(agent("A", ["math"], capacity=1, delay=5, cost=7), 0), mode=mode))
        sw.step(dict(register(agent("B", ["math"], capacity=1, delay=4, cost=3), 0), mode=mode))
        self.assertEqual(sw.step(dict(request(task("T1", "math", deadline=20), 0), mode=mode)), [["start", "T1", "A"]])
        self.assertEqual(sw.step(dict(event("offline", 2, id="A"), mode=mode)), [["start", "T1", "B"]])

        # A 的旧回执到达必须静默忽略
        self.assertEqual(sw.step(dict(event("done", 5, id="T1", agent="A"), mode=mode)), [])
        self.assertEqual(sw.snapshot(), {"online": ["B"], "waiting": [], "active": {"T1": "B"}})

        # B 的有效回执唯一交付；重复回执忽略
        self.assertEqual(sw.step(dict(event("done", 6, id="T1", agent="B"), mode=mode)), [["result", "T1"]])
        self.assertEqual(sw.step(dict(event("done", 7, id="T1", agent="B"), mode=mode)), [])
        self.assertEqual(sw.snapshot(), {"online": ["B"], "waiting": [], "active": {}})

        # 3B: simulator.simulate 核验重派累计计费（A 费用 7 + B 费用 3 = 10）
        sim_events = [
            register(agent("A", ["math"], capacity=1, delay=5, cost=7), 0),
            register(agent("B", ["math"], capacity=1, delay=4, cost=3), 0),
            request(task("T1", "math", deadline=20), 0),
            event("offline", 2, id="A"),
        ]
        metrics = simulate(make_inprocess_sender(), sim_events, mode="static")
        self.assertEqual(metrics["rate"], 1.0)
        self.assertAlmostEqual(metrics["cost"], 10.0, places=6)
        self.assertAlmostEqual(metrics["latency"], 6.0 / 20.0, places=6)

        # 3C: 无空闲节点时离线任务回到等待队列，节点恢复（register）立即唤醒
        sw2 = Switch()
        a_node = agent("A", ["math"], capacity=1, delay=5, cost=2)
        b_node = agent("B", ["math"], capacity=1, delay=10, cost=2)
        sw2.step(dict(register(a_node, 0), mode=mode))
        sw2.step(dict(register(b_node, 0), mode=mode))
        self.assertEqual(sw2.step(dict(request(task("T1", "math", deadline=25), 0), mode=mode)), [["start", "T1", "A"]])
        self.assertEqual(sw2.step(dict(request(task("T2", "math", deadline=25), 0), mode=mode)), [["start", "T2", "B"]])
        self.assertEqual(sw2.step(dict(event("offline", 1, id="A"), mode=mode)), [])
        self.assertEqual(sw2.snapshot(), {"online": ["B"], "waiting": ["T1"], "active": {"T2": "B"}})

        self.assertEqual(sw2.step(dict(register(a_node, 2), mode=mode)), [["start", "T1", "A"]])
        self.assertEqual(sw2.snapshot(), {"online": ["A", "B"], "waiting": [], "active": {"T1": "A", "T2": "B"}})

    def test_t4_dag_parallel_join_nonblocking_and_duplicate_id_idempotency(self):
        """T4: DAG 根->双并行分支->汇合解锁、等待队列不阻塞独立任务、六种状态下的重复 ID 幂等性。"""
        # 4A: DAG 并行汇合 + 非阻塞排队
        sw = Switch()
        mode = "static"
        sw.step(dict(register(agent("A", ["s0"], capacity=1, delay=2, cost=2), 0), mode=mode))
        sw.step(dict(register(agent("B", ["s1"], capacity=1, delay=3, cost=2), 0), mode=mode))
        sw.step(dict(register(agent("C", ["s1"], capacity=1, delay=2, cost=2), 0), mode=mode))

        self.assertEqual(sw.step(dict(request(task("R", "s0", deadline=20), 0), mode=mode)), [["start", "R", "A"]])
        self.assertEqual(sw.step(dict(request(task("B1", "s1", deadline=20, deps=["R"]), 0), mode=mode)), [])
        self.assertEqual(sw.step(dict(request(task("B2", "s1", deadline=20, deps=["R"]), 0), mode=mode)), [])
        self.assertEqual(sw.step(dict(request(task("J", "s0", deadline=20, deps=["B1", "B2"]), 0), mode=mode)), [])
        # IND 晚于 B1/B2/J 到达但无前驱，不得被队首未就绪任务阻塞
        self.assertEqual(sw.step(dict(request(task("IND", "s1", deadline=20), 0), mode=mode)), [["start", "IND", "B"]])

        # R 完成 -> B1 占用空闲的 C，B2 仍等待
        self.assertEqual(
            sw.step(dict(event("done", 2, id="R", agent="A"), mode=mode)),
            [["result", "R"], ["start", "B1", "C"]],
        )
        # IND 完成 -> B 空闲，立即派发 B2
        self.assertEqual(
            sw.step(dict(event("done", 3, id="IND", agent="B"), mode=mode)),
            [["result", "IND"], ["start", "B2", "B"]],
        )
        # 仅 B1 完成 -> B2 未完成，J 不可启动
        self.assertEqual(
            sw.step(dict(event("done", 4, id="B1", agent="C"), mode=mode)),
            [["result", "B1"]],
        )
        # B2 完成 -> 双前驱齐备，J 立即在 A 上启动
        self.assertEqual(
            sw.step(dict(event("done", 6, id="B2", agent="B"), mode=mode)),
            [["result", "B2"], ["start", "J", "A"]],
        )
        self.assertEqual(sw.step(dict(event("done", 8, id="J", agent="A"), mode=mode)), [["result", "J"]])

        # 同组 DAG 在 simulator.simulate 中全量通过
        dag_events = [
            register(agent("A", ["s0"], capacity=1, delay=2, cost=2), 0),
            register(agent("B", ["s1"], capacity=1, delay=3, cost=2), 0),
            register(agent("C", ["s1"], capacity=1, delay=2, cost=2), 0),
            request(task("R", "s0", deadline=20), 0),
            request(task("B1", "s1", deadline=20, deps=["R"]), 0),
            request(task("B2", "s1", deadline=20, deps=["R"]), 0),
            request(task("J", "s0", deadline=20, deps=["B1", "B2"]), 0),
            request(task("IND", "s1", deadline=20), 0),
        ]
        metrics = simulate(make_inprocess_sender(), dag_events, mode="static")
        self.assertEqual(metrics["rate"], 1.0)

        # 4B: 重复任务 ID 幂等性（覆盖 completed / rejected / expired / cancelled / active / waiting）
        sw2 = Switch()
        sw2.step(dict(register(agent("A", ["math"], capacity=1, delay=2, cost=2), 0), mode=mode))

        # 1) completed
        self.assertEqual(sw2.step(dict(request(task("T_done", "math", deadline=10), 0), mode=mode)), [["start", "T_done", "A"]])
        self.assertEqual(sw2.step(dict(event("done", 2, id="T_done", agent="A"), mode=mode)), [["result", "T_done"]])
        self.assertEqual(sw2.step(dict(request(task("T_done", "math", deadline=30), 2), mode=mode)), [])

        # 2) rejected（即使之后新增匹配节点，重复 ID 仍必须静默忽略）
        self.assertEqual(sw2.step(dict(request(task("T_rej", "code", deadline=20), 2), mode=mode)), [["reject", "T_rej"]])
        sw2.step(dict(register(agent("C", ["code"], capacity=1, delay=2, cost=2), 2), mode=mode))
        self.assertEqual(sw2.step(dict(request(task("T_rej", "code", deadline=30), 3), mode=mode)), [])

        # 3) expired
        self.assertEqual(sw2.step(dict(request(task("T_exp", "math", deadline=4), 3), mode=mode)), [["start", "T_exp", "A"]])
        self.assertEqual(sw2.step(dict(event("tick", 4, id="T_exp"), mode=mode)), [["expire", "T_exp"]])
        self.assertEqual(sw2.step(dict(request(task("T_exp", "math", deadline=30), 5), mode=mode)), [])

        # 4) cancelled
        self.assertEqual(sw2.step(dict(request(task("T_can", "math", deadline=30), 5), mode=mode)), [["start", "T_can", "A"]])
        self.assertEqual(sw2.step(dict(event("cancel", 6, id="T_can"), mode=mode)), [["cancelled", "T_can"]])
        self.assertEqual(sw2.step(dict(request(task("T_can", "math", deadline=30), 7), mode=mode)), [])

        # 5) active & 6) waiting
        self.assertEqual(sw2.step(dict(request(task("T_act", "math", deadline=30), 7), mode=mode)), [["start", "T_act", "A"]])
        self.assertEqual(sw2.step(dict(request(task("T_wait", "math", deadline=30), 7), mode=mode)), [])
        self.assertEqual(sw2.step(dict(request(task("T_act", "math", deadline=30), 8), mode=mode)), [])
        self.assertEqual(sw2.step(dict(request(task("T_wait", "math", deadline=30), 8), mode=mode)), [])
        self.assertEqual(
            sw2.snapshot(),
            {"online": ["A", "C"], "waiting": ["T_wait"], "active": {"T_act": "A"}},
        )

    def test_t5_custom_deadline_feasibility_and_switchover(self):
        """T5: custom 策略期限可行性硬约束及紧/松截止时间自动切换（快贵 vs 慢廉）。"""
        # 5A: 慢廉节点 ID 排在前面，紧截止时间必须避开必超时的 A_slow 而选择可按时交付的 B_fast
        sw_tight = Switch()
        sw_tight.step(dict(register(agent("A_slow", ["math"], capacity=1, delay=5, cost=2), 0), mode="custom"))
        sw_tight.step(dict(register(agent("B_fast", ["math"], capacity=1, delay=2, cost=6), 0), mode="custom"))
        # t=2, deadline=5: A_slow 完成时刻 7>=5（必超时），B_fast 完成时刻 4<5（唯一可行）
        actions_tight = sw_tight.step(dict(request(task("T_tight", "math", deadline=5), 2), mode="custom"))
        self.assertEqual(
            actions_tight,
            [["start", "T_tight", "B_fast"]],
            f"紧期限下必须选择唯一可行节点 B_fast，避免派给必超时的 A_slow，实际返回: {actions_tight}",
        )

        # 5B: 课程任务书双节点对照（A 快贵 delay=2,cost=6 vs B 慢廉 delay=5,cost=2）
        # 松期限（allowance=20，B 在 P 指标上严格优于 A）：应选更便宜的可行节点 B
        sw_loose = Switch()
        sw_loose.step(dict(register(agent("A", ["math"], capacity=1, delay=2, cost=6), 0), mode="custom"))
        sw_loose.step(dict(register(agent("B", ["math"], capacity=1, delay=5, cost=2), 0), mode="custom"))
        actions_loose = sw_loose.step(dict(request(task("T_loose", "math", deadline=22), 2), mode="custom"))
        self.assertEqual(
            actions_loose,
            [["start", "T_loose", "B"]],
            f"松期限(t=2, deadline=22)下应优先选择成本更低的可行节点 B，实际返回: {actions_loose}",
        )

        # 紧期限（t=2, deadline=5，B 完成时刻 7>=5 必超时）：同一拓扑下必须切换至 A
        sw_switch = Switch()
        sw_switch.step(dict(register(agent("A", ["math"], capacity=1, delay=2, cost=6), 0), mode="custom"))
        sw_switch.step(dict(register(agent("B", ["math"], capacity=1, delay=5, cost=2), 0), mode="custom"))
        actions_switch = sw_switch.step(dict(request(task("T_switch", "math", deadline=5), 2), mode="custom"))
        self.assertEqual(
            actions_switch,
            [["start", "T_switch", "A"]],
            f"紧期限(t=2, deadline=5)下必须切换至快速节点 A，实际返回: {actions_switch}",
        )

    def test_t6_custom_infeasible_slow_node_guard(self):
        """T6: custom 策略禁止向必超时慢节点派发任务，应等待快节点释放以节省成本并按时交付。"""
        # 6A: 仅慢节点在线且必然超时 -> 不得派发给 S 浪费成本
        sw_only_slow = Switch()
        sw_only_slow.step(dict(register(agent("S", ["math"], capacity=1, delay=10, cost=9), 0), mode="custom"))
        actions_imposs = sw_only_slow.step(dict(request(task("T_imposs", "math", deadline=8), 0), mode="custom"))
        self.assertFalse(
            any(act[0] == "start" and act[2] == "S" for act in actions_imposs),
            f"必超时任务不得派发到慢节点 S 浪费成本，实际返回: {actions_imposs}",
        )

        # 6B: 快节点短暂占满、慢节点空闲但必超时 -> 应等待快节点 t=2 释放后派发到快节点按时交付
        guard_events = [
            register(agent("F", ["math"], capacity=1, delay=2, cost=2), 0),
            register(agent("S", ["math"], capacity=1, delay=10, cost=9), 0),
            request(task("T_hold", "math", deadline=15), 0),
            request(task("T_wait_fast", "math", deadline=8), 0),
        ]
        metrics = simulate(make_inprocess_sender(), guard_events, mode="custom")
        self.assertEqual(
            metrics["rate"],
            1.0,
            f"等待快节点释放应使两任务全部按时完成(rate=1.0)，实际 metrics={metrics}",
        )
        self.assertAlmostEqual(
            metrics["cost"],
            2.0,
            places=6,
            msg=f"不得向慢节点 S 派发浪费成本，单位成功成本应为 2.0，实际 metrics={metrics}",
        )

    def test_t7_custom_h1_to_h8_protocol_invariance_and_regression(self):
        """T7: H1–H8 多随机种子全场景协议零异常验证及 custom 对三基线的综合性能 P 回归门槛。"""
        seeds = (101, 102, 103)
        p_custom = []
        p_least = []
        p_rr = []
        p_random = []
        wins_least = 0
        wins_rr = 0
        wins_random = 0

        for seed in seeds:
            for group in range(1, 9):
                events = scenario(group, seed)
                m_custom = simulate(make_inprocess_sender(), events, mode="custom")
                m_least = simulate(make_inprocess_sender(), events, mode="least_load")
                m_rr = simulate(make_inprocess_sender(), events, mode="round_robin")
                m_random = simulate(make_inprocess_sender(), events, mode="random")

                self.assertGreater(m_custom["rate"], 0.0, f"H{group} (seed={seed}) custom 无成功任务")
                pc = compute_p(m_custom)
                pl = compute_p(m_least)
                prr = compute_p(m_rr)
                pr = compute_p(m_random)
                p_custom.append(pc)
                p_least.append(pl)
                p_rr.append(prr)
                p_random.append(pr)
                if pc > pl:
                    wins_least += 1
                if pc > prr:
                    wins_rr += 1
                if pc > pr:
                    wins_random += 1

        total_runs = len(p_custom)
        mean_custom = sum(p_custom) / total_runs
        mean_least = sum(p_least) / total_runs
        mean_rr = sum(p_rr) / total_runs
        mean_random = sum(p_random) / total_runs

        self.assertGreaterEqual(
            mean_custom,
            mean_least + 0.05,
            f"custom 均值 P({mean_custom:.4f}) 须高于 least_load({mean_least:.4f}) 至少 +0.05",
        )
        self.assertGreaterEqual(
            mean_custom,
            mean_rr + 0.05,
            f"custom 均值 P({mean_custom:.4f}) 须高于 round_robin({mean_rr:.4f}) 至少 +0.05",
        )
        self.assertGreaterEqual(
            mean_custom,
            mean_random + 0.05,
            f"custom 均值 P({mean_custom:.4f}) 须高于 random({mean_random:.4f}) 至少 +0.05",
        )
        min_wins = total_runs - 3  # 至少 21/24 组胜出
        self.assertGreaterEqual(wins_least, min_wins, f"custom 胜出 least_load 仅 {wins_least}/{total_runs}")
        self.assertGreaterEqual(wins_rr, min_wins, f"custom 胜出 round_robin 仅 {wins_rr}/{total_runs}")
        self.assertGreaterEqual(wins_random, min_wins, f"custom 胜出 random 仅 {wins_random}/{total_runs}")

    def test_t8_stdlib_only_channel_limits_and_immediate_deadline_edge(self):
        """T8: 仅依赖 Python 3.12 标准库、无标准输出污染、过期请求边界及 H2 大规模耗时/内存约束。"""
        # 8A: 静态 AST 审计 student.py 仅导入标准库与 baselines，且不向 stdout 直接 print
        student_path = PROJECT_ROOT / "student.py"
        source = student_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(student_path))

        allowed_top = set(sys.stdlib_module_names) - REMOVED_IN_PY312
        allowed_top.add("baselines")
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    self.assertIn(top, allowed_top, f"禁止导入非 Python 3.12 标准库模块: {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                self.assertIn(top, allowed_top, f"禁止从非标准库导入: {node.module}")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                has_file_kw = any(kw.arg == "file" for kw in node.keywords)
                self.assertTrue(has_file_kw, "student.py 禁止无 file=sys.stderr 的 print() 污染标准输出协议")

        # 8B: 到达时刻已 >= deadline 的边界请求应立即 expire 而非 start/reject
        sw = Switch()
        sw.step(dict(register(agent("A", ["math"], capacity=1, delay=2, cost=2), 0), mode="static"))
        self.assertEqual(
            sw.step(dict(request(task("T_zero", "math", deadline=10), 10), mode="static")),
            [["expire", "T_zero"]],
        )
        self.assertEqual(
            sw.step(dict(request(task("T_past", "math", deadline=8), 10), mode="static")),
            [["expire", "T_past"]],
        )

        # 8C: 真实 worker.py + Channel 子进程通信（零 stdout 污染、响应 < 64 KiB）
        old_cwd = os.getcwd()
        os.chdir(PROJECT_ROOT)
        ch = Channel()
        try:
            self.assertEqual(ch({"type": "reset"}), [])
            self.assertEqual(ch(dict(register(agent("A", ["math"], capacity=1, delay=2, cost=2), 0), mode="custom")), [])
            resp = ch(dict(request(task("T_ch", "math", deadline=10), 0), mode="custom"))
            self.assertEqual(resp, [["start", "T_ch", "A"]])
            self.assertLess(len(json.dumps(resp).encode("utf-8")), 65536)
            snap = ch({"type": "snapshot", "time": 0, "mode": "custom"})
            self.assertEqual(snap, {"online": ["A"], "waiting": [], "active": {"T_ch": "A"}})
        finally:
            ch.close()
            if ch.p.stdout is not None and not ch.p.stdout.closed:
                ch.p.stdout.close()
            os.chdir(old_cwd)

        # 8D: H2 大规模（100 节点 / 2000 请求）单步响应耗时与内存峰值校验
        h2_events = scenario(2, 101)
        max_step_sec = 0.0
        max_resp_bytes = 0
        sw_perf = Switch()

        def timed_send(ev):
            nonlocal max_step_sec, max_resp_bytes, sw_perf
            if ev["type"] == "reset":
                sw_perf = Switch()
                return []
            t0 = time.perf_counter()
            out = sw_perf.step(ev)
            dt = time.perf_counter() - t0
            if dt > max_step_sec:
                max_step_sec = dt
            size = len(json.dumps(out).encode("utf-8"))
            if size > max_resp_bytes:
                max_resp_bytes = size
            return out

        tracemalloc.start()
        try:
            t_start = time.perf_counter()
            m_h2 = simulate(timed_send, h2_events, mode="custom")
            total_sec = time.perf_counter() - t_start
            _, peak_bytes = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()

        self.assertGreater(m_h2["rate"], 0.0)
        self.assertLess(max_step_sec, 1.0, f"单步最大耗时 {max_step_sec:.4f}s 接近 4s 限制")
        self.assertLess(total_sec, 15.0, f"H2 整场耗时 {total_sec:.2f}s 过长")
        self.assertLess(max_resp_bytes, 65536, f"单步响应 {max_resp_bytes}B 超出 64 KiB 限制")
        self.assertLess(peak_bytes, 64 * 1024 * 1024, f"峰值内存 {peak_bytes / (1024*1024):.2f} MiB 过高")


if __name__ == "__main__":
    unittest.main(verbosity=2)
