"""独立从已保存的原始事件/动作日志重算全部任务与汇总指标。"""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
from itertools import groupby
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from results.p5_experiments import canonical, digest, validate_design, make_events, PARAMS, SEEDS, POLICIES, FROZEN_SHA


def same(x,y):
    if x is None:
        assert y=="", (x,y)
    elif isinstance(x,(int,float)):
        assert math.isclose(float(y),x,rel_tol=1e-12,abs_tol=1e-12),(x,y)
    else:
        assert x==y,(x,y)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=ROOT/"results"/"p5")
    out=parser.parse_args().data
    validate_design()
    assert hashlib.sha256((ROOT/"student.py").read_bytes()).hexdigest()==FROZEN_SHA
    meta=json.loads((out/"metadata.json").read_text(encoding="utf-8"))
    assert meta["core_sha256"] == FROZEN_SHA
    assert meta["simulator_sha256"] == hashlib.sha256((ROOT/"simulator.py").read_bytes()).hexdigest()
    with gzip.open(out/"input_events.jsonl.gz","rt",encoding="utf-8") as f:
        inputs={}
        for line in f:
            r=json.loads(line)
            assert digest(r["events"])==r["sha256"] and r["scenario_id"] not in inputs
            inputs[r["scenario_id"]]=r
    with (out/"runs.csv").open(encoding="utf-8-sig") as f:
        runs={r["run_id"]:r for r in csv.DictReader(f)}
    expected={}
    for exp,conditions in PARAMS.items():
        for condition,n,interval,fault,x in conditions:
            for seed in SEEDS:
                sid=f"{exp}/{condition}/{seed}"
                assert inputs[sid]["events"]==make_events(seed,n,interval,fault)
                for policy in POLICIES:
                    expected[sid+"/"+policy]=inputs[sid]
    assert set(runs)==set(expected) and len(inputs)==85
    checked=set();total_tasks=0;total_trace=0
    grouped=defaultdict(list)
    with gzip.open(out/"event_trace.jsonl.gz","rt",encoding="utf-8") as f,gzip.open(out/"task_results.csv.gz","rt",encoding="utf-8") as tf:
        task_groups=iter(groupby(csv.DictReader(tf),key=lambda r:r["run_id"]))
        for run,records in groupby(map(json.loads,f),key=lambda r:r["run_id"]):
            assert run not in checked
            info=runs[run];src=expected[run]
            assert info["input_sha256"]==src["sha256"]
            seen_external=[];requests={};terminal={};starts=defaultdict(int);fees=defaultdict(int);nodes={}
            for seq,rec in enumerate(records,1):
                assert rec["seq"]==seq
                e=dict(rec["event"])
                if seq==1:
                    assert e=={"type":"reset"} and rec["actions"]==[]
                    continue
                assert e.pop("mode")==info["policy"]
                kind=e["type"]
                if kind in ("register","request","offline"):
                    seen_external.append(e)
                if kind=="register":
                    a=e["agent"];nodes[a["id"]]=a
                if kind=="request":
                    t=e["task"];tid=t["id"];assert tid not in requests
                    requests[tid]=(t,e["time"])
                for op,tid,*args in rec["actions"]:
                    assert tid in requests and tid not in terminal
                    if op=="start":
                        starts[tid]+=1
                        fees[tid]+=nodes[args[0]]["cost"]
                    else:
                        assert op in ("result","expire","reject","cancelled")
                        t,at=requests[tid]
                        now=e["time"]
                        if op=="result":
                            assert kind=="done" and e["id"]==tid and now<t["deadline"]
                        terminal[tid]=(op,now)
            assert seen_external==src["events"]
            assert set(requests)==set(terminal)
            assert int(info["teacher_steps"])==seq
            total_trace+=seq
            task_run,task_records=next(task_groups)
            assert task_run==run
            task_rows={t["id"]:t for t in task_records}
            assert set(task_rows)==set(requests)
            n=len(requests);s=0;delay=0;cost=sum(fees.values());norm=0
            for tid,(t,at) in requests.items():
                op,now=terminal[tid]
                d=now-at if op=="result" else None
                if d is not None:
                    s+=1;delay+=d;norm+=d/(t["deadline"]-at)
                else:
                    norm+=1
                row=task_rows[tid]
                for field,value in (("skill",t["skill"]),("arrival_s",at),("deadline_s",t["deadline"]),("attempts",starts[tid]),
                                    ("total_cost",fees[tid]),("status",op),("terminal_s",now),("actual_latency_s",d)):
                    same(value,row[field])
            for field,value in (("submitted",n),("success",s),("total_cost",cost),("total_success_latency_s",delay),
                                ("expired",sum(op=="expire" for op,_ in terminal.values())),
                                ("rejected",sum(op=="reject" for op,_ in terminal.values())),
                                ("cancelled",sum(op=="cancelled" for op,_ in terminal.values())),
                                ("total_starts",sum(starts.values())),("rate",s/n),("latency",norm/n),
                                ("mean_success_latency_s",delay/s if s else None),("cost",cost/s if s else None)):
                same(value,info[field])
            key=(info["experiment"],info["condition"],info["policy"])
            grouped[key].append((n,s,delay,cost))
            total_tasks+=n;checked.add(run)
        assert next(task_groups,None) is None
    assert checked==set(expected)
    with (out/"summary.csv").open(encoding="utf-8-sig") as f:
        summary=list(csv.DictReader(f))
    assert len(summary)==len(grouped)==68
    for r in summary:
        key=(r["experiment"],r["condition"],r["policy"])
        totals=[sum(values) for values in zip(*grouped.pop(key))]
        n,s,delay,cost=totals
        for field,value in (("submitted",n),("success",s),("total_cost",cost),("total_success_latency_s",delay),
                            ("completion_pct",100*s/n),("mean_success_latency_s",delay/s if s else None),("unit_success_cost",cost/s if s else None)):
            same(value,r[field])
    assert not grouped
    print(f"Independent log verification PASS: {len(inputs)} input sets, {len(checked)} runs, {total_tasks} tasks, {total_trace} event records, {len(summary)} summary rows.")
    print("External event sequence, input SHA, actual task endpoints, latency, starts, cost and aggregate metrics cross-checked.")
if __name__=="__main__":
    main()
