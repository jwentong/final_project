"""按任务书的时刻注入输入，保存每步动作、快照及计费。"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frontend.console import Console


def replay(name, commands):
    ui = Console()
    for line in commands:
        ui.command(line)
    path = Path(__file__).parent / "logs" / (name + ".jsonl")
    path.write_text("".join(json.dumps(row) + "\n" for row in ui.log), encoding="utf-8")
    print(name, ui.results, ui.bill)
    assert ui.results == {"T1": ("result", {"target": 4, "normal": 4, "failover": 6}[name])}
    assert sum(a[0] == "result" for row in ui.log for a in row["actions"]) == 1
    assert ui.log[-1]["snapshot"]["active"] == {}
    return ui


if __name__ == "__main__":
    base = ["up B math 1 4 2", "up A math 1 4 6", "find math", "advance 1"]
    direct = replay("target", base + ["req T1 math 9 B", "advance 4"])
    assert direct.log[2]["actions"] == [["found", ["A", "B"]]]
    assert direct.log[3]["snapshot"]["active"] == {"T1": "B"}
    base += ["req T1 math 9", "advance 2"]
    normal = replay("normal", base + ["advance 2", "advance 2"])
    failure = replay("failover", base + ["down A", "advance 2", "advance 2"])
    assert normal.bill == 6 and failure.bill == 8
    assert failure.log[-2]["actions"] == []
    assert failure.log[-2]["snapshot"]["active"] == {"T1": "B"}
