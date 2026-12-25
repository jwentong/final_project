"""Capture exact task-book normal/failure timelines and phase-one snapshots."""
from pathlib import Path
from evaluate import write_json
from student import Switch
from public_cases import agent,register,request,task,event


def trace(events):
    switch=Switch()
    rows=[]
    for e in events:
        actions=switch.step(dict(e,mode='static'))
        rows.append(dict(event=e,actions=actions,snapshot=switch.snapshot()))
    return rows


if __name__=='__main__':
    base=[register(agent('A',delay=4,cost=6)),register(agent('B',delay=4,cost=2))]
    start=request(task('T1',deadline=10),1)
    normal=trace(base+[start,event('tick',3),event('done',5,id='T1',agent='A'),event('tick',7)])
    failure=trace(base+[start,event('offline',3,id='A'),event('done',5,id='T1',agent='A'),
                        event('done',7,id='T1',agent='B')])
    phase_one=trace(base+[event('discover',skill='math',target=None),
                         request(task('T1',target='A'),1),event('done',5,id='T1',agent='A')])
    assert normal[-2]['actions']==[['result','T1']]
    assert failure[-3]['actions']==[['start','T1','B']]
    assert failure[-2]['actions']==[]
    assert failure[-1]['actions']==[['result','T1']]
    write_json(Path(__file__).parent/'acceptance_traces.json',dict(normal=normal,failure=failure,
        phase_one=phase_one,normal_dispatch_cost=6,failure_dispatch_cost=8))
    print('Normal/failover and phase-one snapshots: PASS')
