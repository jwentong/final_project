"""Reproduce comparisons with the unmodified course simulator."""
from pathlib import Path
import csv, json, random, sys
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from simulator import scenario, simulate
from public_cases import agent, task, request, register, event
from student import Switch

MODES = ['random','round_robin','least_load','custom']


def run(events, mode):
    arrivals, elapsed, starts = {}, [], []
    def send(e):
        nonlocal switch
        if e['type'] == 'reset':
            switch = Switch()
            return []
        if e['type'] == 'request':
            arrivals[e['task']['id']] = e['time']
        actions = switch.step(e)
        for op, k, *args in actions:
            if op == 'result':
                elapsed.append(e['time'] - arrivals[k])
            if op == 'start':
                starts.append(k)
        return actions
    switch = None
    metrics = simulate(send, events, mode)
    assert abs(metrics['rate']*len(arrivals)-len(elapsed)) < 1e-6
    return dict(n=len(arrivals), success=len(elapsed), starts=len(starts),
                retries=len(starts)-len(set(starts)),
                mean_s=sum(elapsed)/len(elapsed) if elapsed else None, **metrics)


def experiments(seed):
    # Every prefix of four nodes spans the four capabilities.
    r = random.Random(seed)
    nodes = [agent(f'N{i:02}',[f's{i%4}'],2,r.randint(2,9),r.randint(1,10)) for i in range(32)]
    jobs = [(r.randrange(4),r.randint(12,35)) for _ in range(360)]
    def build(rate=5, count=16, pct=0):
        events = [register(a) for a in nodes[:count]]
        for i,(skill,ttl) in enumerate(jobs):
            t = i/rate
            events.append(request(task(f'J{i}',f's{skill}',t+ttl),t))
        for a in order[:round(count*pct/100)]:
            events.extend([event('offline',15,id=a['id']),register(a,55)])
        return events
    order = r.sample(nodes[:16],16)
    for x in [2,4,6,8,10]:
        yield 'rate',x,build(rate=x)
    for x in [8,12,16,24,32]:
        yield 'nodes',x,build(count=x)
    for x in [0,12.5,25,37.5,50]:
        yield 'fault',x,build(pct=x)
    for group in range(1,9):
        yield 'H',group,scenario(group,seed)
    # Local sensitivity check: burst, shorter budgets and staggered outages.
    events = build(rate=9)
    for e in events:
        if e['type']=='request':
            e['task']['deadline'] = e['time']+8
    for i,a in enumerate(order[:8]):
        t = 8+5*(i//4)
        events.extend([event('offline',t,id=a['id']),register(a,t+15)])
    yield 'stress',1,events


if __name__ == '__main__':
    rows = []
    for seed in [42,43,44]:
        for group,x,events in experiments(seed):
            for mode in MODES:
                rows.append(dict(group=group,x=x,seed=seed,mode=mode,**run(events,mode)))
    with (ROOT/'raw.csv').open('w',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows),'runs')
