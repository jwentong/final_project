"""在相同事件上交替测试原提交与当前 custom，输出逐组数据。

在含有原提交历史的本地仓库中运行 python results/compare_versions.py。
不修改工作树中的 student.py，不联系远端。
"""
import csv
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluate import DEFAULT_SEEDS, score
from simulator import scenario, simulate
from student import Switch

ORIGINAL = "cd2af9d0c92a1cd91bdab435bf557f6fb160900c"
RETEST = tuple(range(101, 111))


def original_switch():
    content = subprocess.check_output(["git", "show", ORIGINAL + ":student.py"], cwd=ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "original.py"
        path.write_bytes(content)
        spec = importlib.util.spec_from_file_location("original", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.Switch


def measure(cls, events):
    sw = None

    def send(event):
        nonlocal sw
        if event["type"] == "reset":
            sw = cls()
            return []
        return sw.step(event)

    start = time.perf_counter()
    metrics = simulate(send, events, "custom")
    elapsed = time.perf_counter() - start
    return dict(score=score(metrics)[1], secs=elapsed, **metrics)


def main():
    versions = [("original", original_switch()), ("optimized", Switch)]
    rows = []
    for group in range(1, 9):
        for i, seed in enumerate(DEFAULT_SEEDS + RETEST):
            events = scenario(group, seed)
            for name, cls in (versions if i % 2 == 0 else reversed(versions)):
                rows.append(dict(group=group, seed=seed, version=name, **measure(cls, events)))

    path = ROOT / "results" / "data" / "comparison.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for seeds in (DEFAULT_SEEDS, RETEST):
        for name, _ in versions:
            subset = [r for r in rows if r["version"] == name and r["seed"] in seeds]
            total = sum(r["score"] for r in subset) / len(seeds)
            elapsed = sum(r["secs"] for r in subset)
            print(f"{seeds} {name:9} 合计 {total:.5f}/30，耗时 {elapsed:.3f} 秒")


if __name__ == "__main__":
    main()
