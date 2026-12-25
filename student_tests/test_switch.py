"""AgentSwitch 自拟测试。

运行：python student_tests/test_switch.py
也可以直接对一个旧的、缩水实现做演示：
    python student_tests/test_switch.py --old path/to/old_student.py
该模式会动态加载旧版本作为 Switch，用于重现“先失败后通过”的记录。
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_cases import agent, event, register, request, task  # noqa: E402
from student import Switch as CurrentSwitch  # noqa: E402


def load_switch(path):
    spec = importlib.util.spec_from_file_location("old_student", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Switch


def run(switch_cls):
    results = []

    def check(name, fn):
        try:
            fn()
            results.append((name, True, "PASS"))
        except AssertionError as exc:
            results.append((name, False, str(exc)))

    # 1. 故障改路、取消顺序、恢复与旧回执
    def test_fault_and_cancel():
        sw = switch_cls()
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=3, cost=1), 0)) == []
        assert sw.step(register(agent("B", ["math"], capacity=2, delay=4, cost=2), 0)) == []
        assert sw.step(request(task("T1", "math", deadline=10), 0)) == [["start", "T1", "A"]]
        assert sw.step(request(task("T2", "math", deadline=10), 0)) == [["start", "T2", "A"]]
        assert sw.step(request(task("T3", "math", deadline=10), 0)) == [["start", "T3", "B"]]
        assert sw.step(event("offline", 1, id="A")) == [["start", "T1", "B"]]
        assert sw.snapshot() == {"online": ["B"], "waiting": ["T2"], "active": {"T1": "B", "T3": "B"}}
        acts = sw.step(event("cancel", 1, id="T1"))
        assert acts == [["cancelled", "T1"], ["start", "T2", "B"]], acts
        assert sw.snapshot() == {"online": ["B"], "waiting": [], "active": {"T2": "B", "T3": "B"}}
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=3, cost=1), 2)) == []
        assert sw.snapshot() == {"online": ["A", "B"], "waiting": [], "active": {"T2": "B", "T3": "B"}}
        assert sw.step(event("done", 3, id="T2", agent="A")) == [], "旧节点回执必须忽略"
        assert sw.step(event("done", 4, id="T2", agent="A")) == [], "旧回执不得重复交付"

    # 2. 同刻到期优先于完成；截止前完成唯一交付
    def test_deadline_boundary():
        sw = switch_cls()
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=3, cost=1), 0)) == []
        assert sw.step(request(task("T1", "math", deadline=3), 0)) == [["start", "T1", "A"]]
        assert sw.step(request(task("T2", "math", deadline=5), 0)) == [["start", "T2", "A"]]
        # T1 在 deadline=3 与完成同刻：tick 先到（超时），不会产生 result
        assert sw.step(event("tick", 3)) == [["expire", "T1"]]
        assert sw.snapshot() == {"online": ["A"], "waiting": [], "active": {"T2": "A"}}
        # T2 在 deadline=5 之前（t=3）完成：唯一交付
        assert sw.step(event("done", 3, id="T2", agent="A")) == [["result", "T2"]]
        assert sw.step(event("done", 4, id="T2", agent="A")) == [], "重复回执必须忽略"

    # 3. 协同：前驱、并行、汇合与跳过
    def test_dag():
        sw = switch_cls()
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=2, cost=1), 0)) == []
        assert sw.step(request(task("root", "math", deadline=20), 0)) == [["start", "root", "A"]]
        assert sw.step(request(task("left", "math", deadline=20, deps=["root"]), 1)) == []
        assert sw.step(request(task("right", "math", deadline=20, deps=["root"]), 1)) == []
        assert sw.snapshot() == {"online": ["A"], "waiting": ["left", "right"],
                                 "active": {"root": "A"}}
        acts = sw.step(event("done", 2, id="root", agent="A"))
        assert acts == [["result", "root"], ["start", "left", "A"], ["start", "right", "A"]], acts
        assert sw.step(request(task("join", "math", deadline=20, deps=["left", "right"]), 3)) == []
        acts = sw.step(event("done", 4, id="left", agent="A"))
        assert acts == [["result", "left"]], acts
        acts = sw.step(event("done", 4, id="right", agent="A"))
        assert acts == [["result", "right"], ["start", "join", "A"]], acts
        assert sw.step(event("done", 6, id="join", agent="A")) == [["result", "join"]]

    # 4. 重复注册保留占用、新容量约束派发、重复请求忽略
    def test_register_and_duplicate():
        sw = switch_cls()
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=2, cost=1), 0)) == []
        assert sw.step(request(task("T1", "math", deadline=20), 0)) == [["start", "T1", "A"]]
        assert sw.step(request(task("T1", "math", deadline=20), 0)) == [], "重复请求不得派发"
        # 重复注册保留占用 busy=1，新请求仍可占用第二个并发位
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=2, cost=9), 1)) == []
        assert sw.step(request(task("T2", "math", deadline=20), 1)) == [["start", "T2", "A"]]
        assert sw.snapshot() == {"online": ["A"], "waiting": [], "active": {"T1": "A", "T2": "A"}}

    # 5. 满载排队、容量收紧与释放调度
    def test_queue_and_capacity():
        sw = switch_cls()
        assert sw.step(register(agent("A", ["math"], capacity=1, delay=2, cost=1), 0)) == []
        assert sw.step(request(task("T1", "math", deadline=20), 0)) == [["start", "T1", "A"]]
        assert sw.step(request(task("T2", "math", deadline=20), 0)) == []
        assert sw.step(request(task("T3", "math", deadline=20), 0)) == []
        assert sw.snapshot() == {"online": ["A"], "waiting": ["T2", "T3"], "active": {"T1": "A"}}
        assert sw.step(event("done", 2, id="T1", agent="A")) == [["result", "T1"], ["start", "T2", "A"]]
        # 无匹配能力立即拒绝
        assert sw.step(request(task("X", "code", deadline=20), 2)) == [["reject", "X"]]

    # 6. 发现包含忙节点、轮询游标与固定随机种子
    def test_discover_and_strategies():
        sw = switch_cls()
        assert sw.step(register(agent("B", ["math"], capacity=1, delay=2, cost=1), 0)) == []
        assert sw.step(register(agent("A", ["math"], capacity=1, delay=2, cost=1), 0)) == []
        assert sw.step(register(agent("C", ["math", "code"], capacity=1, delay=2, cost=1), 0)) == []
        assert sw.step(event("discover", 0, skill="math")) == [["found", ["A", "B", "C"]]]
        assert sw.step(event("discover", 0, skill="code", target="C")) == [["found", ["C"]]]
        assert sw.step(event("discover", 0, skill="code", target="A")) == [["found", []]]
        sw.step(request(task("T1", "math", deadline=20), 0))
        assert sw.step(event("discover", 0, skill="math")) == [["found", ["A", "B", "C"]]], "发现包含忙节点"
        # round_robin 从游标 0 开始
        sw2 = switch_cls()
        sw2.step(register(agent("A", ["math"], capacity=1, delay=2, cost=1), 0))
        sw2.step(register(agent("B", ["math"], capacity=1, delay=2, cost=1), 0))
        rr = dict(type="request", time=0, mode="round_robin",
                  task=task("T1", "math", deadline=20))
        assert sw2.step(rr) == [["start", "T1", "A"]]
        done = dict(type="done", time=2, id="T1", agent="A", mode="round_robin")
        assert sw2.step(done) == [["result", "T1"]]
        rr2 = dict(type="request", time=2, mode="round_robin",
                   task=task("T2", "math", deadline=20))
        assert sw2.step(rr2) == [["start", "T2", "B"]]
        # random 固定种子 42 可复现
        def first_pick():
            s = switch_cls()
            s.step(register(agent("A", ["math"], capacity=1, delay=2, cost=1), 0))
            s.step(register(agent("B", ["math"], capacity=1, delay=2, cost=1), 0))
            s.step(register(agent("C", ["math"], capacity=1, delay=2, cost=1), 0))
            e = dict(type="request", time=0, mode="random",
                     task=task("T1", "math", deadline=20))
            return s.step(e)
        assert first_pick() == first_pick()

    # 7. 取消等待中的任务只返回 cancelled 并继续调度后续就绪任务
    def test_cancel_waiting():
        sw = switch_cls()
        assert sw.step(register(agent("A", ["math"], capacity=2, delay=2, cost=1), 0)) == []
        assert sw.step(request(task("T1", "math", deadline=20), 0)) == [["start", "T1", "A"]]
        assert sw.step(request(task("T2", "math", deadline=20), 0)) == [["start", "T2", "A"]]
        assert sw.step(request(task("T3", "math", deadline=20), 0)) == []
        assert sw.step(event("cancel", 0, id="T3")) == [["cancelled", "T3"]]
        assert sw.snapshot() == {"online": ["A"], "waiting": [], "active": {"T1": "A", "T2": "A"}}
        # 取消执行中的任务释放占用并派发队列
        assert sw.step(request(task("T4", "math", deadline=20), 0)) == []
        acts = sw.step(event("cancel", 0, id="T2"))
        assert acts == [["cancelled", "T2"], ["start", "T4", "A"]], acts
        assert sw.snapshot() == {"online": ["A"], "waiting": [], "active": {"T1": "A", "T4": "A"}}

    for idx, item in enumerate([
        ("故障改路/取消顺序/旧回执", test_fault_and_cancel),
        ("截止边界同刻优先", test_deadline_boundary),
        ("前驱并行与汇合", test_dag),
        ("重复注册与重复请求", test_register_and_duplicate),
        ("满载排队与释放调度", test_queue_and_capacity),
        ("发现/轮询/随机种子", test_discover_and_strategies),
        ("取消等待与执行中任务", test_cancel_waiting),
    ], 1):
        check(f"{idx}. {item[0]}", item[1])
    return results


def main():
    if "--old" in sys.argv:
        path = sys.argv[sys.argv.index("--old") + 1]
        switch_cls = load_switch(path)
        label = f"旧版实现 {path}"
    else:
        switch_cls = CurrentSwitch
        label = "当前 student.py"
    results = run(switch_cls)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"自拟测试（{label}）")
    for name, ok, detail in results:
        line = f"{name}: {'PASS' if ok else 'FAIL'}"
        if not ok:
            line += f"  -> {detail[:160]}"
        print(line)
    print(f"通过 {passed}/{len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
