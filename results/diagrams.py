"""从 paths.json 中已经核对的事件和动作绘制两条时序，并生成系统架构图。"""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parent
fonts = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = next(n for n in ["Microsoft YaHei", "SimHei", "PingFang SC",
    "Noto Sans CJK SC","Source Han Sans SC"] if n in fonts)
ink, green, orange = "#183952", "#006f67", "#ac4518"


def canvas(h):
    fig=plt.figure(figsize=(9,h))
    ax=fig.add_axes((0,0,1,1))
    ax.set(xlim=(0,9),ylim=(0,h))
    ax.axis("off")
    return fig,ax


def box(x,y,w,h,text,bg=ink,color="white"):
    ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,facecolor=bg))
    ax.text(x,y,text,ha="center",va="center",color=color,fontsize=14)


def arrow(x,z,y,text,color=green,style="-"):
    ax.annotate("", xy=(z,y), xytext=(x,y),arrowprops=dict(
        arrowstyle="-|>",lw=1.6,color=color,linestyle=style,mutation_scale=15))
    ax.text((x+z)/2,y+.03,text,color=color,fontsize=12.7,ha="center",va="bottom",
            bbox=dict(facecolor="white",edgecolor="none",pad=.25))


fig,ax=canvas(3.0)
box(.9,1.99,1.75,1.45,"请求方\n本地操作台")
box(4.5,2.64,2.38,.49,"AgentSwitch")
box(4.5,1.76,2.38,1.18,"能力索引与注册表\n等待队列与截止堆\n活动绑定与成功集","#e5eef3",ink)
box(8.11,1.99,1.72,1.45,"模拟节点\nA  /  B",green)
arrow(1.78,3.31,2.22,"请求、取消")
arrow(3.31,1.78,1.48,"动作、快照")
arrow(7.25,5.69,2.22,"注册、回执")
arrow(5.69,7.25,1.48,"派发")
box(4.5,.48,8.95,.7,"仿真器维护时钟与事件顺序，独立检查并发位、依赖和费用","#e7f3ef",green)
fig.savefig(root/"architecture.png",dpi=230)
plt.close(fig)

paths=json.loads((root/"paths.json").read_text(encoding="utf8"))
for name,events in paths.items():
    calls=[]
    for record in events:
        e=record["event"]
        t,k=e["time"],e["type"]
        if k=="register":
            calls.append((t,e["agent"]["id"],"S","注册 math",ink))
        elif k=="discover":
            calls.append((t,"U","S","查询 math",ink))
        elif k=="request":
            calls.append((t,"U","S","请求 T1",ink))
        elif k=="offline":
            calls.append((t,e["id"],"S","下线",orange))
        else:
            valid=bool(record["actions"])
            calls.append((t,e["agent"],"S","有效回执" if valid else "旧回执，忽略",green if valid else orange))
        for op,task,*args in record["actions"]:
            if op=="found":
                calls.append((t,"S","U","发现 "+"、".join(task),ink))
            elif op=="start":
                calls.append((t,"S",args[0],"派发 "+task,green))
            elif op=="result":
                calls.append((t,"S","U","交付 "+task,green))
    h=.365*len(calls)+.81
    fig,ax=canvas(h)
    xs=dict(U=1.52,S=3.76,A=6,B=8.24)
    for key,label in zip(xs,["请求方","交换机","节点 A","节点 B"]):
        x=xs[key]
        ax.plot([x,x],[.02,h-.48],color="#95adb9",ls="--",lw=1)
        box(x,h-.27,1.44,.43,label,ink if key in ("U","S") else green)
    for i,(t,a,b,label,color) in enumerate(calls):
        y=h-.98-i*.365
        ax.text(.08,y+.08,f"{t} s",fontsize=12,ha="left",va="center",color=ink)
        arrow(xs[a],xs[b],y,label,color,"--" if color==orange else "-")
    fig.savefig(root/(name+".png"),dpi=230)
    plt.close(fig)
