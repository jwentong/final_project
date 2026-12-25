"""按组别聚合 metrics.csv，打印每种策略的分组指标与 P 分数。"""

import collections
import csv
from pathlib import Path


def main():
    path = Path(__file__).parent / "metrics.csv"
    modes = ("random", "round_robin", "least_load", "custom")
    fields = ("rate", "latency", "cost", "fairness", "p")
    data = collections.defaultdict(lambda: collections.defaultdict(list))
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key = (int(row["group"]), row["mode"])
            for field in fields:
                data[key][field].append(float(row[field]))

    for group in range(1, 9):
        print(f"group {group}")
        for mode in modes:
            values = data[(group, mode)]
            if not values:
                continue
            cells = [f"{field}={sum(values[field]) / len(values[field]):.3f}" for field in fields]
            print(f"  {mode:<12} " + "  ".join(cells))


if __name__ == "__main__":
    main()
