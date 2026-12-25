"""用教师原版 Channel/worker 验证真实 JSON 协议；Linux 可额外限制 1 CPU/192 MiB。"""
import argparse
import os
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from channel import Channel
from simulator import scenario, simulate
from p3_policy_study import score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux-limits", action="store_true",
                        help="仅 Linux：设置地址空间上限与单 CPU 亲和性（非 Docker 环境）")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.linux_limits:
        if not sys.platform.startswith("linux"):
            parser.error("--linux-limits 仅适用于 Linux")
        import resource
        cpu = min(os.sched_getaffinity(0))
        os.sched_setaffinity(0, {cpu})
        limit = 192 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        print(f"local limit: CPUs={len(os.sched_getaffinity(0))}, RLIMIT_AS={limit} bytes")
        print("原版 Channel 强制单次响应 4 秒 / 64 KiB；本地约束不是教师 Docker 容器。")
    else:
        print("local default limits; original Channel 4s / 64 KiB guard")

    for group, size, seed in ((2, 2000, 404), (8, 600, 606)):
        ch = Channel()
        t0 = perf_counter()
        max_call = 0.0
        def send(event):
            nonlocal max_call
            start = perf_counter()
            actions = ch(event)
            max_call = max(max_call, perf_counter()-start)
            return actions
        try:
            m = simulate(send, scenario(group, seed, size), "custom")
        finally:
            ch.close()
        print(f"H{group}, size={size}, seed={seed}: {m}")
        print(f"formula score={score(m)[1]:.6f}/3.75, elapsed={perf_counter()-t0:.4f}s, "
              f"max round-trip={max_call*1000:.3f}ms, worker exit={ch.p.returncode}")
        if ch.p.returncode != 0:
            raise RuntimeError("worker exit nonzero")
    if args.linux_limits:
        print(f"child max RSS={resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss} KiB")


if __name__ == "__main__":
    main()
