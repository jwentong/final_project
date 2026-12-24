"""自拟测试：覆盖公开用例之外的关键边界，先用桩实现运行记录失败。"""
from student import Switch
from public_cases import agent, task, event, register, request


def send(sw, e, mode="static"):
    return sw.step(dict(e, mode=mode))


def test_cancel_releases_slot_and_starts_next_waiting():
    sw = Switch()
    assert send(sw, register(agent("A", capacity=1), 0)) == []
    assert send(sw, request(task("x", deadline=20), 0)) == [["start", "x", "A"]]
    assert send(sw, request(task("y", deadline=20), 0)) == []
    assert send(sw, event("cancel", 1, id="x")) == [["cancelled", "x"], ["start", "y", "A"]]
    assert sw.snapshot() == {"online": ["A"], "waiting": [], "active": {"y": "A"}}


def test_tick_expires_all_due_then_reschedules():
    sw = Switch()
    assert send(sw, register(agent("A", capacity=1), 0)) == []
    assert send(sw, request(task("x", deadline=1), 0)) == [["start", "x", "A"]]
    assert send(sw, request(task("y", deadline=5), 0)) == []
    assert send(sw, request(task("z", deadline=1), 0)) == []
    assert send(sw, event("tick", 1, id="x")) == [["expire", "x"], ["expire", "z"], ["start", "y", "A"]]


def test_offline_reroutes_and_ignores_stale_done():
    sw = Switch()
    assert send(sw, register(agent("A", delay=2), 0)) == []
    assert send(sw, register(agent("B", delay=2), 0)) == []
    assert send(sw, request(task("x", deadline=20), 0)) == [["start", "x", "A"]]
    assert send(sw, event("offline", 1, id="A")) == [["start", "x", "B"]]
    assert send(sw, event("done", 2, id="x", agent="A")) == []
    assert send(sw, event("done", 3, id="x", agent="B")) == [["result", "x"]]
    assert sw.snapshot() == {"online": ["B"], "waiting": [], "active": {}}


def test_join_waits_for_both_branches():
    sw = Switch()
    assert send(sw, register(agent("A"), 0)) == []
    assert send(sw, register(agent("B"), 0)) == []
    assert send(sw, request(task("root", deadline=30), 0)) == [["start", "root", "A"]]
    assert send(sw, request(task("b1", deps=["root"], deadline=30), 0)) == []
    assert send(sw, request(task("b2", deps=["root"], deadline=30), 0)) == []
    assert send(sw, request(task("join", deps=["b1", "b2"], deadline=30), 0)) == []
    assert send(sw, event("done", 2, id="root", agent="A")) == [
        ["result", "root"], ["start", "b1", "A"], ["start", "b2", "B"]]
    assert send(sw, event("done", 4, id="b1", agent="A")) == [["result", "b1"]]
    assert send(sw, event("done", 5, id="b2", agent="B")) == [["result", "b2"], ["start", "join", "A"]]
    assert sw.snapshot() == {"online": ["A", "B"], "waiting": [], "active": {"join": "A"}}


def test_custom_skips_infeasible_slow_node():
    sw = Switch()
    assert send(sw, register(agent("fast", delay=1, cost=5), 0), "custom") == []
    assert send(sw, register(agent("slow", delay=8, cost=1), 0), "custom") == []
    assert send(sw, request(task("tight", deadline=5), 0), "custom") == [["start", "tight", "fast"]]
    sw2 = Switch()
    send(sw2, register(agent("slow", delay=8, cost=1), 0), "custom")
    assert send(sw2, request(task("z", deadline=3), 0), "custom") == []
    assert sw2.snapshot() == {"online": ["slow"], "waiting": ["z"], "active": {}}
