import argparse
import random
import sys
from baselines import choose
from channel import Channel
from public_cases import agent, register, request, task
from simulator import scenario, simulate


def preview(seed, trace):
    """演示无等待队列的基准策略，满载时直接拒绝。"""
    for mode in ("random", "round_robin", "least_load"):
        nodes = {}
        rng = random.Random(seed)
        cursor = 0

        def dispatch(event):
            nonlocal cursor
            kind = event["type"]
            if kind == "register":
                node = event["agent"]
                nodes[node["id"]] = dict(node, busy=0)
            elif kind == "request":
                task = event["task"]
                free = [n for n in nodes.values()
                        if task["skill"] in n["skills"] and n["busy"] < n["capacity"]]
                node = choose(free, mode, cursor, rng)
                if node is None:
                    return [["reject", task["id"]]]
                cursor += 1
                node["busy"] += 1
                return [["start", task["id"], node["id"]]]
            elif kind == "done":
                nodes[event["agent"]]["busy"] -= 1
                return [["result", event["id"]]]
            return []

        # 固定的单步任务均允许 20 秒，节点耗时最多 5 秒。
        events = [register(agent("A", delay=2, cost=6)), register(agent("B", delay=5, cost=2))]
        arrivals = [0, 5, 10, 15, 20, 25, 26, 26]
        events.extend(request(task(f"T{i}", deadline=t+20), t) for i,t in enumerate(arrivals))
        metrics = simulate(dispatch, events, mode, trace)
        print(f"{mode}: 按时完成率 {metrics['rate']:.1%}，单位成功成本 {metrics['cost']:.2f}")


parser = argparse.ArgumentParser()
parser.add_argument("--baseline", action="store_true", help="独立演示两节点、八请求，无需完成 student.py")
parser.add_argument("--group",type=int,choices=range(1,9),default=1)
parser.add_argument("--seed",type=int,default=42)
parser.add_argument("--size",type=int,default=100)
parser.add_argument("--trace",action="store_true")
args = parser.parse_args()
if args.baseline or len(sys.argv) == 1:
    print("基准演示：2 个节点，8 个请求。测试自己的实现请运行 python demo.py --group 1。")
    preview(args.seed, args.trace)
    raise SystemExit(0)
if args.size <= 0:
    parser.error("--size 必须为正整数")
for mode in ("random","round_robin","least_load","custom"):
    channel=Channel()
    try:
        print(mode,simulate(channel,scenario(args.group,args.seed,args.size),mode,args.trace))
    except ValueError as exc:
        raise SystemExit(f"{mode} 仿真中断：{exc}。请检查 student.py 的 step() 返回值。"
                         "初次体验请运行 python demo.py --baseline。") from exc
    finally:
        channel.close()
