"""Run after run.py. Requires Pillow and a Chinese font."""
from pathlib import Path
import csv, os, statistics
from PIL import Image, ImageDraw, ImageFont
from run import ROOT, MODES
font = os.environ.get('CJK_FONT','C:/Windows/Fonts/msyh.ttc')
colors = ['#65758B','#B45B13','#385DC4','#007565']
labels = ['随机','轮询','最小负载','自定义']
rows=list(csv.DictReader((ROOT/'raw.csv').open()))
summary=[]
for g,x,m in dict.fromkeys((r['group'],r['x'],r['mode']) for r in rows):
    subset=[r for r in rows if (r['group'],r['x'],r['mode'])==(g,x,m)]
    summary.append(dict(group=g,x=x,mode=m,**{k:statistics.mean(float(r[k]) for r in subset)
                    for k in ('rate','mean_s','cost','fairness','latency','retries')}))
with (ROOT/'means.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=summary[0])
    writer.writeheader()
    writer.writerows(summary)
for i,(g,k,title,xlabel,low,high,step) in enumerate([
    ('rate','rate','按时完成率（%）','到达率（请求 / 秒）',80,100,5),
    ('nodes','mean_s','成功任务平均时延（秒）','节点数量（个）',0,12,3),
    ('fault','rate','任务完成率（%）','离线节点比例（%）',80,100,5),
    ('H','cost','单位成功成本（仿真单位）','H8 混合业务 · 每次 600 个请求',0,6,2)
],1):
    data=[r for r in summary if r['group']==g and (g!='H' or r['x']=='8')]
    img=Image.new('RGB',(1500,650),'white')
    d=ImageDraw.Draw(img)
    def text(x,y,s,size=34,c='#172E47',anchor='mm'):
        d.text((x,y),str(s),font=ImageFont.truetype(font,size),fill=c,anchor=anchor)
    def Y(v):
        assert low<=v<=high
        return 510-390*(v-low)/(high-low)
    text(30,45,title,36,anchor='lm')
    text(780,619,xlabel)
    for v in range(low,high+1,step):
        y=Y(v)
        d.line((137,y,1440,y),fill='#CCD6E0',width=2)
        text(108,y,v,31,anchor='rm')
    for j,m in enumerate(MODES):
        c=colors[j]
        group=[r for r in data if r['mode']==m]
        if g=='H':
            x=300+j*330
            value=group[0][k]
            d.rectangle((x-85,Y(value),x+85,510),fill=c)
            text(x,Y(value)-29,f'{value:.3f}',35,c)
            text(x,548,labels[j])
            continue
        xs=[float(r['x']) for r in group]
        points=[]
        for value,r in zip(xs,group):
            x=158+1250*(value-xs[0])/(xs[-1]-xs[0])
            if not j: text(x,551,f'{value:g}',32)
            points.append((x,Y(r[k]*(100 if k=='rate' else 1))))
        d.line(points,fill=c,width=7,joint='curve')
        x=610+j*220
        text(x+32,45,labels[j],32,c,'lm')
        for x,y in points+[(x,45)]:
            b=(x-13,y-13,x+13,y+13)
            if j==0: d.rectangle(b,fill=c)
            elif j==1: d.polygon([(x,y-15),(x-15,y+12),(x+15,y+12)],fill=c)
            elif j==2: d.polygon([(x,y-15),(x-15,y),(x,y+15),(x+15,y)],fill=c)
            else: d.ellipse(b,fill='white',outline=c,width=7)
    img.save(ROOT/f'figure{i}.png')
