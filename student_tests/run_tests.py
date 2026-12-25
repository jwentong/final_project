"""自拟测试：协议边界、custom 策略行为与仿真器集成。

运行（在项目根目录）：
    python student_tests/run_tests.py
或
    python -m unittest discover -s student_tests -p "run_tests.py"

每个用例直接驱动 student.Switch（必要时配合原版 simulator.simulate），
断言动作序列、快照或仿真指标，不依赖公开用例的预期值。
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from public_cases import agent, event, register, request, task   # noqa: E402
from simulator import scenario, simulate                        # noqa: E402
from student import Switch                                      # noqa: E402


def drive(events, mode="custom"):
    """用全新 Switch 逐步处理事件，返回 (每步结果列表, 交换机)。snapshot 事件返回快照。"""
    switch = Switch()
    out = []
    for e in events:
        if e["type"] == "snapshot":
            out.append(switch.snapshot())
        else:
            out.append(switch.step(dict(e, mode=mode)))
    return out, switch


def in_process(mode):
    """simulate 需要的 send：直接调用 Switch，不经子进程。"""
    state = {}

    def send(e):
        if e["type"] == "reset":
            state["sw"] = Switch()
            return []
        sw = state["sw"]
        return sw.snapshot() if e["type"] == "snapshot" else sw.step(e)

    return send


class ProtocolTests(unittest.TestCase):
    def test_cancel_running_task_releases_slot_and_reschedules(self):
        """取消运行中的任务：先返回 cancelled 释放并发位，再在同一响应里派发等待任务。"""
        actions, switch = drive([
            register(agent("A", delay=2)),
            request(task("x", deadline=20)),
            request(task("y", deadline=20)),
            event("cancel", 1, id="x"),
        ])
        self.assertEqual(actions[1], [["start", "x", "A"]])
        self.assertEqual(actions[2], [])
        self.assertEqual(actions[3], [["cancelled", "x"], ["start", "y", "A"]])
        self.assertEqual(switch.snapshot(), {"online": ["A"], "waiting": [], "active": {"y": "A"}})

    def test_stale_receipt_after_reroute_is_ignored_and_delivery_is_single(self):
        """节点下线后改派：旧节点回执返回 []，新节点回执只交付一次，重复回执再次返回 []。"""
        actions, switch = drive([
            register(agent("A")), register(agent("B")),
            request(task("x", deadline=20)),
            event("offline", 1, id="A"),
            event("done", 2, id="x", agent="A"),
            event("done", 3, id="x", agent="B"),
            event("done", 3, id="x", agent="B"),
        ])
        self.assertEqual(actions[2], [["start", "x", "A"]])
        self.assertEqual(actions[3], [["start", "x", "B"]])
        self.assertEqual(actions[4], [])
        self.assertEqual(actions[5], [["result", "x"]])
        self.assertEqual(actions[6], [])
        self.assertEqual(switch.snapshot(), {"online": ["B"], "waiting": [], "active": {}})

    def test_expiry_wins_when_deadline_equals_completion_time(self):
        """截止时刻与完成时刻相同：到期优先（static 不做可行性判断，任务已在运行），之后的回执不得再交付。"""
        actions, _ = drive([
            register(agent("A", delay=2)),
            request(task("x", deadline=2)),
            event("tick", 2, id="x"),
            event("done", 2, id="x", agent="A"),
        ], "static")
        self.assertEqual(actions[1], [["start", "x", "A"]])
        self.assertEqual(actions[2], [["expire", "x"]])
        self.assertEqual(actions[3], [])

    def test_custom_does_not_start_a_task_that_cannot_be_delivered_in_time(self):
        """同一场景在 custom 下：完成时刻等于截止时刻的任务不会被派发，到期后返回 expire。"""
        actions, _ = drive([
            register(agent("A", delay=2)),
            request(task("x", deadline=2)),
            event("tick", 2, id="x"),
        ])
        self.assertEqual(actions[1], [])
        self.assertEqual(actions[2], [["expire", "x"]])

    def test_tick_without_id_expires_every_due_task(self):
        actions, switch = drive([
            register(agent("A", capacity=2, delay=9)),
            request(task("x", deadline=3)), request(task("y", deadline=3)),
            request(task("z", deadline=30)),
            event("tick", 3),
        ])
        self.assertEqual(actions[4], [["expire", "x"], ["expire", "y"]])
        self.assertEqual(switch.snapshot()["active"], {"z": "A"})

    def test_predecessor_expiry_rejects_waiting_dependents(self):
        """前驱到期后，尚未执行的后继任务不可能再运行：同一响应内级联 reject（两级传递）。"""
        actions, switch = drive([
            register(agent("A", delay=20)),
            request(task("x", deadline=10)),                 # custom：20 秒来不及，不派发
            request(task("y", deadline=40, deps=["x"])),
            request(task("z", deadline=40, deps=["y"])),
            event("tick", 10, id="x"),
        ])
        self.assertEqual(actions[1], [])
        self.assertEqual(actions[2], [])
        self.assertEqual(actions[3], [])
        self.assertEqual(actions[4], [["expire", "x"], ["reject", "y"], ["reject", "z"]])
        self.assertEqual(switch.snapshot(), {"online": ["A"], "waiting": [], "active": {}})

    def test_running_predecessor_expiry_releases_slot_and_rejects_dependents(self):
        """static 模式下前驱正在运行时到期：释放并发位，并在同一响应里派发其他已就绪任务。"""
        actions, switch = drive([
            register(agent("A", delay=9)),
            request(task("x", deadline=5)),
            request(task("y", deadline=40, deps=["x"])),
            request(task("w", deadline=40)),
            event("tick", 5, id="x"),
        ], "static")
        self.assertEqual(actions[1], [["start", "x", "A"]])
        self.assertEqual(actions[3], [])
        self.assertEqual(actions[4], [["expire", "x"], ["reject", "y"], ["start", "w", "A"]])
        self.assertEqual(switch.snapshot()["active"], {"w": "A"})

    def test_cancel_of_dependent_uses_reject_not_cancelled(self):
        """取消事件只能对被取消的任务返回 cancelled，其后继任务用 reject。"""
        actions, _ = drive([
            register(agent("A", delay=20)),
            request(task("x", deadline=40)),
            request(task("y", deadline=40, deps=["x"])),
            event("cancel", 1, id="x"),
        ])
        self.assertEqual(actions[3], [["cancelled", "x"], ["reject", "y"]])

    def test_duplicate_request_is_never_redispatched(self):
        actions, switch = drive([
            register(agent("A", delay=2)),
            request(task("x", deadline=20)), request(task("x", deadline=20)),
            event("done", 2, id="x", agent="A"),
            request(task("x", deadline=20), 3),
        ])
        self.assertEqual(actions[1], [["start", "x", "A"]])
        self.assertEqual(actions[2], [])
        self.assertEqual(actions[3], [["result", "x"]])
        self.assertEqual(actions[4], [])

    def test_reregistration_updates_capacity_but_keeps_occupancy(self):
        """容量为 2 的节点占了 2 位后改注册为容量 1：保留占用，不能超订；空位释放后按新容量调度。"""
        actions, switch = drive([
            register(agent("A", capacity=2, delay=5)),
            request(task("x", deadline=30)), request(task("y", deadline=30)),
            register(agent("A", capacity=1, delay=5), 1),
            request(task("z", deadline=30), 1),
            event("done", 5, id="x", agent="A"),
        ])
        self.assertEqual(actions[1], [["start", "x", "A"]])
        self.assertEqual(actions[2], [["start", "y", "A"]])
        self.assertEqual(actions[3], [])
        self.assertEqual(actions[4], [])                       # 已占 2 ≥ 新容量 1，排队
        self.assertEqual(switch.snapshot()["waiting"], ["z"])
        self.assertEqual(actions[5], [["result", "x"]])       # 释放后仍占 1 = 容量 1，z 继续等待
        self.assertEqual(switch.snapshot()["active"], {"y": "A"})

    def test_discover_includes_busy_nodes_and_honours_target(self):
        actions, _ = drive([
            register(agent("A", ["math", "code"])), register(agent("B", ["math"])),
            request(task("x", deadline=20)),
            event("discover", 0, skill="math"),
            event("discover", 0, skill="math", target="B"),
            event("discover", 0, skill="code", target="B"),
            event("discover", 0, skill="math", target="C"),
        ])
        self.assertEqual(actions[3], [["found", ["A", "B"]]])
        self.assertEqual(actions[4], [["found", ["B"]]])
        self.assertEqual(actions[5], [["found", []]])
        self.assertEqual(actions[6], [["found", []]])

    def test_no_match_rejects_and_offline_target_task_waits(self):
        """无在线匹配节点立即拒绝；指定节点离线时，其运行中的任务回到等待队列末尾，恢复后再派发。"""
        actions, switch = drive([
            register(agent("A", delay=2)),
            request(task("x", skill="code", deadline=20)),
            request(task("y", deadline=30, target="A")),
            request(task("z", deadline=30, target="A")),
            event("offline", 1, id="A"),
            event("snapshot", 1),
            register(agent("A", delay=2), 2),
            event("done", 4, id="z", agent="A"),
        ])
        self.assertEqual(actions[1], [["reject", "x"]])
        self.assertEqual(actions[2], [["start", "y", "A"]])
        self.assertEqual(actions[3], [])
        self.assertEqual(actions[4], [])                       # 改不了路：y 回到队列末尾，等待 A 恢复
        self.assertEqual(actions[5], {"online": [], "waiting": ["z", "y"], "active": {}})
        self.assertEqual(actions[6], [["start", "z", "A"]])   # 按入队顺序先派 z
        self.assertEqual(actions[7], [["result", "z"], ["start", "y", "A"]])

    def test_request_that_is_already_expired_and_cancel_of_unknown_task(self):
        actions, _ = drive([
            register(agent("A")),
            request(task("x", deadline=0)),
            event("cancel", 0, id="nope"),
            event("offline", 0, id="ghost"),
            event("done", 0, id="x", agent="A"),
        ])
        self.assertEqual(actions[1], [["expire", "x"]])
        self.assertEqual(actions[2], [])
        self.assertEqual(actions[3], [])
        self.assertEqual(actions[4], [])

    def test_depends_on_failed_predecessor_is_rejected_on_arrival(self):
        actions, _ = drive([
            register(agent("A", delay=3)),
            request(task("x", deadline=2)),
            event("tick", 2, id="x"),
            request(task("y", deadline=30, deps=["x"]), 2),
        ])
        self.assertEqual(actions[2], [["expire", "x"]])
        self.assertEqual(actions[3], [["reject", "y"]])

    def test_release_wakes_other_skill_on_shared_node(self):
        """多能力节点释放唯一的并发位后，另一能力的等待任务也应立即获调度。"""
        actions, switch = drive([
            register(agent("A", ["math", "code"], delay=2)),
            request(task("x", "math")), request(task("y", "code")),
            event("done", 2, id="x", agent="A"),
        ])
        self.assertEqual(actions[2], [])
        self.assertEqual(actions[3], [["result", "x"], ["start", "y", "A"]])
        self.assertEqual(switch.snapshot()["waiting"], [])

    def test_last_predecessor_wakes_join_on_idle_node(self):
        """汇合节点一直空闲，最后一个异能力前驱完成时才触发派发。"""
        actions, switch = drive([
            register(agent("A", ["math"], delay=1)),
            register(agent("B", ["code"], delay=2)),
            register(agent("C", ["review"])),
            request(task("x", "math")), request(task("y", "code")),
            request(task("join", "review", deps=["x", "y"])),
            event("done", 1, id="x", agent="A"),
            event("done", 2, id="y", agent="B"),
        ])
        self.assertEqual(actions[5:], [[], [["result", "x"]],
                                       [["result", "y"], ["start", "join", "C"]]])
        self.assertEqual(switch.snapshot()["active"], {"join": "C"})

    def test_cancel_and_expiry_remove_only_due_waiters(self):
        """取消最早到期项，再插入更早的截止时间，核对到期动作和剩余队列顺序。"""
        actions, switch = drive([
            register(agent("A", delay=8)), request(task("run")),
            request(task("skip", deadline=2)), request(task("live")),
            request(task("late", deadline=6)), event("cancel", 1, id="skip"),
            event("tick", 2), request(task("early", deadline=4), 3),
            event("tick", 4), event("snapshot", 4), event("tick", 6),
            event("done", 8, id="run", agent="A"),
        ])
        self.assertEqual(actions[5:9], [[["cancelled", "skip"]], [], [], [["expire", "early"]]])
        self.assertEqual(actions[9]["waiting"], ["live", "late"])
        self.assertEqual(actions[10], [["expire", "late"]])
        self.assertEqual(actions[11], [["result", "run"], ["start", "live", "A"]])
        self.assertEqual(switch.snapshot()["waiting"], [])

    def test_reregistration_updates_waiting_routes(self):
        """节点改能力时保留在途任务，恢复能力时立即派发原队列内的指定目标请求。"""
        actions, switch = drive([
            register(agent("A", ["math"], delay=2)), request(task("x")),
            request(task("y", target="A")),
            register(agent("A", ["code"], capacity=2), 1),
            event("done", 2, id="x", agent="A"),
            register(agent("A", ["math", "code"]), 3),
        ])
        self.assertEqual(actions[2:], [[], [], [["result", "x"]], [["start", "y", "A"]]])
        self.assertEqual(switch.snapshot()["active"], {"y": "A"})


class StrategyTests(unittest.TestCase):
    def test_last_slot_strict_deadline_and_recheck(self):
        """t=2 到最大截止 12 只剩 4 次交付，不能把正好在 12 完成的一次算进去。"""
        events = [register(agent("A", delay=2)), request(task("first"))]
        events += [request(task(str(d), deadline=d)) for d in range(5, 13)]
        events += [event("done", 2, id="first", agent="A"),
                   register(agent("B", delay=1), 2)]
        actions, sw = drive(events)
        self.assertEqual(actions[-2], [["result", "first"], ["start", "9", "A"]])
        self.assertEqual(actions[-1], [["start", "5", "B"]])
        self.assertEqual(sw.snapshot()["waiting"], ["6", "7", "8", "10", "11", "12"])

    def test_last_slot_honours_target(self):
        """即使指定任务更紧迫，也不能借用其他节点的空位。"""
        actions, sw = drive([
            register(agent("A", delay=2)), register(agent("B", delay=1)),
            request(task("a", target="A")), request(task("b", target="B")),
            request(task("pinned", deadline=5, target="A")), request(task("free")),
            event("done", 1, id="b", agent="B"),
        ])
        self.assertEqual(actions[-1], [["result", "b"], ["start", "free", "B"]])
        self.assertEqual(sw.snapshot()["waiting"], ["pinned"])

    def test_custom_zero_cost_queue(self):
        """所有节点免费时，首次选路和队列补位均不应出现除零。"""
        events = [register(agent("A", cost=0)), request(task("x")), request(task("y"))]
        m = simulate(in_process("custom"), events, "custom")
        self.assertEqual(m["rate"], 1.0)
        self.assertEqual(m["cost"], 0)

    def test_custom_never_pays_for_a_task_that_cannot_finish_in_time(self):
        """节点时延 5、截止 4：custom 不得派发，仿真器记录的派发费用应为 0。"""
        events = [register(agent("A", delay=5, cost=7)), request(task("x", deadline=4))]
        m = simulate(in_process("custom"), events, "custom")
        self.assertEqual(m["rate"], 0)
        self.assertEqual(m["cost"], None)

    def test_custom_splits_simultaneous_tasks_over_identical_nodes(self):
        """同一时刻到达的两个任务在两个相同节点上应各占一个节点（公平项看得到刚派发的任务），
        即使先到的节点还有空位，也不会把两个任务都压在它上面。"""
        _, switch = drive([
            register(agent("A", capacity=2, delay=3, cost=2)),
            register(agent("B", capacity=2, delay=3, cost=2)),
            request(task("x", deadline=20)), request(task("y", deadline=20)),
        ])
        self.assertEqual(sorted(switch.snapshot()["active"].values()), ["A", "B"])

    def test_custom_keeps_fast_node_for_urgent_task(self):
        """快节点空出时，只有在它上面才能按时完成的紧迫任务必须优先拿到它；宽松任务随后用慢节点。"""
        events = [register(agent("F", delay=1, cost=5)), register(agent("S", delay=8, cost=5)),
                  request(task("f1", deadline=50, target="F")),      # 占住 F 到第 1 秒
                  request(task("s1", deadline=50, target="S")),      # 占住 S 到第 8 秒
                  request(task("slack", deadline=70)),               # 宽松：先到，但哪里都能完成
                  request(task("tight", deadline=8)),                # 紧迫：慢节点 8 秒来不及
                  event("done", 1, id="f1", agent="F"),
                  event("done", 2, id="tight", agent="F"),
                  event("done", 8, id="s1", agent="S"),
                  event("done", 16, id="slack", agent="S")]
        actions, _ = drive(events)
        self.assertEqual(actions[2], [["start", "f1", "F"]])
        self.assertEqual(actions[3], [["start", "s1", "S"]])
        self.assertEqual(actions[4], [])                             # slack：两个节点都忙，等待
        self.assertEqual(actions[5], [])                             # tight：等待
        self.assertEqual(actions[6], [["result", "f1"], ["start", "tight", "F"]])   # 紧迫任务先拿快节点
        self.assertEqual(actions[7], [["result", "tight"], ["start", "slack", "F"]])  # 快节点再次空出才轮到宽松任务
        self.assertEqual(actions[8], [["result", "s1"]])
        m = simulate(in_process("custom"), events, "custom")
        self.assertEqual(m["rate"], 1.0)

    def test_custom_prefers_cheaper_node_without_starving_others(self):
        """时延相同、成本 9/9/1 的三个节点：custom 把更多任务交给便宜节点使 C 低于 4，
        但仍给昂贵节点分配任务以维持公平（完全不用它们时 J 只有 1/3）。"""
        events = [register(agent("N0", delay=3, cost=9)), register(agent("N1", delay=3, cost=9)),
                  register(agent("N2", delay=3, cost=1))]
        events += [request(task(f"T{i}", deadline=3 * i + 30), 3 * i) for i in range(90)]
        m = simulate(in_process("custom"), events, "custom")
        self.assertEqual(m["rate"], 1.0)
        self.assertLess(m["cost"], 4.5)                      # 三节点均分为 6.33
        self.assertGreater(m["fairness"], 0.6)               # 只用便宜节点时为 0.333

    def test_custom_prefers_faster_node_when_costs_are_equal(self):
        """成本相同的两个节点都能按时完成时，custom 的归一化时延应低于随机均分的水平。"""
        events = [register(agent("A", delay=2, cost=3)), register(agent("B", delay=9, cost=3))]
        events += [request(task(f"T{i}", deadline=2 * i + 30), 2 * i) for i in range(60)]
        m = simulate(in_process("custom"), events, "custom")
        self.assertEqual(m["rate"], 1.0)
        self.assertLess(m["latency"], 11.0 / 2 / 30)           # 均分：(2+9)/2/30 ≈ 0.183

    def test_random_mode_is_reproducible(self):
        events = [register(agent("A")), register(agent("B")), register(agent("C"))]
        events += [request(task(f"T{i}", deadline=i + 20), i) for i in range(30)]
        first = [json.dumps(a) for a in drive(events, "random")[0]]
        second = [json.dumps(a) for a in drive(events, "random")[0]]
        self.assertEqual(first, second)

    def test_baseline_modes_match_public_semantics(self):
        """static 取 ID 最小者；least_load 取已用比例最小者；round_robin 游标从 0 起每次派发加 1。"""
        self.assertEqual(drive([register(agent("B")), register(agent("A")), request(task("x"))], "static")[0][2],
                         [["start", "x", "A"]])
        actions, _ = drive([register(agent("A", capacity=2)), register(agent("B")), request(task("x")),
                            request(task("y"))], "least_load")
        self.assertEqual(actions[2], [["start", "x", "A"]])
        self.assertEqual(actions[3], [["start", "y", "B"]])
        actions, _ = drive([register(agent("A")), register(agent("B")), request(task("x")),
                            event("done", 2, id="x", agent="A"), request(task("y"), 3)], "round_robin")
        self.assertEqual(actions[2], [["start", "x", "A"]])
        self.assertEqual(actions[4], [["start", "y", "B"]])


class SimulatorIntegrationTests(unittest.TestCase):
    def test_all_eight_groups_run_without_protocol_errors(self):
        """用原版仿真器跑 8 类场景 × 3 个种子：无非法调度/非法终态，且 custom 的 P 不低于 least_load。"""
        for group in range(1, 9):
            for seed in (42, 1, 2):
                custom = simulate(in_process("custom"), scenario(group, seed), "custom")
                base = simulate(in_process("least_load"), scenario(group, seed), "least_load")
                self.assertTrue(custom["rate"] > 0, f"H{group} seed {seed} 无成功任务")
                self.assertGreaterEqual(score(custom), score(base), f"H{group} seed {seed}")

    def test_response_size_stays_far_below_64_kib(self):
        """大规模场景下，单次响应的 JSON 长度必须远小于 64 KiB。"""
        largest = 0
        for e in scenario(2, 42):
            pass
        state = {}

        def send(e):
            nonlocal largest
            if e["type"] == "reset":
                state["sw"] = Switch()
                return []
            r = state["sw"].step(e)
            largest = max(largest, len(json.dumps(r)))
            return r

        simulate(send, scenario(2, 42), "custom")
        self.assertLess(largest, 8192)


def score(m):
    if not m["rate"]:
        return 0.0
    return 0.40 * m["rate"] + 0.25 * (1 - m["latency"]) + m["rate"] * (
        0.20 * (min(1.0, 4.0 / m["cost"]) if m["cost"] else 1.0) + 0.15 * m["fairness"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
