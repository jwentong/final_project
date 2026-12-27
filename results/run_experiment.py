import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from channel import Channel
from public_cases import agent, event, register, request, task
from simulator import scenario, simulate


MODES = ("random", "round_robin", "least_load", "custom")


def write_svg(path, title, xs, ys, xlabel, ylabel):
    width, height, left, bottom = 900, 520, 90, 70
    plot_w, plot_h = width-left-40, height-bottom-40
    if xs:
        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)
        if x_max == x_min:
            x_max = x_min + 1
        if y_max == y_min:
            y_max = y_min + 1
    else:
        x_min=x_max=y_min=y_max=0
    def px(x):
        return left + (x-x_min)/(x_max-x_min)*plot_w
    def py(y):
        return height-bottom-(y-y_min)/(y_max-y_min)*plot_h
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"><rect width="100%" height="100%" fill="#f7f4ec"/><text x="{width/2}" y="28" text-anchor="middle" font-family="sans-serif" font-size="18">{title}</text>']
    parts.append(f'<line x1="{left}" y1="{height-bottom}" x2="{width-40}" y2="{height-bottom}" stroke="#4a4a4a"/><line x1="{left}" y1="{height-bottom}" x2="{left}" y2="40" stroke="#4a4a4a"/>')
    points=" ".join(f"{px(x):.1f},{py(y):.1f}" for x,y in zip(xs,ys))
    parts.append(f'<polyline points="{points}" fill="none" stroke="#007a78" stroke-width="3"/>')
    for x,y in zip(xs,ys):
        parts.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="4" fill="#a63d40"/>')
    parts.append(f'<text x="{width/2}" y="{height-12}" text-anchor="middle" font-family="sans-serif" font-size="14">{xlabel}</text>')
    parts.append(f'<text x="18" y="{height/2}" text-anchor="middle" font-family="sans-serif" font-size="14" transform="rotate(-90 18 {height/2})">{ylabel}</text></svg>')
    Path(path).write_text("".join(parts), encoding="utf-8")


def run_group(group, seed, size):
    rows=[]
    for mode in MODES:
        channel=Channel()
        try:
            metrics=simulate(channel, scenario(group,seed,size), mode, False)
            rows.append({"group":group,"seed":seed,"size":size,"mode":mode,**metrics})
        finally:
            channel.close()
    return rows


if __name__ == "__main__":
    size=int(sys.argv[1]) if len(sys.argv)>1 else 100
    seed=int(sys.argv[2]) if len(sys.argv)>2 else 42
    all_rows=[]
    for group in range(1,9):
        all_rows.extend(run_group(group,seed,size))

    results_dir=Path(__file__).resolve().parent
    csv_path=results_dir/"raw_metrics.csv"
    fields=["group","seed","size","mode","rate","latency","cost","fairness","blocked","throughput","utilization"]
    with csv_path.open("w",newline="",encoding="utf-8") as file:
        writer=csv.DictWriter(file,fieldnames=fields)
        writer.writeheader(); writer.writerows(all_rows)

    for mode in MODES:
        subset=[r for r in all_rows if r["mode"]==mode]
        write_svg(results_dir/f"arrival_completion_{mode}.svg",f"到达规模与按时完成率 - {mode}",[r["size"] for r in subset],[r["rate"] for r in subset],"请求规模","按时完成率")
        write_svg(results_dir/f"nodes_latency_{mode}.svg",f"节点规模与平均归一化时延 - {mode}",[r["group"] for r in subset],[r["latency"] for r in subset],"场景类别","归一化时延")
        write_svg(results_dir/f"failure_completion_{mode}.svg",f"故障场景与完成率 - {mode}",[r["group"] for r in subset],[r["rate"] for r in subset],"场景类别","按时完成率")
        costs=[r["cost"] if r["cost"] is not None else 0 for r in subset]
        write_svg(results_dir/f"cost_{mode}.svg",f"单位成功成本 - {mode}",[r["group"] for r in subset],costs,"场景类别","单位成功成本")
    print(f"已保存 {csv_path}")
