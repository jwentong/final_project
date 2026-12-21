import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from channel import Channel
from simulator import scenario, simulate


def calc_p(m):
    R = m["rate"]
    L = m["latency"]
    C = m["cost"]
    J = m["fairness"]
    if R <= 0 or C is None:
        return 0.0
    return 0.40 * R + 0.25 * (1 - L) + R * (
        0.20 * min(1, 4 / C) + 0.15 * J
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--groups", type=int, nargs="+", default=[1])
    parser.add_argument("--seeds", type=int, nargs="+", default=[42])
    parser.add_argument(
        "--modes",
        nargs="+",
        default=["static", "random", "round_robin", "least_load", "custom"],
    )
    args = parser.parse_args()

    runs = []
    for group in args.groups:
        for seed in args.seeds:
            events = scenario(group, seed)
            for mode in args.modes:
                ch = Channel()
                try:
                    metrics = simulate(ch, events, mode)
                    p = calc_p(metrics)
                    row = {
                        "group": group,
                        "seed": seed,
                        "mode": mode,
                        "metrics": metrics,
                        "P": p,
                    }
                    runs.append(row)
                    print(
                        f"G{group} seed={seed} {mode:11s} "
                        f"R={metrics['rate']:.3f} "
                        f"L={metrics['latency']:.3f} "
                        f"C={metrics['cost']} "
                        f"J={metrics['fairness']:.3f} "
                        f"P={p:.3f}"
                    )
                except Exception as exc:
                    row = {
                        "group": group,
                        "seed": seed,
                        "mode": mode,
                        "error": repr(exc),
                    }
                    runs.append(row)
                    print(f"G{group} seed={seed} {mode:11s} ERROR: {exc}")
                finally:
                    ch.close()

    out = ROOT / "results" / "raw_metrics.json"
    out.write_text(
        json.dumps(runs, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"已写入 {out}")


if __name__ == "__main__":
    main()