"""自拟测试：四个独立场景，其中两个保留「先失败后通过」的真实执行记录。

运行：python student_tests/run_tests.py
不读取教师公开用例，只依据 PROTOCOL.md 与项目任务书构造事件序列。
"""
import io
import json
import sys
import traceback
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from student import Switch  # noqa: E402
from public_cases import agent, event, register, request, task  # noqa: E402


class BrokenOffline(Switch):
    """初版缺陷复现：节点下线时不把受影响的执行中任务放回等待队列。"""

    def _offline(self, node_id, mode):
        self.nodes.pop(node_id, None)
        self.running = {k: v for k, v in self.running.items() if v != node_id}
        return []


class BrokenDone(Switch):
    """初版缺陷复现：回执处理只交付结果，不唤醒等待队列。"""

    def _done(self, event, mode):
        tid = event["id"]
        if self.running.get(tid) != event["agent"]:
            return []
        del self.running[tid]
        self.terminal.add(tid)
        self.completed.add(tid)
        return [["result", tid]]


def run_steps(sw, steps, mode="static"):
    """逐步执行 (标签, 事件, 期望动作或 None)，返回实际输出列表。"""
    outputs = []
    for label, e, expected in steps:
        if e["type"] == "snapshot":
            actual = sw.snapshot()
        else:
            actual = sw.step(dict(e, mode=mode))
        outputs.append((label, actual))
        if expected is not None:
            assert actual == expected, f"{label}: 期望 {expected}，实际 {actual}"
    return outputs


def case_offline_reroute(S=Switch):
    """测试 1：节点下线后执行中任务回队列并立即改路，不丢任务。"""
    a, b = agent("A", capacity=1, delay=2, cost=3), agent("B", capacity=1, delay=4, cost=2)
    sw = S()
    steps = [
        ("注册 A", register(a), []),
        ("注册 B", register(b), []),
        ("请求 T1", request(task("T1", deadline=20)), [["start", "T1", "A"]]),
        ("A 下线改路", event("offline", 1, id="A"), [["start", "T1", "B"]]),
        ("快照", event("snapshot", 1), {"online": ["B"], "waiting": [], "active": {"T1": "B"}}),
        ("回执", event("done", 5, id="T1", agent="B"), [["result", "T1"]]),
        ("旧 A 回执", event("done", 6, id="T1", agent="A"), []),
    ]
    return run_steps(sw, steps, "custom")


def case_dep_join(S=Switch):
    """测试 2：并行前驱汇合，最后一个前驱回执交付后同事件唤醒后继任务。"""
    sw = S()
    steps = [
        ("注册 A", register(agent("A", capacity=2, delay=1)), []),
        ("注册 B", register(agent("B", capacity=2, delay=1)), []),
        ("请求 T1", request(task("T1", deadline=20)), [["start", "T1", "A"]]),
        ("请求 T2", request(task("T2", deadline=20)), [["start", "T2", "A"]]),
        ("请求 T3 依赖 T1,T2", request(task("T3", deadline=20, deps=["T1", "T2"])), []),
    ]
    steps += [
        ("T1 完成", event("done", 1, id="T1", agent="A"), [["result", "T1"]]),
        ("T2 完成并唤醒 T3", event("done", 1, id="T2", agent="A"),
         [["result", "T2"], ["start", "T3", "A"]]),
        ("T3 完成", event("done", 2, id="T3", agent="A"), [["result", "T3"]]),
        ("最终快照", event("snapshot", 2), {"online": ["A", "B"], "waiting": [], "active": {}}),
    ]
    return run_steps(sw, steps, "static")


def case_expire_cancel():
    """测试 3：超时与取消必须释放资源，且旧回执不再产生终态动作。"""
    sw = Switch()
    steps = [
        ("注册 A", register(agent("A", capacity=1, delay=2)), []),
        ("请求 T1", request(task("T1", deadline=1)), [["start", "T1", "A"]]),
        ("T1 超时", event("tick", 1, id="T1"), [["expire", "T1"]]),
        ("请求 T2", request(task("T2", deadline=20), 1), [["start", "T2", "A"]]),
        ("取消 T2", event("cancel", 2, id="T2"), [["cancelled", "T2"]]),
        ("旧回执 T1", event("done", 3, id="T1", agent="A"), []),
        ("旧回执 T2", event("done", 3, id="T2", agent="A"), []),
        ("最终快照", event("snapshot", 3), {"online": ["A"], "waiting": [], "active": {}}),
    ]
    return run_steps(sw, steps, "static")


def case_custom_load_balance():
    """测试 4：并发突发时 custom 在快慢异构节点间分散负载，且全部按时完成。"""
    sw = Switch()
    a = agent("A", ["math"], capacity=1, delay=2, cost=6)
    b = agent("B", ["math"], capacity=1, delay=4, cost=2)
    actions = [sw.step(dict(register(a), mode="custom")), sw.step(dict(register(b), mode="custom"))]
    for i in range(4):
        actions.append(sw.step(dict(request(task(f"T{i}", deadline=20)), mode="custom")))
    # 时刻 0：T0->A、T1->B、T2/T3 进入等待队列
    assert actions[2] == [["start", "T0", "A"]]
    assert actions[3] == [["start", "T1", "B"]]
    assert actions[4] == [] and actions[5] == []
    assert sw.snapshot() == {"online": ["A", "B"], "waiting": ["T2", "T3"],
                             "active": {"T0": "A", "T1": "B"}}
    actions.append(sw.step(dict(event("done", 2, id="T0", agent="A"), mode="custom")))
    actions.append(sw.step(dict(event("done", 4, id="T1", agent="B"), mode="custom")))
    actions.append(sw.step(dict(event("done", 6, id="T2", agent="A"), mode="custom")))
    actions.append(sw.step(dict(event("done", 8, id="T3", agent="B"), mode="custom")))
    picked = [x[2] for act in actions if act for x in act if x[0] == "start"]
    assert picked.count("A") == 2 and picked.count("B") == 2, f"负载未均衡：{picked}"
    assert len([x for act in actions if act for x in act if x[0] == "result"]) == 4
    assert sw.snapshot() == {"online": ["A", "B"], "waiting": [], "active": {}}
    return picked


def capture_failure(name, fn):
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            fn()
    except AssertionError as exc:
        return f"[FAIL] {name}: {exc}\n"
    raise RuntimeError(f"预期失败但通过了：{name}")


def main():
    lines = ["自拟测试「先失败后通过」真实执行记录", "=" * 60]
    lines.append(capture_failure("测试1 初版 BrokenOffline（下线不回队列）",
                                 lambda: case_offline_reroute(BrokenOffline)))
    lines.append(capture_failure("测试2 初版 BrokenDone（回执不唤醒等待队列）",
                                 lambda: case_dep_join(BrokenDone)))

    results = []
    for name, fn in [
        ("测试1 下线改路", case_offline_reroute),
        ("测试2 并行汇合", case_dep_join),
        ("测试3 超时与取消", case_expire_cancel),
        ("测试4 custom 负载均衡", case_custom_load_balance),
    ]:
        out = fn()
        results.append(name)
        print(f"[PASS] {name} -> {out if isinstance(out, list) else ''.join(out)}")
    lines.append("[PASS] 修复后 student.py 四项自拟测试全部通过")
    (Path(__file__).resolve().parent / "fail_then_pass.log").write_text("\n".join(lines), encoding="utf-8")
    print("\n先失败后通过记录已写入 student_tests/fail_then_pass.log")
    print(f"共 {len(results)} 项自拟测试通过")


if __name__ == "__main__":
    main()
