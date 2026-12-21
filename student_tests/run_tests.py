"""自拟测试：直接驱动 Switch，不依赖教师仿真器。

运行：
    python student_tests/run_tests.py

每个用例自带预期动作序列，逐事件比对返回值，并核对节点容量约束。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402


def ev(kind, time=0, **fields):
    return dict(type=kind, time=time, **fields)


def agent(name, skills=("math",), capacity=1, delay=2, cost=2):
    return dict(id=name, skills=list(skills), capacity=capacity, delay=delay, cost=cost)


def task(name, skill="math", deadline=20, deps=(), target=None):
    return dict(id=name, skill=skill, deadline=deadline, deps=list(deps), target=target)


class Case:
    """一次性会话：同一个 Switch 实例，逐事件核对动作。"""

    def __init__(self, name, mode="custom"):
        self.name = name
        self.mode = mode
        self.sw = Switch()
        self.failed = []

    def step(self, event, expected):
        event = dict(event, mode=self.mode)
        actual = self.sw.step(event)
        if actual != expected:
            self.failed.append((event, expected, actual))
        self._check_capacity()
        return actual

    def snapshot(self, expected):
        actual = self.sw.snapshot()
        if actual != expected:
            self.failed.append(("snapshot", expected, actual))
        return actual

    def _check_capacity(self):
        snap = self.sw.snapshot()
        used = {}
        for node in snap["active"].values():
            used[node] = used.get(node, 0) + 1
        for node_id, count in used.items():
            limit = self.sw.nodes[node_id]["capacity"]
            if count > limit:
                self.failed.append(("容量约束", f"{node_id} <= {limit}", f"{node_id} 实际 {count}"))


# --------------------------------------------------------------------- 用例


def case_stale_receipt():
    """T1 同一节点中断后恢复，旧回执必须作废。

    协议第 5 节：节点中断后旧回执失效。任务在 A 上执行过一次（0->4 秒），
    A 第 2 秒中断后恢复，任务重新派回 A（2->6 秒）。第 4 秒到达的是第一次
    计算的回执，不能被当成第二次计算的结果交付。
    """
    c = Case("同 id 节点恢复后旧回执必须作废")
    c.step(ev("register", 0, agent=agent("A", delay=4)), [])
    c.step(ev("request", 0, task=task("T1", deadline=20)), [["start", "T1", "A"]])
    c.step(ev("offline", 2, id="A"), [])
    c.step(ev("register", 2, agent=agent("A", delay=4)), [["start", "T1", "A"]])
    c.step(ev("done", 4, id="T1", agent="A"), [])
    c.step(ev("done", 6, id="T1", agent="A"), [["result", "T1"]])
    c.snapshot({"online": ["A"], "waiting": [], "active": {}})
    return c


def case_fair_queue():
    """T2 改路的任务不得插队到更早到达的等待任务之前。

    先到先服务：W 第 1 秒入队，R 第 2 秒到达后被派到 G；G 第 3 秒下线，
    R 回到等待队列。第 5 秒 F 空出一个并发位时，应优先派发 W。
    """
    c = Case("改路任务不得插队到更早到达的等待任务之前")
    c.step(ev("register", 0, agent=agent("F", delay=5)), [])
    c.step(ev("register", 0, agent=agent("G", delay=2)), [])
    c.step(ev("request", 0, task=task("P", deadline=30, target="F")), [["start", "P", "F"]])
    c.step(ev("request", 1, task=task("W", deadline=30, target="F")), [])
    c.step(ev("request", 2, task=task("R", deadline=30)), [["start", "R", "G"]])
    c.step(ev("offline", 3, id="G"), [])
    c.step(ev("done", 5, id="P", agent="F"), [["result", "P"], ["start", "W", "F"]])
    return c


def case_cancel_waiting():
    """T3 取消排队中的任务，队首立即补位，队列顺序保持稳定。"""
    c = Case("取消排队任务后队首立即补位")
    c.step(ev("register", 0, agent=agent("A")), [])
    c.step(ev("request", 0, task=task("T1", deadline=20)), [["start", "T1", "A"]])
    c.step(ev("request", 0, task=task("T2", deadline=20)), [])
    c.step(ev("request", 0, task=task("T3", deadline=20)), [])
    c.step(ev("cancel", 1, id="T2"), [["cancelled", "T2"]])
    c.step(ev("done", 2, id="T1", agent="A"), [["result", "T1"], ["start", "T3", "A"]])
    c.snapshot({"online": ["A"], "waiting": [], "active": {"T3": "A"}})
    return c


def case_deadline_tie():
    """T4 到期与完成同刻时，先处理到期，不得交付。"""
    c = Case("同刻先到期后完成")
    c.step(ev("register", 0, agent=agent("A", delay=3)), [])
    c.step(ev("request", 0, task=task("T5", deadline=3)), [["start", "T5", "A"]])
    c.step(ev("tick", 3, id="T5"), [["expire", "T5"]])
    c.step(ev("done", 3, id="T5", agent="A"), [])
    c.snapshot({"online": ["A"], "waiting": [], "active": {}})
    return c


CASES = [case_stale_receipt, case_fair_queue, case_cancel_waiting, case_deadline_tie]


def main():
    failed_total = 0
    for index, build in enumerate(CASES, 1):
        case = build()
        if case.failed:
            failed_total += 1
            print(f"{index:02} {case.name}  FAIL")
            for event, expected, actual in case.failed:
                if event == "snapshot":
                    print(f"     snapshot 预期 {expected}")
                    print(f"     snapshot 实际 {actual}")
                elif event == "容量约束":
                    print(f"     容量越界：预期 {expected}，实际 {actual}")
                else:
                    print(f"     第 {event['time']} 秒 {event['type']} 预期 {expected}，实际 {actual}")
        else:
            print(f"{index:02} {case.name}  PASS")
    print(f"通过 {len(CASES) - failed_total}/{len(CASES)}")
    return 1 if failed_total else 0


if __name__ == "__main__":
    raise SystemExit(main())