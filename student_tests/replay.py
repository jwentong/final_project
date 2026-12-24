"""Record actual state transitions; run from repository root."""
from pathlib import Path
import sys, json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frontend.app import Lab
from public_cases import event,request,task,register,agent
from student import Switch

s=Switch()
for e in [register(agent('A')),register(agent('B')),event('discover',skill='math',target=None),
          request(task('T1',target='B')),event('done',2,id='T1',agent='B'),
          event('done',3,id='T1',agent='B')]:
    print(e,s.step(e),s.snapshot())
assert not s.active and len(s.success)==1
lab=Lab()
for cmd in ['demo']+['next']*5:
    state=lab.command(dict(cmd=cmd))
    print(state['t'],state['active'],state['waiting'],state['success'],state['cost'])
assert state['cost']==8 and state['success']==1 and not state['active']
assert sum(a[0]=='result' for _,actions in lab.log for a in actions)==1
print(json.dumps(lab.log))
# Counterexample: a cheap node is also the only feasible node for a later job.
for mode in ['custom','static']:
    s=Switch()
    for e in [register(agent('A',delay=6,cost=9)),register(agent('B',delay=3,cost=1)),
              request(task('loose',deadline=20)),request(task('urgent',deadline=5),1),
              event('done',3,id='loose',agent='B'),event('done',4,id='urgent',agent='B'),
              event('tick',5),event('done',6,id='loose',agent='A')]:
        print(mode,e['time'],s.step(dict(e,mode=mode)))
    assert len(s.success)==(1 if mode=='custom' else 2)
