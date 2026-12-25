"""Public-generator comparison and documented custom parameter sensitivity."""
import argparse
import csv
from pathlib import Path
from evaluate import run, write_json
from simulator import scenario

parser=argparse.ArgumentParser()
parser.add_argument('--split',choices=['development','validation'],default='development')
args=parser.parse_args()
seeds=[42,43,44] if args.split=='development' else [101,202,303]
variants=[(m,m,{}) for m in ['static','random','round_robin','least_load','custom']]
if args.split=='development':
    variants += [(f'fair_{f}','custom',{'FAIR_WEIGHT':f}) for f in [.10,.20]]
rows=[]
for group in range(1,9):
    for seed in seeds:
        events=scenario(group,seed)
        for label,mode,overrides in variants:
            m,_=run(events,mode,overrides)
            rows.append(dict(group=group,seed=seed,strategy=label,**m))
    block=[r for r in rows if r['group']==group]
    labels=list(dict.fromkeys(r['strategy'] for r in block))
    print(group, {label:round(sum(r['P'] for r in block if r['strategy']==label)/len(seeds),4)
                  for label in labels},flush=True)
out=Path(__file__).resolve().parent
write_json(out/f'{args.split}.json',dict(seeds=seeds,rows=rows,
    note='Public scenario generator; these are NOT teacher private hidden tests.'))
with (out/f'{args.split}.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
labels=list(dict.fromkeys(r['strategy'] for r in rows))
print('mean P', {label:round(sum(r['P'] for r in rows if r['strategy']==label)/(8*len(seeds)),5)
                 for label in labels})
