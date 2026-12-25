"""A reproducible input on which fairness intentionally increases one latency."""
from evaluate import write_json
from pathlib import Path
from student import Switch
from public_cases import agent,event,register,request,task

s=Switch(); trace=[]
def send(e):
    actions=s.step(dict(e,mode='custom'))
    trace.append(dict(event=e,actions=actions,snapshot=s.snapshot()))
    return actions
send(register(agent('A',delay=1,cost=4)))
send(register(agent('B',delay=4,cost=4)))
for i in range(10):
    send(request(task(f'prior_{i}',deadline=i+100,target='A'),i))
    send(event('done',i+1,id=f'prior_{i}',agent='A'))
actions=send(request(task('counterexample',deadline=110),10))
assert actions==[['start','counterexample','B']],actions
write_json(Path(__file__).parent/'algorithm_counterexample.json',dict(trace=trace,
    observation='A is idle and needs 1s; custom chooses historically idle B needing 4s. Fairness is not per-task latency optimal.'))
print('Counterexample verified: B chosen (4 s), idle A would take 1 s.')
