from pathlib import Path
import json, csv, gzip, collections, math
base=Path('results')
cases={j['case_id']:j for j in map(json.loads, gzip.open(base/'inputs.jsonl.gz','rt'))}
raw=collections.defaultdict(list)
for row in csv.DictReader(gzip.open(base/'tasks.csv.gz','rt')):
    raw[(row['case_id'],row['mode'])].append(row)
assert len(raw)==156
for (cid,mode),group in raw.items():
    ev=cases[cid]['events']
    cost={e['agent']['id']:e['agent']['cost'] for e in ev if e['type']=='register'}
    assert len({r['task'] for r in group})==len(group)==480
    for r in group:
        starts=r['path'].split('>') if r['path'] else []
        assert len(starts)==int(r['starts'])
        assert sum(cost[s.split('@')[1]] for s in starts)==int(r['cost'])
        if r['terminal']=='result':
            assert int(r['arrival'])<=int(r['end'])<int(r['deadline'])
            assert int(r['delay'])==int(r['end'])-int(r['arrival'])
        else:
            assert r['terminal']=='expire' and r['end']==r['deadline']
for file,count in [('summary',64),('runs',192)]:
    summary=list(csv.DictReader(open(base/(file+'.csv'),encoding='utf-8')))
    assert len(summary)==count
    for s in summary:
        mode=s['mode']
        exp=s['experiment']
        x=s['x']
        rate=x if exp=='arrival' else 6
        nodes=x if exp=='nodes' else 20
        pct=x if exp=='failure' else (20 if exp=='cost' else 0)
        keys=[(f's{seed}_r{rate}_n{nodes}_f{pct}',mode) for seed in ([42,73,101] if file=='summary' else [s['seed']])]
        g=[r for k in keys for r in raw[k]]
        win=[r for r in g if r['terminal']=='result']
        c=sum(int(r['cost']) for r in g)
        total=sum(int(r['delay']) for r in win)
        for k,v in dict(requests=len(g),success=len(win),rate_pct=100*len(win)/len(g),latency_sum=total,mean_delay=total/len(win),total_cost=c,cost_per_success=c/len(win),starts=sum(int(r['starts']) for r in g),retries=sum(max(0,int(r['starts'])-1) for r in g),expired=len(g)-len(win),rejected=0).items():
            assert math.isclose(float(s[k]),v,abs_tol=1e-10), (k,v,s[k])
print('independent audit OK 74880 tasks, 192 seed rows, 64 summary rows')
