"""Four controlled experiments. No changes to teacher simulator.py.
Run: python results/run_experiments.py
Optional analysis dependency: matplotlib; core/console/tests use stdlib only.
"""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import random
import statistics
from evaluate import run,write_json,fingerprint
from public_cases import agent,register,request,task,event

OUT=Path(__file__).resolve().parent
MODES=['static','random','round_robin','least_load','custom']
COLORS=['#8a95a4','#b77728','#779344','#8b62b1','#245edb']


def workload(seed, count, node_count=12, arrival_rate=2.5):
    # Separate streams keep the exact task population fixed when node count changes.
    nr,tr=random.Random(seed+10000),random.Random(seed)
    skills=['math','code','text']
    nodes=[agent(f'A{i:02}',[skills[i%3]],nr.randint(1,3),nr.randint(2,9),nr.randint(1,9))
           for i in range(node_count)]
    now=0.0
    jobs=[]
    for i in range(count):
        now+=tr.expovariate(1)/arrival_rate
        skill=tr.choice(skills)
        window=tr.randint(20,45)
        jobs.append(request(task(f'E{i}',skill,now+window),now))
    return [register(a) for a in nodes]+jobs


def inputs(family,value,seed,count):
    if family=='arrival':
        events=workload(seed,count,12,float(value))
    elif family=='nodes':
        events=workload(seed,count,int(value),2.5)
    elif family in ('failure','cost'):
        events=workload(seed,count,20,3.5)
        ratio=float(value) if family=='failure' else .25
        requests=[e for e in events if e['type']=='request']
        fault_time=.35*requests[-1]['time']
        names=[e['agent']['id'] for e in events if e['type']=='register']
        random.Random(seed+20000).shuffle(names)
        for name in names[:int(len(names)*ratio)]:
            events.append(event('offline',fault_time,id=name))
    else:
        raise ValueError(family)
    return events


def aggregate(rows):
    groups=defaultdict(list)
    for row in rows:
        groups[(row['experiment'],row['x'],row['strategy'])].append(row)
    result=[]
    for (family,x,mode),block in groups.items():
        row=dict(experiment=family,x=x,strategy=mode,runs=len(block))
        for key in ['rate','latency','cost','fairness','mean_success_latency','P','dispatch_cost','successes']:
            values=[r[key] for r in block if r[key] is not None]
            row[key]=statistics.mean(values) if values else None
            row[key+'_sd']=statistics.stdev(values) if len(values)>1 else 0
        row['pooled_unit_cost']=sum(r['dispatch_cost'] for r in block)/max(1,sum(r['successes'] for r in block))
        result.append(row)
    return result


def charts(rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,
                        'axes.spines.right':False,'figure.facecolor':'white'})
    def lines(ax,family,key,factor=1):
        for mode,color in zip(MODES,COLORS):
            block=sorted((r for r in rows if r['experiment']==family and r['strategy']==mode),key=lambda r:r['x'])
            ax.errorbar([r['x']*100 if family=='failure' else r['x'] for r in block],
                        [r[key]*factor if r[key] is not None else float('nan') for r in block],
                        yerr=[r[key+'_sd']*factor for r in block],label=mode,color=color,
                        marker=['s','^','D','v','o'][MODES.index(mode)],markersize=4,capsize=3,linewidth=2.5 if mode=='custom' else 1.4)
        ax.grid(alpha=.18)
    def save(fig,name):
        fig.savefig(OUT/'figures'/f'{name}.png',dpi=220,bbox_inches='tight')
        fig.savefig(OUT/'figures'/f'{name}.svg',bbox_inches='tight')
        plt.close(fig)
    (OUT/'figures').mkdir(exist_ok=True)
    fig,ax=plt.subplots(figsize=(8,4.3),layout='constrained')
    lines(ax,'arrival','rate',100)
    ax.set(xlabel='Arrival rate (requests/s)',ylabel='On-time completion rate (%)',ylim=(0,104))
    ax.set_xticks([.5,1,2,4,8])
    ax.legend(ncol=3,loc='lower left',frameon=False)
    save(fig,'01_arrival_rate')
    fig,axes=plt.subplots(1,2,figsize=(8,4.2),layout='constrained')
    lines(axes[0],'nodes','mean_success_latency')
    lines(axes[1],'nodes','rate',100)
    axes[0].set(xlabel='Number of nodes',ylabel='Mean successful service latency (s)')
    axes[1].set(xlabel='Number of nodes',ylabel='On-time completion rate (%)',ylim=(0,104))
    axes[0].set_xticks([4,8,12,20,32])
    axes[1].set_xticks([4,8,12,20,32])
    axes[0].legend(fontsize=10,frameon=False)
    save(fig,'02_node_count')
    fig,ax=plt.subplots(figsize=(8,4.3),layout='constrained')
    lines(ax,'failure','rate',100)
    ax.set(xlabel='Offline-node proportion (%)',ylabel='On-time completion rate (%)',ylim=(0,104))
    ax.set_xticks([0,25,50,75])
    ax.legend(ncol=3,frameon=False,loc='lower left')
    save(fig,'03_failure_ratio')
    fig,ax=plt.subplots(figsize=(8,4.3),layout='constrained')
    data=[next(r for r in rows if r['experiment']=='cost' and r['strategy']==m) for m in MODES]
    bars=ax.bar(MODES,[r['cost'] or 0 for r in data],color=COLORS,
                yerr=[r['cost_sd'] for r in data],capsize=4,width=.65)
    for bar,row in zip(bars,data):
        label=f"{row['cost']:.2f}" if row['cost'] is not None else 'N/A'
        ax.annotate(label,(bar.get_x()+bar.get_width()/2,bar.get_height()+row['cost_sd']),xytext=(0,6),
                    textcoords='offset points',ha='center')
    ax.set(xlabel='Scheduling strategy',ylabel='Cost per on-time success (cost units)')
    ax.set_ylim(0,max(r['cost']+r['cost_sd'] for r in data)*1.25)
    ax.grid(axis='y',alpha=.18)
    save(fig,'04_cost_per_success')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seeds',nargs='+',type=int,default=[42,43,44])
    parser.add_argument('--requests',type=int,default=360)
    args=parser.parse_args()
    rows=[]
    points=dict(arrival=[.5,1,2,4,8],nodes=[4,8,12,20,32],failure=[0,.25,.5,.75],cost=[0])
    for family,values in points.items():
        for value in values:
            for seed in args.seeds:
                events=inputs(family,value,seed,args.requests)
                key=f'{family}_{value}_{seed}'
                write_json(OUT/'inputs'/f'{key}.json',events)
                for mode in MODES:
                    m,runner=run(events,mode)
                    write_json(OUT/'success_latencies'/f'{key}_{mode}.json',runner.delays)
                    rows.append(dict(experiment=family,x=value,seed=seed,strategy=mode,
                                     input_sha256=fingerprint(events),**m))
            print(f'{family} {value} finished',flush=True)
    summary=aggregate(rows)
    write_json(OUT/'experiments.json',dict(parameters=vars(args),points=points,
        student_sha256=hashlib.sha256((OUT.parent/'student.py').read_bytes()).hexdigest(),
        errorbars='sample standard deviation across seeds; descriptive only',rows=rows,summary=summary))
    for name,data in [('raw.csv',rows),('summary.csv',summary)]:
        with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(data[0]));writer.writeheader();writer.writerows(data)
    charts(summary)
    print('Saved raw inputs, per-success latency, CSV/JSON and 4 PNG/SVG figures.')
