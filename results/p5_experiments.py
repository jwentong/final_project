"""P5 正式控制变量对照实验：只调用教师公开仿真接口。
python results/p5_experiments.py [--out results/p5]
Python 3.12 标准库即可生成全部数据；绘图另见 p5_plot.py。
"""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from public_cases import agent, event, register, request, task
from simulator import simulate
from student import Switch

SEEDS = (811, 822, 833, 844, 855)
POLICIES = ("random", "round_robin", "least_load", "custom")
SKILLS = ("math", "search", "code")
PROFILES = ((2, 3, 7), (2, 6, 4), (2, 9, 2))
N_TASKS = 480
BATCH = 8
FAULT_TIME = 41
FROZEN_SHA = "1150b31463475409ce611ee541d8d3c0b0a2003545798302a8e583d3e098a027"
PARAMS = {
    "E1": tuple((f"rate_{8/i:g}", 18, i, 0, 8/i) for i in (16,8,4,2,1)),
    "E2": tuple((f"nodes_{n}", n, 2, 0, n) for n in (9,18,27,36,45)),
    "E3": tuple((f"offline_{n}", 18, 2, n, 100*n/18) for n in (0,3,6,9,12,15)),
    "E4": (("reference",18,2,0,0),),
}
METRICS = ("rate","latency","cost","fairness","blocked","throughput","utilization")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def json_line(f, value):
    f.write(canonical(value) + "\n")


def gz_text(file):
    # 固定 gzip 时间戳；同名文件在不同输出目录可复现。
    return io.TextIOWrapper(gzip.GzipFile(filename=str(file), mode="wb", mtime=0), encoding="utf-8", newline="\n")


def make_events(seed, n_nodes, interval, n_offline):
    if n_nodes % 9 or n_offline % len(SKILLS) or n_offline > n_nodes:
        raise ValueError("节点/故障规模不符合分池控制设计")
    rng = random.Random(seed)
    # 固定业务任务，独立于节点或故障随机数。
    workload = [(rng.choice(SKILLS), rng.randint(12,36)) for _ in range(N_TASKS)]
    nodes = [agent(f"A{rep:02d}_{skill}_{profile}", [skill], cap, delay, cost)
             for rep in range(n_nodes//9) for skill in SKILLS
             for profile,(cap,delay,cost) in enumerate(PROFILES)]
    events = [register(a) for a in nodes]
    rng_fault = random.Random(seed+100000)
    offline = []
    for skill in SKILLS:
        pool = [a["id"] for a in nodes if a["skills"] == [skill]]
        rng_fault.shuffle(pool)
        offline.extend(pool[:n_offline//len(SKILLS)])
    events.extend(event("offline", FAULT_TIME, id=i) for i in offline)
    for i,(skill,window) in enumerate(workload):
        at = 1+(i//BATCH)*interval
        events.append(request(task(f"T{i:04d}",skill,at+window),at))
    # 稳定排序：同刻预先登记的 offline 在 request 前。
    events.sort(key=lambda e:e["time"])
    return events


def task_signature(events):
    return [(e["task"]["id"],e["task"]["skill"],e["task"]["deadline"]-e["time"])
            for e in events if e["type"]=="request"]


def validate_design():
    for seed in SEEDS:
        base = make_events(seed,18,2,0)
        sig = task_signature(base)
        previous = set()
        for name,conditions in PARAMS.items():
            for _,n,interval,fault,_ in conditions:
                events = make_events(seed,n,interval,fault)
                assert task_signature(events)==sig, "业务内容或允许时长变化"
                requests = [e for e in events if e["type"]=="request"]
                assert all(e["time"]==1+(i//BATCH)*interval for i,e in enumerate(requests))
                assert len([e for e in events if e["type"]=="register"])==n
                faults = {e["id"] for e in events if e["type"]=="offline"}
                assert len(faults)==fault
                if name=="E3":
                    assert previous.issubset(faults)
                    assert all(sum("_"+s+"_" in i for i in faults)==fault//3 for s in SKILLS)
                    previous=faults


def ratio(numerator, denominator):
    return numerator/denominator if denominator else None


def trace_run(events, policy, run_id, trace_file):
    """真实事件流包装器：不参与选路；核对 teacher simulate 的独立指标。"""
    sw = None
    nodes = {}
    tasks = {}
    seq = 0
    def send(e):
        nonlocal sw,seq
        if e["type"]=="reset":
            sw=Switch()
            actions=[]
        else:
            if e["type"]=="register":
                nodes[e["agent"]["id"]]=e["agent"]
            if e["type"]=="request":
                t=e["task"]
                assert t["id"] not in tasks
                tasks[t["id"]]={"id":t["id"],"skill":t["skill"],"arrival_s":e["time"],
                                "deadline_s":t["deadline"],"attempts":0,"total_cost":0,
                                "status":None,"terminal_s":None,"actual_latency_s":None}
            actions=sw.step(e)
            for op,k,*args in actions:
                t=tasks[k]
                assert t["status"] is None, "重复终态"
                if op=="start":
                    a=nodes[args[0]]
                    t["attempts"]+=1
                    t["total_cost"]+=a["cost"]
                elif op in ("result","expire","reject","cancelled"):
                    t["status"]=op
                    t["terminal_s"]=e["time"]
                    if op=="result":
                        assert e["type"]=="done" and e["id"]==k
                        t["actual_latency_s"]=e["time"]-t["arrival_s"]
                        assert 0<=t["actual_latency_s"]<t["deadline_s"]-t["arrival_s"]
                else:
                    raise AssertionError(f"Unexpected action {op}")
        seq+=1
        json_line(trace_file,{"run_id":run_id,"seq":seq,"event":e,"actions":actions})
        return actions
    before=digest(events)
    m=simulate(send,events,mode=policy)
    assert digest(events)==before, "输入被修改"
    rows=list(tasks.values())
    n=len(rows)
    assert n==len(task_signature(events))
    assert all(t["status"] is not None for t in rows)
    succeeded=[t for t in rows if t["status"]=="result"]
    s=len(succeeded)
    cost=sum(t["total_cost"] for t in rows)
    delay=sum(t["actual_latency_s"] for t in succeeded)
    norm=(sum(t["actual_latency_s"]/(t["deadline_s"]-t["arrival_s"]) for t in succeeded)+n-s)/n
    assert math.isclose(s/n,m["rate"],abs_tol=1e-12)
    assert math.isclose(norm,m["latency"],abs_tol=1e-12)
    assert math.isclose(sum(t["status"]=="reject" for t in rows)/n,m["blocked"],abs_tol=1e-12)
    assert (m["cost"] is None and not s) or (s and math.isclose(cost/s,m["cost"],abs_tol=1e-12))
    assert sw.snapshot()["waiting"]==[] and sw.snapshot()["active"]=={}
    return (dict(submitted=n,success=s,expired=sum(t["status"]=="expire" for t in rows),
                 rejected=sum(t["status"]=="reject" for t in rows),cancelled=sum(t["status"]=="cancelled" for t in rows),
                 total_starts=sum(t["attempts"] for t in rows),total_cost=cost,total_success_latency_s=delay,
                 mean_success_latency_s=ratio(delay,s),teacher_steps=seq,**m),rows)


def write_csv(path, data):
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)


def aggregate(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[(r["experiment"],r["condition"],r["policy"])].append(r)
    result=[]
    for (exp,condition,policy),rs in groups.items():
        first=rs[0]
        n=sum(r["submitted"] for r in rs)
        s=sum(r["success"] for r in rs)
        cost=sum(r["total_cost"] for r in rs)
        delay=sum(r["total_success_latency_s"] for r in rs)
        row={key:first[key] for key in ("experiment","condition","x","nodes","nominal_arrival_rate","offline_count","offline_pct","policy")}
        row.update(runs=len(rs),submitted=n,success=s,expired=sum(r["expired"] for r in rs),
                   rejected=sum(r["rejected"] for r in rs),total_cost=cost,total_success_latency_s=delay,
                   completion_pct=100*s/n,mean_success_latency_s=ratio(delay,s),unit_success_cost=ratio(cost,s))
        for src,prefix,factor in (("rate","completion_pct",100),("mean_success_latency_s","latency_s",1),("cost","unit_cost",1)):
            values=[factor*r[src] for r in rs if r[src] is not None]
            row.update({prefix+"_seed_mean":statistics.mean(values) if values else None,
                        prefix+"_seed_sd":statistics.stdev(values) if len(values)>1 else None,
                        prefix+"_seed_min":min(values) if values else None,
                        prefix+"_seed_max":max(values) if values else None})
        result.append(row)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"results"/"p5")
    args=p.parse_args()
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    assert hashlib.sha256((ROOT/"student.py").read_bytes()).hexdigest()==FROZEN_SHA
    validate_design()
    runs=[]
    canonical_runs={}
    task_fields=("run_id","id","skill","arrival_s","deadline_s","attempts","total_cost","status","terminal_s","actual_latency_s")
    with gz_text(out/"input_events.jsonl.gz") as inputs,gz_text(out/"event_trace.jsonl.gz") as trace,gz_text(out/"task_results.csv.gz") as tf:
        tw=csv.DictWriter(tf,fieldnames=task_fields)
        tw.writeheader()
        for exp,conditions in PARAMS.items():
            for condition,n,interval,fault,x in conditions:
                for seed in SEEDS:
                    events=make_events(seed,n,interval,fault)
                    event_sha=digest(events)
                    sid=f"{exp}/{condition}/{seed}"
                    json_line(inputs,dict(scenario_id=sid,sha256=event_sha,events=events))
                    for policy in POLICIES:
                        run_id=f"{sid}/{policy}"
                        metrics,tasks=trace_run(events,policy,run_id,trace)
                        # 同一输入/策略在四组实验中出现时必须完全重现。
                        signature=digest([metrics,tasks])
                        same=(event_sha,policy)
                        assert canonical_runs.setdefault(same,signature)==signature
                        row=dict(run_id=run_id,experiment=exp,condition=condition,x=x,seed=seed,
                                 nodes=n,nominal_arrival_rate=BATCH/interval,batch_interval_s=interval,
                                 offline_count=fault,offline_pct=100*fault/n,policy=policy,input_sha256=event_sha,
                                 **metrics)
                        runs.append(row)
                        tw.writerows(dict(run_id=run_id,**t) for t in tasks)
                print(f"{exp} {condition}: complete ({len(runs)} runs)",flush=True)
    write_csv(out/"runs.csv",runs)
    write_csv(out/"summary.csv",aggregate(runs))
    metadata=dict(seeds=SEEDS,policies=POLICIES,skills=SKILLS,profiles=PROFILES,requests_per_run=N_TASKS,
                  batch_size=BATCH,first_arrival_s=1,offline_time_s=FAULT_TIME,plan=PARAMS,
                  core_sha256=FROZEN_SHA,simulator_sha256=hashlib.sha256((ROOT/"simulator.py").read_bytes()).hexdigest(),
                  runs=len(runs),unique_input_policy=len(canonical_runs),python=sys.version.split()[0],
                  definitions={"latency":"teacher normalized penalty","mean_success_latency_s":"actual result minus request; successful only",
                               "cost":"all start cost / successes; None if no success",
                               "nominal_arrival_rate":"batch size / batch interval","seed_range":"min to max, not CI"})
    (out/"metadata.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(f"Verified {len(runs)} runs; {len(runs)*N_TASKS} task records; {len(canonical_runs)} distinct input-policy pairs.",flush=True)

if __name__=="__main__":
    main()
