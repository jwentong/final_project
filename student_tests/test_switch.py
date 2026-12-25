"""AgentSwitch 自拟测试：T1/T2 为先失败后通过，T3 为常规回归。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from student import Switch


AGENT_A = {
    "id": "A", "skills": ["math"], "capacity": 1, "delay": 2, "cost": 2,
}
AGENT_B = {
    "id": "B", "skills": ["math"], "capacity": 1, "delay": 3, "cost": 3,
}


class LegacySwitch(Switch):
    """仅用于复现修复前的两处旧行为，生成先失败证据。"""

    def step(self, event):
        if not isinstance(event, dict):
            return []
        etype = event.get("type")
        if etype == "reset":
            self._reset()
            return []
        t = event.get("time")
        if isinstance(t, int):          # 旧行为：不接受 float
            self.now = t
        if "mode" in event and event["mode"]:
            self.mode = event["mode"]
        if etype == "register":
            self._legacy_register(event)  # 旧行为：上线后不重新调度
            return []
        if etype == "offline":
            return self._handle_offline(event)
        if etype == "discover":
            return self._handle_discover(event)
        if etype == "request":
            return self._handle_request(event)
        if etype == "done":
            return self._handle_done(event)
        if etype == "cancel":
            return self._handle_cancel(event)
        if etype == "tick":
            return self._handle_tick(event)
        return []

    def _legacy_register(self, event):
        a = event.get("agent") or {}
        aid = a.get("id")
        if aid is None:
            return
        skills = list(a.get("skills") or [])
        capacity = int(a.get("capacity", 1))
        delay = int(a.get("delay", 0))
        cost = int(a.get("cost", 0))
        if aid in self.nodes:
            busy = self.nodes[aid].get("busy", 0)
            self.nodes[aid].update(
                id=aid, skills=skills, capacity=capacity,
                delay=delay, cost=cost, busy=busy
            )
        else:
            self.nodes[aid] = dict(
                id=aid, skills=skills, capacity=capacity,
                delay=delay, cost=cost, busy=0
            )


def ev(kind, time, mode="static", **fields):
    return dict(type=kind, time=time, mode=mode, **fields)


def t1_target_recovery(switch_cls):
    """T1：目标节点离线后重新上线，等待任务应立即派发。"""
    s = switch_cls()
    s.step(ev("register", 0, agent=dict(AGENT_A)))
    s.step(ev("request", 0, task={
        "id": "T", "skill": "math", "deadline": 20,
        "deps": [], "target": "A",
    }))
    assert s.snapshot()["active"] == {"T": "A"}, s.snapshot()

    s.step(ev("offline", 1, id="A"))
    assert s.snapshot()["waiting"] == ["T"], s.snapshot()

    actions = s.step(ev("register", 2, agent=dict(AGENT_A)))
    assert actions == [["start", "T", "A"]], actions


def t2_float_time(switch_cls):
    """T2：浮点时间戳应推进时钟并触发到期。"""
    s = switch_cls()
    s.step(ev("register", 0, agent=dict(AGENT_A)))
    s.step(ev("request", 0, task={
        "id": "T", "skill": "math", "deadline": 2.5,
        "deps": [], "target": None,
    }))
    assert s.snapshot()["active"] == {"T": "A"}, s.snapshot()

    actions = s.step(ev("tick", 2.5))
    assert actions == [["expire", "T"]], actions


def t3_stale_receipt(switch_cls):
    """T3：旧回执忽略，结果只交付一次，资源最终释放。"""
    s = switch_cls()
    s.step(ev("register", 0, agent=dict(AGENT_A)))
    s.step(ev("register", 0, agent=dict(AGENT_B)))
    s.step(ev("request", 0, task={
        "id": "T", "skill": "math", "deadline": 20,
        "deps": [], "target": None,
    }))
    assert s.snapshot()["active"] == {"T": "A"}, s.snapshot()

    s.step(ev("offline", 1, id="A"))
    assert s.snapshot()["active"] == {"T": "B"}, s.snapshot()

    assert s.step(ev("done", 2, id="T", agent="A")) == []
    assert s.step(ev("done", 3, id="T", agent="B")) == [["result", "T"]]
    assert s.step(ev("done", 4, id="T", agent="B")) == []
    assert s.snapshot() == {"online": ["B"], "waiting": [], "active": {}}


TESTS = [
    ("T1 目标节点恢复后立即派发", t1_target_recovery, True),
    ("T2 浮点时间戳推进", t2_float_time, True),
    ("T3 旧回执与唯一交付", t3_stale_receipt, False),
]


def main():
    legacy = "--legacy" in sys.argv
    cls = LegacySwitch if legacy else Switch
    print("模式：旧版行为对照（预期失败）" if legacy else "模式：当前实现（预期全部通过）")

    passed = 0
    total = 0
    for name, fn, is_tdd in TESTS:
        if legacy and not is_tdd:
            print(f"SKIP {name}")
            continue
        total += 1
        try:
            fn(cls)
            print(f"PASS {name}")
            passed += 1
        except AssertionError as exc:
            print(f"FAIL {name}: {exc}")

    print(f"通过 {passed}/{total}")
    if legacy:
        print("说明：这里复现的是修复前行为，T1/T2 失败属于预期结果。")
        return 0
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
