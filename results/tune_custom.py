"""Reproduce the development-only fairness grid. Never tune on validation seeds."""
from evaluate import run,write_json
from simulator import scenario
from pathlib import Path
weights=[.03,.1,.2,.4,.8,1.6,3.2,6.4]
rows=[]
for group in range(1,9):
    for seed in [42,43,44]:
        events=scenario(group,seed)
        for weight in weights:
            m,_=run(events,'custom',dict(FAIR_WEIGHT=weight,COST_WEIGHT=.20,PRESSURE_WEIGHT=.08))
            rows.append(dict(group=group,seed=seed,fair_weight=weight,**m))
    print('group',group,'complete',flush=True)
summary=[]
for weight in weights:
    block=[r for r in rows if r['fair_weight']==weight]
    summary.append(dict(fair_weight=weight,mean_P=sum(r['P'] for r in block)/len(block),runs=len(block)))
selected=max(summary,key=lambda r:r['mean_P'])['fair_weight']
write_json(Path(__file__).parent/'custom_tuning.json',dict(development_seeds=[42,43,44],
           selected_fair_weight=selected,summary=summary,rows=rows))
print(summary)
