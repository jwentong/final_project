"""Single-user local simulator. No wall clock or network service required."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json, sys, webbrowser
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from student import Switch
from public_cases import agent, event, task, request, register

NODES = {a['id']:a for a in [agent('A',['math'],1,3,3),agent('B',['math'],1,5,5),
                              agent('C',['log'],2,4,2)]}


class Lab:
    def __init__(self):
        self.s = Switch()
        self.t = self.n = self.cost = 0
        self.mode = 'custom'
        self.log, self.pending = [], []
        for a in NODES.values():
            self.emit(register(a))

    def emit(self,e):
        actions = self.s.step(dict(e,mode=self.mode))
        for op,k,*args in actions:
            if op=='start':
                a=NODES[args[0]]
                self.cost+=a['cost']
                self.pending.append(event('done',self.t+a['delay'],id=k,agent=a['id']))
        self.log.append([e,actions])

    def command(self,p):
        cmd=p.get('cmd')
        if cmd=='reset':
            self.__init__()
        elif cmd=='demo':
            self.__init__()
            self.command(dict(cmd='send',skill='math'))
            self.command(dict(cmd='next'))
            self.command(dict(cmd='toggle',id='A'))
        elif cmd=='send':
            ttl=int(p.get('ttl',12))
            if not 1<=ttl<=999 or p['skill'] not in ['math','log','audio']:
                raise ValueError()
            self.n+=1
            self.emit(request(task(f'T{self.n}',p['skill'],self.t+ttl),self.t))
        elif cmd=='next':
            self.t+=1
            self.emit(event('tick',self.t))
            for e in self.pending[:]:
                if e['time']==self.t:
                    self.pending.remove(e)
                    if self.s.active.get(e['id'])==e['agent'] and any(
                        q['id']==e['id'] and q['agent']==e['agent'] for q in self.pending):
                        continue
                    self.emit(e)
        elif cmd=='toggle' and p['id'] in NODES:
            k=p['id']
            self.emit(event('offline',self.t,id=k) if k in self.s.nodes else register(NODES[k],self.t))
        elif cmd=='mode' and p['mode'] in ['custom','static','least_load','random','round_robin']:
            self.mode=p['mode']
        return dict(t=self.t,cost=self.cost,n=self.n,success=len(self.s.success),mode=self.mode,
                    nodes=NODES,log=self.log[-80:],**self.s.snapshot())


class Handler(BaseHTTPRequestHandler):
    def reply(self,data,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(Path(__file__).with_name('index.html').read_bytes(),'text/html')

    def do_POST(self):
        if self.headers.get('Content-Type')!='application/json':
            return self.send_error(400)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=1024:
                raise ValueError()
            data=lab.command(json.loads(self.rfile.read(n)))
            self.reply(json.dumps(data).encode(),'application/json')
        except (TypeError,ValueError,KeyError,AttributeError):
            self.send_error(400)


if __name__=='__main__':
    lab=Lab()
    server=HTTPServer(('127.0.0.1',8765),Handler)
    url='http://127.0.0.1:8765/'
    print(url,flush=True)
    if '--no-browser' not in sys.argv:
        webbrowser.open(url)
    server.serve_forever()
