"""Make print-ready comparison charts and two timelines. Requires Pillow."""
import csv
import json
import math
import os
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
INK, MUTED, RULE = "#162D42", "#43586B", "#CEDAE2"
COLORS = ("#586477", "#B86518", "#2668AC", "#007566")
NAMES = ("随机", "轮询", "最小负载", "自定义")
MODES = ("random", "round_robin", "least_load", "custom")
with (HERE/"summary.csv").open(encoding="utf-8", newline="") as f:
    ROWS = list(csv.DictReader(f))


@lru_cache(None)
def font(size, weight=False):
    path = os.environ.get("CHART_BOLD" if weight else "CHART_FONT")
    path = path or ("C:/Windows/Fonts/msyhbd.ttc" if weight else "C:/Windows/Fonts/msyh.ttc")
    return ImageFont.truetype(path, size)


def canvas(w, h):
    global img, d
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)


def label(x, y, text, size=33, color=INK, weight=False, align="mm"):
    if img.height == 790:
        bounds = d.textbbox((x,y), str(text), font=font(size,weight), anchor=align)
        d.rectangle((bounds[0]-4,bounds[1]-3,bounds[2]+4,bounds[3]+3),fill="white")
    d.text((x, y), str(text), font=font(size, weight), fill=color, anchor=align)


def line(a, b, col=RULE, w=3, dash=0):
    if not dash:
        d.line([a, b], fill=col, width=w)
        return
    length = math.dist(a, b)
    def point(t):
        return tuple(v + (u-v)*t/length for v,u in zip(a,b))
    for t in range(0, int(length), dash + 11):
        d.line((point(t), point(min(t+dash, length))), fill=col, width=w)


def marker(x, y, j):
    color = COLORS[j]
    if j == 0:
        d.ellipse((x-16, y-16, x+16, y+16), fill="white", outline=color, width=6)
    if j == 1:
        d.rectangle((x-11, y-11, x+11, y+11), fill="white", outline=color, width=5)
    if j == 2:
        d.polygon(((x, y-12), (x-12, y+10), (x+12, y+10)), fill=color)
    if j == 3:
        d.polygon(((x,y-16),(x-16,y),(x,y+16),(x+16,y)),fill=color,outline="white",width=2)


def save(name):
    img.save(HERE/(name+".png"), dpi=(300, 300), optimize=True)


def trend(key, ytitle, xtitle, ticks, ymax, column="rate_pct"):
    canvas(1680, 780)
    rows = [r for r in ROWS if r["experiment"] == key]
    xs = sorted(set(int(r["x"]) for r in rows))
    values = {(r["mode"], int(r["x"])):float(r[column]) for r in rows}
    X = [350 + 302*i for i in range(5)]
    def Y(v):
        return 419 - (v - ticks[0]) / (ymax - ticks[0]) * 370
    label(8, 23, ytitle, 34, INK, True, "lm")
    for tick in ticks:
        y = Y(tick)
        line((241, y), (1655, y), RULE, 3)
        label(214, y, str(tick), 33, MUTED, False, "rm")
    for x in X:
        line((x, 50), (x, 419), "#E8EFF3", 2)
    for j,mode in enumerate(MODES):
        points = [(x,Y(values[mode,v])) for x,v in zip(X,xs)]
        for a,b in zip(points,points[1:]):
            line(a,b,COLORS[j], [5,6,5,9][j], [11, 32, 62, 0][j])
    for j, mode in enumerate(MODES):
        for x,v in zip(X,xs):
            marker(x, Y(values[mode,v]), j)
    label(8, 469, xtitle, 31, INK, True, "lm")
    for x,v in zip(X,xs):
        label(x, 469, v, 35, INK, True)
    line((2, 503), (1675, 503), MUTED, 3)
    for j,mode in enumerate(MODES):
        y = 540 + 65*j
        if j == 3:
            d.rectangle((2,y-30,1675,y+34),fill="#E6F4F0")
        line((10,y),(87,y),COLORS[j],6,[11,32,62,0][j])
        marker(49,y,j)
        label(108,y,NAMES[j],33,COLORS[j],True,"lm")
        for x,v in zip(X,xs):
            label(x,y,f"{values[mode,v]:.2f}",35,COLORS[3] if j==3 else INK,j==3)
    save(key)


def cost():
    canvas(1680, 692)
    rows = {r["mode"]:r for r in ROWS if r["experiment"] == "cost"}
    label(7,26,"单位成功成本（费用单位 / 项）",35,INK,True,"lm")
    label(1655,26,"第 20 秒下线 4 台，共 20 台",32,MUTED,False,"rm")
    for v in (0,2,4,6,8):
        y = 562 - v*60
        line((113,y),(1655,y),RULE,3)
        label(85,y,v,34,MUTED,False,"rm")
    for j,mode in enumerate(MODES):
        x = 311+j*387
        val = rows[mode]["cost_per_success"]
        if val:
            y = 562-float(val)*60
            d.rectangle((x-117,y,x+117,562),fill=COLORS[j])
            label(x,y-37,f"{float(val):.3f}",42,COLORS[j],True)
        else:
            label(x,486,"无可用数据",32)
        label(x,609,NAMES[j],36,INK,True)
        label(x,659,mode,31,MUTED)
    label(6,609,"策略",32,INK,True,"lm")
    save("cost")


def timelines():
    with (HERE.parent/"student_tests/evidence/trace.json").open(encoding="utf-8") as f:
        trace = json.load(f)
    assert trace["normal"][-1]["actions"] == [["result", "T1"]]
    assert trace["reroute"][5]["actions"] == []
    assert trace["reroute"][6]["actions"] == [["result", "T1"]]
    canvas(1680,790)
    line((834,12),(834,776),RULE,3)
    for shift,branch in [(0,"normal"),(848,"reroute")]:
        good = branch=="normal"
        label(shift+405,36,"正常接续" if good else "A 掉线后改派 B",40,INK,True)
        xs = [shift+112,shift+396,shift+680]
        for x,title in zip(xs,["交换机","节点 A","节点 B"]):
            label(x,115,title,34,INK,True)
            line((x,149),(x,661),"#9BAFBD",3,13)
        def arrow(i,j,y,message,col,old=False):
            a,b = xs[i],xs[j]
            sign = 1 if b>a else -1
            line((a,y),(b,y),col,5,17 if old else 0)
            d.polygon(((b,y),(b-sign*24,y-12),(b-sign*24,y+12)),fill=col)
            label((a+b)/2,y-35,message,31,col,True)
        arrow(0,1,227,"1 s  派发 T1",COLORS[2])
        if good:
            arrow(1,0,503,"5 s  返回结果",COLORS[3])
            label(shift+404,599,"交付 T1，释放 A",34,COLORS[3],True)
        else:
            arrow(1,0,316,"3 s  A 下线",COLORS[1])
            arrow(0,2,405,"3 s  改派 T1",COLORS[2])
            arrow(1,0,503,"5 s  旧回执",COLORS[1],True)
            label(shift+542,536,"忽略，仍由 B 执行",30,COLORS[1])
            arrow(2,0,634,"7 s  返回结果并交付",COLORS[3])
        label(shift+404,725,"1 次派发，费用 2" if good else "2 次派发，费用 2 + 5 = 7",37,INK,True)
    save("timing")


if __name__ == "__main__":
    trend("arrival","按时完成率（%）","到达率（项/秒）",[60,70,80,90,100],102)
    trend("nodes","成功任务平均时延（秒）","节点数（台）",[6,9,12,15,18],20,"mean_delay")
    trend("failure","按时完成率（%）","故障比例（%）",[20,40,60,80,100],103)
    cost()
    timelines()
