"""通过 P5 summary.csv 生成任务书要求的四张图，输出 PNG 和 SVG。
需 matplotlib；不改变任何实验数据。
"""
import argparse
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
POLICIES=("random","round_robin","least_load","custom")
NAMES=("随机","轮询","最小负载","Custom")
COLORS=("#687E9C","#D28B43","#537A5A","#087F82")
MARKERS=("o","s","^","D")
DASHES=((0,(1,2)),(0,(5,3)),(0,(3,2,1,2)),"solid")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=ROOT/"results"/"p5")
    args=p.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
    from matplotlib.ticker import PercentFormatter
    font_names={f.name for f in fm.fontManager.ttflist}
    choices=("Noto Sans CJK SC","Microsoft YaHei","SimHei","PingFang SC","Noto Sans CJK JP","Arial Unicode MS")
    font=next((n for n in choices if n in font_names),None)
    if font is None:
        raise RuntimeError("请安装可显示中文的字体（例如 Noto Sans CJK SC）后重试")
    plt.rcParams.update({"font.family":font,"font.size":11,"axes.unicode_minus":False,
                         "axes.edgecolor":"#B1BEC7","axes.labelcolor":"#344858","xtick.color":"#344858",
                         "ytick.color":"#344858","axes.spines.top":False,"axes.spines.right":False,
                         "svg.fonttype":"path","savefig.facecolor":"white","figure.facecolor":"white"})
    with (args.data/"summary.csv").open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    folder=args.data/"figures"
    folder.mkdir(exist_ok=True)
    def series(exp,policy):
        return sorted([r for r in rows if r["experiment"]==exp and r["policy"]==policy],key=lambda r:float(r["x"]))
    def style(ax):
        ax.grid(axis="y",color="#DBE3E8",alpha=.75,linewidth=.8)
        ax.set_axisbelow(True)
        ax.tick_params(axis="both",length=3,pad=5)
    def plot(ax,exp,value,prefix):
        for policy,name,color,marker,dash in zip(POLICIES,NAMES,COLORS,MARKERS,DASHES):
            rs=series(exp,policy)
            x=[float(r["x"]) for r in rs]
            y=[float(r[value]) if r[value] else float("nan") for r in rs]
            low=[float(r[prefix+"_seed_min"]) if r[prefix+"_seed_min"] else float("nan") for r in rs]
            high=[float(r[prefix+"_seed_max"]) if r[prefix+"_seed_max"] else float("nan") for r in rs]
            ax.fill_between(x,low,high,color=color,alpha=.055,zorder=1)
            ax.plot(x,y,label=name,color=color,marker=marker,ls=dash,
                    linewidth=2.5 if policy=="custom" else 1.8,markersize=5,
                    markerfacecolor=color if policy=="custom" else "white",markeredgewidth=1.25,zorder=3)
        style(ax)
    def heading(fig,title,subtitle):
        fig.text(.08,.94,title,fontsize=19,weight="bold",color="#173B50",ha="left")
        fig.text(.08,.885,subtitle,fontsize=10.2,color="#536B7A",ha="left")
    def legend(fig,ax):
        handles,labels=ax.get_legend_handles_labels()
        fig.legend(handles,labels,ncol=4,loc="upper left",bbox_to_anchor=(.08,.86),frameon=False,fontsize=10,columnspacing=1.8,handlelength=2.2)
    def footer(fig,txt):
        fig.text(.08,.035,txt,fontsize=9.1,color="#536B7A",ha="left")
    def save(fig,name):
        for ext in ("png","svg"):
            fig.savefig(folder/f"{name}.{ext}",dpi=240)
        plt.close(fig)
    def percent(ax):
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=100,decimals=0))

    fig,ax=plt.subplots(figsize=(9,5.5))
    fig.subplots_adjust(left=.12,right=.95,bottom=.17,top=.76)
    heading(fig,"图 1  到达率与按时完成率","18 个节点 · 无故障 · 每条件 5 种子 / 2,400 个请求")
    plot(ax,"E1","completion_pct","completion_pct")
    ax.set_xticks([.5,1,2,4,8])
    ax.set_xlabel("标称到达率（请求/秒）")
    ax.set_ylabel("按时完成率（%）")
    min_seed=min(float(r["completion_pct_seed_min"]) for r in rows if r["experiment"]=="E1")
    ax.set_ylim(max(0,int(min_seed)-1),100.6);percent(ax)
    legend(fig,ax)
    footer(fig,"注：纵轴局部放大；阴影为种子最小–最大值（非置信区间），重合曲线表示结果相同。")
    save(fig,"fig1_arrival_completion")

    fig,(ax,bx)=plt.subplots(1,2,figsize=(11,5.5))
    fig.subplots_adjust(left=.1,right=.96,bottom=.17,top=.72,wspace=.33)
    heading(fig,"图 2  节点数量与实际平均服务时延","4 请求/秒 · 无故障 · 只增加等比例配置节点")
    plot(ax,"E2","mean_success_latency_s","latency_s")
    ax.set_title("A  成功任务实际时延",loc="left",fontsize=12,weight="bold",color="#173B50",pad=10)
    ax.set_ylabel("请求到交付的平均时延（秒）");ax.set_xlabel("节点数量（个）");ax.set_ylim(bottom=0)
    plot(bx,"E2","completion_pct","completion_pct")
    bx.set_title("B  按时完成率",loc="left",fontsize=12,weight="bold",color="#173B50",pad=10)
    bx.set_ylabel("按时完成率（%）");bx.set_xlabel("节点数量（个）")
    min_seed=min(float(r["completion_pct_seed_min"]) for r in rows if r["experiment"]=="E2")
    bx.set_ylim(max(0,int(min_seed)-1),100.7);percent(bx)
    for a in (ax,bx):a.set_xticks([9,18,27,36,45])
    legend(fig,ax)
    footer(fig,"注：时延仅统计成功任务（含排队）；右图纵轴局部放大。阴影为种子最小–最大值。")
    save(fig,"fig2_nodes_latency")

    fig,ax=plt.subplots(figsize=(9,5.5))
    fig.subplots_adjust(left=.12,right=.95,bottom=.17,top=.76)
    heading(fig,"图 3  故障比例与按时完成率","4 请求/秒 · 18 个初始节点 · t = 41 秒同时下线，之后不恢复")
    plot(ax,"E3","completion_pct","completion_pct")
    xs=[100*n/18 for n in (0,3,6,9,12,15)]
    ax.set_xticks(xs,labels=[f"{x:.1f}" for x in xs]);ax.set_xlabel("初始节点故障比例（%）")
    ax.set_ylabel("按时完成率（%）");ax.set_ylim(0,105);percent(ax)
    legend(fig,ax)
    footer(fig,"注：每类能力池等比例下线；阴影为五个种子的最小–最大值（非置信区间）。")
    save(fig,"fig3_fault_completion")

    fig,ax=plt.subplots(figsize=(9,5.5))
    fig.subplots_adjust(left=.12,right=.95,bottom=.17,top=.80)
    heading(fig,"图 4  各策略的单位成功任务成本","基准业务：18 节点 · 4 请求/秒 · 无故障；四种策略完成率均为 100%")
    for i,(policy,name,color) in enumerate(zip(POLICIES,NAMES,COLORS)):
        r=series("E4",policy)[0]
        if not r["unit_success_cost"]:
            ax.text(i,.1,"N/A",ha="center")
            continue
        v=float(r["unit_success_cost"]);lo=float(r["unit_cost_seed_min"]);hi=float(r["unit_cost_seed_max"])
        ax.bar(i,v,color=color,width=.62,alpha=.86,zorder=3)
        ax.errorbar(i,v,yerr=[[max(0,v-lo)],[max(0,hi-v)]],color="#304252",capsize=4,linewidth=1.2,zorder=4)
        ax.text(i,max(v,hi)+.12,f"{v:.2f}",ha="center",va="bottom",fontsize=13,weight="bold",color="#173B50")
    ax.set_xticks(range(4),NAMES);ax.set_ylabel("总派发费用 / 成功任务（费用单位/任务）")
    ax.set_ylim(0,max(float(r["unit_cost_seed_max"]) for r in rows if r["experiment"]=="E4")+1)
    style(ax)
    footer(fig,"注：所有 start 均计费；无成功任务时标 N/A。误差线为种子最小–最大值。")
    save(fig,"fig4_unit_cost")

    print("Font:",font)
    print("Generated four PNG and four SVG figures:",folder)
if __name__=="__main__":
    main()
