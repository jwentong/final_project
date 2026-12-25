"""Original worker/Channel, one CPU and a 192 MiB address-space limit on Linux."""
import json
from pathlib import Path
import resource
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from channel import Channel
from simulator import simulate,scenario
from evaluate import performance,write_json

rows=[]
channel=Channel()
try:
    budget=192*1024*1024
    resource.prlimit(channel.p.pid,resource.RLIMIT_AS,(budget,budget))
    allowed=os_cpus=None
    try:
        import os
        allowed=os.sched_getaffinity(channel.p.pid)
        os.sched_setaffinity(channel.p.pid,{min(allowed)})
    except (AttributeError,OSError):
        pass
    maximum=0
    def send(e):
        global maximum
        start=time.perf_counter()
        reply=channel(e)
        maximum=max(maximum,time.perf_counter()-start)
        return reply
    for group in range(1,9):
        for seed in [101,202,303]:
            result=simulate(send,scenario(group,seed),'custom')
            snapshot=channel(dict(type='snapshot'))
            assert snapshot['active']=={} and snapshot['waiting']==[],snapshot
            rows.append(dict(group=group,seed=seed,P=performance(result),**result))
        print('verified group',group,flush=True)
    status=Path(f'/proc/{channel.p.pid}/status').read_text()
    fields={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in status.splitlines() if ':' in line}
    assert maximum<4
    receipt=dict(cpu_count=1 if allowed else None,address_space_limit_MiB=192,
                 peak_resident_memory=fields.get('VmHWM'),maximum_channel_response_seconds=maximum,
                 response_limit_bytes=65536,scenarios=len(rows),rows=rows,
                 note='Local public-generator validation, not teacher private assessment. Linux resource limits, not Docker.')
    write_json(Path(__file__).parent/'runtime_verification.json',receipt)
    print({k:v for k,v in receipt.items() if k!='rows'})
finally:
    channel.close()
