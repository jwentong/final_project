"""离散事件仿真。仅将当前事件发送给学生进程。"""
from collections import Counter
import heapq
import random
from public_cases import agent, task, event, request, register


def scenario(group, seed, size=None):
    rng = random.Random(seed)
    count = [10,100,20,20,30,20,30,40][group-1]
    total = size or [100,2000,400,400,500,300,400,600][group-1]
    skills = [f"s{i}" for i in range(count//5+3)]
    nodes = [agent(f"A{i}", [skills[i%len(skills)]], rng.randint(1,4),
                   rng.randint(1,12), rng.randint(1,10)) for i in range(count)]
    events = [register(a) for a in nodes]
    time = 0
    for i in range(total):
        if group in (3,8):
            time = (i//40)*15
        else:
            time += int(rng.expovariate(count/(5 if group in (4,5) else 40)))
        skill = skills[0] if group == 4 and rng.random()<.8 else rng.choice(skills)
        deps = []
        if group in (7,8) and i%4:
            deps = [f"T{i-1}",f"T{i-2}"] if i%4==3 else [f"T{i-i%4}"]
        events.append(request(task(f"T{i}",skill,time+rng.randint(12,60),deps),time))
    if group in (6,8):
        for a in rng.sample(nodes,count//4):
            when = rng.randint(1,max(1,time))
            events.extend([event("offline",when,id=a["id"]),register(a,when+20)])
    return events


def simulate(send, events, mode="custom", trace=False):
    send({"type":"reset"})
    pending, live, running, nodes = [], {}, {}, {}
    completed, submitted = set(), {}
    usage, capacity, load = Counter(), Counter(), Counter()
    cost = latency = rejected = serial = now = 0

    def enqueue(e, priority=1):
        nonlocal serial
        serial += 1
        heapq.heappush(pending,(e["time"],priority,serial,e))

    for e in events:
        enqueue(e)
    while pending:
        time,_,_,e = heapq.heappop(pending)
        kind, key = e["type"],e.get("id")
        if kind == "done" and running.get(key) != (e["agent"],time):
            continue
        if kind == "tick" and key not in live:
            continue
        for node,a in nodes.items():
            capacity[node] += (time-now)*a["capacity"]
            usage[node] += (time-now)*load[node]
        now = time
        if kind == "register":
            a = e["agent"]
            nodes[a["id"]] = a
        elif kind == "offline":
            del nodes[key]
            load[key] = 0
            running = {k:v for k,v in running.items() if v[0]!=key}
        elif kind == "request":
            t = e["task"]
            if t["id"] in submitted:
                if send(dict(e,mode=mode)) != []:
                    raise ValueError("重复请求不得再次派发")
                continue
            live[t["id"]] = t
            submitted[t["id"]] = now
            enqueue(event("tick",t["deadline"],id=t["id"]),-1)
        cancelling = kind == "cancel" and key in live
        actions = send(dict(e,mode=mode))
        if trace:
            print(e,actions)
        if not isinstance(actions,list):
            raise ValueError("动作必须是列表")
        for action in actions:
            op,k,*args = action
            if k not in live:
                raise ValueError("任务不存在或已经结束")
            if cancelling and k == key and op != "cancelled":
                raise ValueError("取消请求必须返回 cancelled")
            t = live[k]
            if op == "start":
                node, = args
                a = nodes[node]
                if (k in running or load[node]>=a["capacity"] or t["skill"] not in a["skills"]
                        or not completed.issuperset(t["deps"]) or now>=t["deadline"]
                        or t["target"] not in (None,node)):
                    raise ValueError("非法调度")
                finish = now+a["delay"]
                running[k] = (node,finish)
                load[node] += 1
                cost += a["cost"]
                enqueue(event("done",finish,id=k,agent=node),0)
                continue
            if args:
                raise ValueError("终态动作只包含动作名和任务编号")
            if op == "result" and kind=="done" and k==key and now<t["deadline"]:
                completed.add(k)
                latency += (now-submitted[k])/(t["deadline"]-submitted[k])
            elif op == "reject" and k not in running:
                rejected += 1
            elif not ((op == "expire" and now >= t["deadline"]) or
                      (op == "cancelled" and cancelling and k == key)):
                raise ValueError("非法终态")
            if k in running:
                load[running.pop(k)[0]] -= 1
            del live[k]
        if (kind in ("done","tick") or cancelling) and key in live:
            raise ValueError("未处理回执、超时或取消")
    n, success = len(submitted),len(completed)
    pools = {}
    for e in events:
        if e["type"]=="register":
            a=e["agent"]
            i=a["id"]
            pools.setdefault(a["skills"][0],{})[i]=usage[i]/max(1,capacity[i])
    fairness = []
    for pool in pools.values():
        xs=list(pool.values())
        if sum(xs):
            fairness.append(sum(xs)**2/(len(xs)*sum(x*x for x in xs)))
    return dict(rate=success/n, latency=(latency+n-success)/n,
                cost=cost/success if success else None,
                fairness=sum(fairness)/max(1,len(fairness)),blocked=rejected/n,
                throughput=success/max(1,now),utilization=sum(usage.values())/max(1,sum(capacity.values())))
