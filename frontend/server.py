"""Same Switch, real discrete events, standard-library local web console."""
from pathlib import Path
import argparse
import heapq
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from student import Switch


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.now = self.serial = self.counter = 0
        self.mode = 'custom'
        self.pending, self.logs, self.catalog = [], [], {}
        self.tasks, self.results, self.routes = {}, [], []
        self.cost = self.starts = 0
        self.emit(dict(type='register', agent=dict(id='A',skills=['math'],capacity=1,delay=2,cost=6)))
        self.emit(dict(type='register', agent=dict(id='B',skills=['math'],capacity=2,delay=5,cost=2)))

    def enqueue(self, e, priority):
        self.serial += 1
        heapq.heappush(self.pending, (e['time'],priority,self.serial,e))

    def emit(self, e):
        e = dict(e, time=self.now, mode=self.mode)
        if e['type']=='register':
            self.catalog[e['agent']['id']] = dict(e['agent'])
        elif e['type']=='request':
            t=e['task']
            if t['id'] not in self.tasks:
                self.tasks[t['id']] = dict(t,arrival=self.now,status='waiting',agent=None)
                self.enqueue(dict(type='tick',time=t['deadline'],id=t['id']),-1)
        actions=self.switch.step(e)
        for op, key, *args in actions:
            if op=='start':
                owner=args[0]
                self.tasks[key].update(status='active',agent=owner)
                self.enqueue(dict(type='done',time=self.now+self.catalog[owner]['delay'],
                                  id=key,agent=owner),0)
                self.starts += 1
                self.cost += self.catalog[owner]['cost']
                self.routes.append(dict(time=self.now,task=key,agent=owner))
            elif op in ('result','expire','reject','cancelled'):
                self.tasks[key]['status']=op
                self.results.append(dict(time=self.now,id=key,status=op,
                    latency=self.now-self.tasks[key]['arrival']))
        # A failure moves interrupted jobs back to the queue; use the snapshot.
        snap=self.switch.snapshot()
        for key in snap['waiting']:
            self.tasks[key].update(status='waiting',agent=None)
        self.logs.append(dict(event=e,actions=actions,snapshot=snap))
        return actions

    def advance(self, target):
        if target < self.now:
            raise ValueError('仿真时间不能倒退')
        if target > self.now+3600:
            raise ValueError('每次最多推进 3600 秒')
        while self.pending and self.pending[0][0]<=target:
            now,_,_,e=heapq.heappop(self.pending)
            self.now=now
            self.emit(e)
        self.now=target
        return self.emit(dict(type='tick'))

    def command(self, data):
        with self.lock:
            kind=data.get('action')
            if kind=='reset':
                self.reset()
            elif kind=='advance':
                self.advance(self.now+float(data.get('seconds',1)))
            elif kind=='mode':
                if data['mode'] not in ('static','random','round_robin','least_load','custom'):
                    raise ValueError('未知策略')
                self.mode=data['mode']
            elif kind=='request':
                self.advance(self.now)
                self.counter+=1
                task_id=str(data.get('id') or f'T{self.counter}')
                duration=float(data.get('duration',20))
                if duration<=0 or duration>3600:
                    raise ValueError('允许时长需要在 0 到 3600 秒之间')
                deps=data.get('deps',[])
                if isinstance(deps,str):
                    deps=[x.strip() for x in deps.split(',') if x.strip()]
                self.emit(dict(type='request',task=dict(id=task_id,skill=str(data.get('skill','math')),
                    deadline=self.now+duration,deps=deps,target=data.get('target') or None)))
            elif kind=='register':
                self.advance(self.now)
                name=str(data['id']).strip()
                if not name:
                    raise ValueError('节点 ID 不能为空')
                skills=data.get('skills',['math'])
                if isinstance(skills,str):
                    skills=[s.strip() for s in skills.split(',') if s.strip()]
                capacity=int(data.get('capacity',1))
                delay,cost=float(data.get('delay',2)),float(data.get('cost',2))
                if not skills or not 1<=capacity<=100 or not 0<delay<=3600 or not 0<=cost<=10000:
                    raise ValueError('请检查能力、容量 1～100、耗时和费用')
                self.emit(dict(type='register',agent=dict(id=name,skills=skills,capacity=capacity,delay=delay,cost=cost)))
            elif kind=='offline':
                self.advance(self.now)
                self.emit(dict(type='offline',id=str(data['id'])))
            elif kind=='cancel':
                self.advance(self.now)
                self.emit(dict(type='cancel',id=str(data['id'])))
            elif kind=='demo':
                self.reset()
                self.mode='static'
                if data.get('name')=='failover':
                    self.command(dict(action='request',id='故障任务',duration=20))
                    self.advance(1)
                    self.emit(dict(type='offline',id='A'))
                else:
                    for name,deps in [('根',[]),('分支一',['根']),('分支二',['根']),('汇合',['分支一','分支二'])]:
                        self.command(dict(action='request',id=name,deps=deps,duration=30))
            else:
                raise ValueError('未知操作')
            return self.state()

    def state(self):
        with self.lock:
            snap=self.switch.snapshot()
            agents=[]
            for key,raw in sorted(self.catalog.items()):
                current=self.switch.nodes.get(key)
                agents.append(dict(raw,online=current is not None,busy=current['busy'] if current else 0))
            successes=sum(r['status']=='result' for r in self.results)
            return dict(time=self.now,mode=self.mode,snapshot=snap,agents=agents,
                tasks=list(self.tasks.values()),results=self.results[-60:],logs=self.logs[-45:],
                routes=self.routes[-30:],metrics=dict(submitted=len(self.tasks),successes=successes,
                starts=self.starts,cost=self.cost,unit_cost=self.cost/successes if successes else None))


def handler_for(engine):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def reply(self,code,body,content_type='application/json; charset=utf-8'):
            if not isinstance(body,bytes):
                body=json.dumps(body,ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type',content_type)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path=='/api/state':
                self.reply(200,engine.state())
            elif self.path=='/api/trace':
                with engine.lock:
                    self.reply(200,engine.logs)
            elif self.path in ('/','/index.html'):
                self.reply(200,(Path(__file__).parent/'index.html').read_bytes(),'text/html; charset=utf-8')
            else:
                self.reply(404,dict(error='未找到'))

        def do_POST(self):
            if self.path!='/api/action':
                self.reply(404,dict(error='未找到')); return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if size<=0 or size>16384:
                    raise ValueError('请求大小无效')
                data=json.loads(self.rfile.read(size))
                result=engine.command(data)
                self.reply(200,result)
            except (ValueError,KeyError,TypeError) as exc:
                self.reply(400,dict(error=str(exc)))
    return Handler


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='AgentSwitch 本地操作台')
    parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),handler_for(Engine()))
    print(f'AgentSwitch 操作台：http://127.0.0.1:{args.port}  按 Ctrl+C 停止',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
