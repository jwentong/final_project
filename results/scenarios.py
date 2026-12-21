"""将教师公开场景逐个送入原始 worker 通道。使用自选种子，不预测隐藏分。"""
import csv
import json
from pathlib import Path
from statistics import mean
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from simulator import scenario, simulate
from channel import Channel


def main():
    channel = Channel()
    rows = []
    largest, slowest = 0, 0
    def send(e):
        nonlocal largest, slowest
        start = time.perf_counter()
        out = channel(e)
        slowest = max(slowest, time.perf_counter() - start)
        largest = max(largest, len((json.dumps(out) + "\n").encode()))
        return out
    try:
        for group in range(1, 9):
            rates = []
            for seed in range(42, 52):
                events = scenario(group, seed)
                stats = simulate(send, events, "custom")
                snap = channel({"type": "snapshot"})
                assert not snap["waiting"] and not snap["active"]
                assert stats["rate"] > 0
                rows.append(dict(group=group, seed=seed,
                                 requests=sum(e["type"] == "request" for e in events), **stats))
                rates.append(stats["rate"])
            print(f"G{group}  10 runs  mean rate={mean(rates):.4%}", flush=True)
    finally:
        channel.close()
    with (HERE / "scenarios.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Max response incl. IPC {slowest:.4f} s, max serialized actions {largest} bytes")


if __name__ == "__main__":
    main()
