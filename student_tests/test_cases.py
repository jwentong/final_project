# -*- coding: utf-8 -*-
"""自拟测试：三个独立场景，每个场景从全新 Switch 开始。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from student import Switch


def run(events, mode="static"):
    sw = Switch()
    out = []
    for e in events:
        out.append(sw.step(dict(e, mode=mode)))
    return out, sw.snapshot()


def check(name, got, want):
    ok = got == want
    print(("PASS" if ok else "FAIL"), name)
    if not ok:
        print("  期望", want)
        print("  实际", got)
    return ok


def main():
    results = []

    # 测试1：故障改路 + 旧回执忽略
    from public_cases import agent, task, register, request, event
    a, b = agent("A"), agent("B")
    ev = [register(a), register(b), request(task("x")),
          event("offline", 1, id="A"),
          event("done", 2, id="x", agent="A"),
          event("done", 3, id="x", agent="B")]
    acts, snap = run(ev)
    results.append(check("故障改路+旧回执", acts,
                         [[], [], [["start", "x", "A"]], [["start", "x", "B"]],
                          [], [["result", "x"]]]))

    # 测试2：满载排队 + 释放再调度
    ev = [register(agent("A")), request(task("x")), request(task("y")),
          event("done", 2, id="x", agent="A")]
    acts, snap = run(ev)
    results.append(check("满载排队+释放再调度", acts,
                         [[], [["start", "x", "A"]], [], [["result", "x"], ["start", "y", "A"]]]))
    results.append(check("释放后快照", snap, {"online": ["A"], "waiting": [], "active": {"y": "A"}}))

    # 测试3：并行汇合 + 前驱约束
    ev = [register(a), register(b), request(task("x")), request(task("y")),
          request(task("z", deps=["x", "y"])),
          event("done", 2, id="x", agent="A"),
          event("done", 3, id="y", agent="B")]
    acts, snap = run(ev)
    results.append(check("并行汇合+前驱约束", acts,
                         [[], [], [["start", "x", "A"]], [["start", "y", "B"]], [],
                          [["result", "x"]], [["result", "y"], ["start", "z", "A"]]]))

    print(f"通过 {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
