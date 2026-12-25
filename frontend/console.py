"""AgentSwitch 操作台：本地网页，驱动真实的 student.Switch。

启动（在项目根目录，Python 3.12，仅标准库）：
    python frontend/console.py            # 打开 http://127.0.0.1:8765
    python frontend/console.py --port 9000 --speed 2 --no-browser

页面上的所有状态都来自同一个 Switch 实例的 snapshot() 和真实的事件/动作日志：
操作台自己充当"底层网络 + 仿真器"，按真实时间推进仿真时钟，在任务完成时刻送入 done
事件、在截止时刻送入 tick 事件，并把 Switch 返回的 start / result / expire 等动作
记录下来。支持发起请求、注册或切换节点上下线、切换策略，以及一段演示故障改路的脚本。
"""
import argparse
import heapq
import json
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from student import Switch  # noqa: E402

DEMO_NODES = [
    dict(id="A", skills=["math"], capacity=1, delay=2, cost=6),
    dict(id="B", skills=["math"], capacity=1, delay=5, cost=2),
    dict(id="C", skills=["code"], capacity=2, delay=3, cost=4),
    dict(id="D", skills=["math", "code"], capacity=2, delay=4, cost=5),
]


class Console:
    """一个 Switch 实例 + 操作台自己的时钟、待送事件与统计。"""

    def __init__(self, speed=1.0):
        self.speed = speed
        self.reset()

    def reset(self):
        self.switch = Switch()
        self.mode = "custom"
        self.paused = False
        self.now = 0
        self.wall = time.monotonic()
        self.heap = []            # (time, priority, serial, event)
        self.serial = 0
        self.running = {}         # 任务 -> (节点, 完成时刻)
        self.tasks = {}           # 任务 -> 原始请求
        self.outcome = {}         # 任务 -> 终态
        self.cost = 0
        self.latency = []         # 成功任务的归一化时延
        self.log = []
        for node in DEMO_NODES:
            self.step({"type": "register", "agent": dict(node)})

    # ------------------------------------------------------------------ 时钟
    def advance(self):
        if self.paused:
            self.wall = time.monotonic() - self.now / self.speed
            return
        target = int((time.monotonic() - self.wall) * self.speed)
        while self.heap and self.heap[0][0] <= target:
            when, _, _, ev = heapq.heappop(self.heap)
            self.now = when
            kind, tid = ev["type"], ev.get("id")
            if kind == "done" and self.running.get(tid) != (ev["agent"], when):
                continue                                   # 旧回执
            if kind == "tick" and tid in self.outcome:
                continue
            self.step(ev)
        self.now = target

    def push(self, when, priority, event):
        self.serial += 1
        heapq.heappush(self.heap, (when, priority, self.serial, event))

    # ------------------------------------------------------------------ 事件与动作
    def step(self, event):
        event = dict(event, time=self.now, mode=self.mode)
        actions = self.switch.step(event)
        for a in actions:
            op, tid = a[0], a[1]
            if op == "start":
                node = self.switch.nodes[a[2]]
                self.running[tid] = (a[2], self.now + node.delay)
                self.cost += node.cost
                self.push(self.now + node.delay, 0, {"type": "done", "id": tid, "agent": a[2]})
            elif op == "result":
                self.outcome[tid] = "done"
                self.running.pop(tid, None)
                spec = self.tasks[tid]
                self.latency.append((self.now - spec["arrival"]) / (spec["deadline"] - spec["arrival"]))
            elif op in ("expire", "reject", "cancelled"):
                self.outcome[tid] = op
                self.running.pop(tid, None)
            elif op == "found":
                pass
        self.log.append({"t": self.now, "event": self.brief(event), "actions": actions})
        del self.log[:-80]
        return actions

    @staticmethod
    def brief(event):
        kind = event["type"]
        if kind == "request":
            t = event["task"]
            return f"request {t['id']} ({t['skill']}, 截止 {t['deadline']})"
        if kind == "register":
            a = event["agent"]
            return f"register {a['id']}"
        return " ".join(str(event[k]) for k in ("type", "id", "agent", "skill") if k in event)

    def request(self, skill, allowed, deps=(), target=None, count=1):
        made = []
        for _ in range(count):
            tid = f"T{len(self.tasks) + 1}"
            spec = dict(id=tid, skill=skill, deadline=self.now + int(allowed), deps=list(deps), target=target)
            self.tasks[tid] = dict(spec, arrival=self.now)
            made.append(tid)
            self.push(spec["deadline"], -1, {"type": "tick", "id": tid})
            self.step({"type": "request", "task": spec})
        return made

    # ------------------------------------------------------------------ 指标与状态
    def metrics(self):
        n = len(self.tasks)
        done = [t for t, o in self.outcome.items() if o == "done"]
        rate = len(done) / n if n else 0.0
        latency = ((sum(self.latency) + n - len(done)) / n) if n else 0.0
        cost = self.cost / len(done) if done else None
        pools = {}
        for node in self.switch.known.values():
            pool = pools.setdefault(sorted(node.skills)[0], [])
            pool.append(node.busy_time / node.cap_time if node.cap_time else 0.0)
        js = [sum(x) ** 2 / (len(x) * sum(v * v for v in x)) for x in pools.values() if sum(x)]
        fair = sum(js) / len(js) if js else 1.0
        p = 0.0
        if rate:
            cost_term = min(1.0, 4.0 / cost) if cost else 1.0
            p = 0.40 * rate + 0.25 * (1 - latency) + rate * (0.20 * cost_term + 0.15 * fair)
        return dict(rate=rate, latency=latency, cost=cost, fairness=fair, P=p, total=n,
                    done=len(done), cost_total=self.cost)

    def state(self):
        self.advance()
        sw = self.switch
        nodes = []
        for nid in sorted(sw.known):
            n = sw.known[nid]
            nodes.append(dict(id=nid, online=nid in sw.nodes, skills=sorted(n.skills), capacity=n.capacity,
                              delay=n.delay, cost=n.cost, busy=n.busy,
                              usage=n.busy_time / n.cap_time if n.cap_time else 0.0))
        tasks = []
        for tid, spec in self.tasks.items():
            st = self.outcome.get(tid)
            if st is None:
                st = "running" if tid in self.running else "waiting"
            tasks.append(dict(id=tid, skill=spec["skill"], deadline=spec["deadline"], deps=spec["deps"],
                              target=spec["target"], state=st,
                              node=self.running.get(tid, (None,))[0],
                              finish=self.running.get(tid, (None, None))[1]))
        return dict(now=self.now, paused=self.paused, mode=self.mode, snapshot=sw.snapshot(),
                    nodes=nodes, tasks=tasks, metrics=self.metrics(), log=self.log)


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>AgentSwitch 操作台</title>
<style>
body{font-family:system-ui,"Microsoft YaHei",sans-serif;margin:0;background:#f4f6fa;color:#1f2937}
header{background:#0f2a44;color:#fff;padding:10px 18px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}
header b{font-size:18px} header span{opacity:.85}
main{display:grid;grid-template-columns:1.2fr 1fr 1fr;gap:12px;padding:12px}
@media (max-width:1150px){main{grid-template-columns:1fr}}
section{background:#fff;border-radius:10px;padding:10px 12px;box-shadow:0 1px 3px #0001}
h3{margin:0 0 8px;font-size:15px;color:#0f2a44}
button,select,input{font:inherit;padding:4px 8px;border:1px solid #cbd5e1;border-radius:6px;background:#fff}
button{cursor:pointer;background:#e8eef7} button.primary{background:#0f766e;color:#fff;border-color:#0f766e}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:4px 0}
#topo{position:relative;height:250px} svg#wires{position:absolute;inset:0;pointer-events:none}
.nodes{position:absolute;left:0;right:0;top:104px;display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px;padding:4px}
.node{border:2px solid #94a3b8;border-radius:8px;padding:5px 7px;background:#fff;cursor:pointer;position:relative;z-index:1;font-size:12px;line-height:1.35}
.node.off{opacity:.45;border-style:dashed} .node.hot{border-color:#0f766e}
.node small{display:block;color:#64748b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis} .slots{display:flex;gap:3px;margin-top:4px}
.slot{width:16px;height:10px;border-radius:3px;background:#e2e8f0}.slot.busy{background:#0f766e}
.tasks{position:absolute;left:0;top:0;width:100%;display:flex;flex-wrap:wrap;gap:6px;padding:4px;z-index:1}
.chip{border-radius:999px;padding:2px 8px;font-size:12px;border:1px solid #94a3b8;background:#fff}
.chip.running{background:#ccfbf1;border-color:#0f766e}.chip.waiting{background:#fef9c3;border-color:#ca8a04}
.chip.expired,.chip.rejected{background:#fee2e2;border-color:#b91c1c;text-decoration:line-through}
.chip.done{background:#dcfce7;border-color:#15803d}
table{width:100%;border-collapse:collapse;font-size:13px} td,th{padding:3px 6px;border-bottom:1px solid #e5e7eb;text-align:left}
#log{font-size:12px;max-height:260px;overflow:auto;background:#0f172a;color:#e2e8f0;border-radius:6px;padding:6px}
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.kpi{background:#f1f5f9;border-radius:8px;padding:6px 2px;text-align:center;font-size:12px;white-space:nowrap}.kpi b{display:block;font-size:17px;color:#0f2a44}
</style></head><body>
<header><b>AgentSwitch 操作台</b><span>仿真时间 <b id="now">0</b> s</span>
<span>策略 <select id="mode"><option>custom</option><option>static</option><option>random</option><option>round_robin</option><option>least_load</option></select></span>
<button id="pause">暂停</button><button id="reset">重置</button><button id="demo" class="primary">演示故障改路</button></header>
<main>
<section><h3>拓扑与转发路径（点击节点切换上下线）</h3>
<div id="topo"><svg id="wires"></svg><div class="tasks" id="tasks"></div><div class="nodes" id="nodes"></div></div>
<div class="row">节点 <input id="nid" value="E" size="3"> 能力 <input id="nsk" value="math" size="8"> 容量 <input id="ncap" value="1" size="2"> 时延 <input id="ndel" value="3" size="2"> 费用 <input id="ncost" value="4" size="2"> <button id="register">注册/更新</button></div>
</section>
<section><h3>发起请求</h3>
<div class="row">能力 <input id="skill" value="math"> 允许时长(s) <input id="allowed" value="20" size="3"> 数量 <input id="count" value="1" size="2"> 指定节点 <input id="target" placeholder="可空" size="4"> 前驱 <input id="deps" placeholder="如 T1 T2" size="6"></div>
<div class="row"><button id="send" class="primary">发送请求</button><button id="burst">突发 8 个</button></div>
<h3 style="margin-top:10px">指标</h3><div class="kpis" id="kpis"></div>
<table id="tbl"></table></section>
<section><h3>事件与动作日志</h3><div id="log"></div></section>
</main>
<script>
const $=id=>document.getElementById(id);
async function api(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});return r.json();}
function wires(s){
 const svg=$('wires');svg.innerHTML='';const box=$('topo').getBoundingClientRect();
 const pos=el=>{const r=el.getBoundingClientRect();return [r.left+r.width/2-box.left,r.top+r.height/2-box.top];};
 for(const t of s.tasks){if(t.state!=='running')continue;const a=document.querySelector(`[data-task="${t.id}"]`),b=document.querySelector(`[data-node="${t.node}"]`);if(!a||!b)continue;
  const [x1,y1]=pos(a),[x2,y2]=pos(b);const p=document.createElementNS('http://www.w3.org/2000/svg','path');
  p.setAttribute('d',`M${x1},${y1} C${x1},${y1+50} ${x2},${y2-50} ${x2},${y2}`);p.setAttribute('stroke','#0f766e');p.setAttribute('stroke-width','2');p.setAttribute('fill','none');p.setAttribute('stroke-dasharray','6 4');svg.appendChild(p);}
}
function render(s){
 $('now').textContent=s.now;$('mode').value=s.mode;$('pause').textContent=s.paused?'继续':'暂停';
 $('nodes').innerHTML=s.nodes.map(n=>`<div class="node ${n.online?'':'off'}" data-node="${n.id}" title="点击切换上下线"><b>${n.id}</b> <small>${n.skills.join(',')} · ${n.online?'在线':'离线'}</small><small>容量 ${n.capacity} · 时延 ${n.delay}s · 费用 ${n.cost}</small><small>利用率 ${(n.usage*100).toFixed(1)}%</small><div class="slots">${Array.from({length:n.capacity},(_,i)=>`<span class="slot ${i<n.busy?'busy':''}"></span>`).join('')}</div></div>`).join('');
 $('tasks').innerHTML=s.tasks.map(t=>`<span class="chip ${t.state}" data-task="${t.id}" title="${t.skill} 截止 ${t.deadline}s ${t.deps.length?'前驱 '+t.deps.join(','):''}">${t.id}${t.state==='running'?'→'+t.node+'@'+t.finish:''}</span>`).join('');
 const m=s.metrics;$('kpis').innerHTML=[['按时完成率 R',(m.rate*100).toFixed(1)+'%'],['归一化时延 L',m.latency.toFixed(3)],['单位成功成本 C',m.cost===null?'无':m.cost.toFixed(2)],['公平指数 J',m.fairness.toFixed(3)],['P',m.P.toFixed(3)],['派发总费用',m.cost_total]].map(([k,v])=>`<div class="kpi"><b>${v}</b>${k}</div>`).join('');
 $('tbl').innerHTML='<tr><th>等待队列</th><th>运行中</th></tr><tr><td>'+(s.snapshot.waiting.join(', ')||'空')+'</td><td>'+(Object.entries(s.snapshot.active).map(([t,n])=>t+'→'+n).join(', ')||'空')+'</td></tr>';
 $('log').innerHTML=s.log.slice().reverse().map(e=>`<div><b>${e.t}s</b> ${e.event} ⇒ ${JSON.stringify(e.actions)}</div>`).join('');
 wires(s);
}
async function tick(){render(await api('/api/state'));setTimeout(tick,500);}
$('send').onclick=()=>api('/api/request',{skill:$('skill').value,allowed:+$('allowed').value,deps:$('deps').value.split(/\s+/).filter(Boolean),target:$('target').value||null,count:+$('count').value}).then(render);
$('burst').onclick=()=>api('/api/request',{skill:$('skill').value,allowed:+$('allowed').value,count:8}).then(render);
$('register').onclick=()=>api('/api/node',{id:$('nid').value,skills:$('nsk').value.split(/\s+/),capacity:+$('ncap').value,delay:+$('ndel').value,cost:+$('ncost').value}).then(render);
$('nodes').onclick=e=>{const n=e.target.closest('.node');if(n)api('/api/toggle',{id:n.dataset.node}).then(render);};
$('mode').onchange=()=>api('/api/mode',{mode:$('mode').value}).then(render);
$('pause').onclick=()=>api('/api/pause',{}).then(render);
$('reset').onclick=()=>api('/api/reset',{}).then(render);
$('demo').onclick=()=>api('/api/demo',{}).then(render);
tick();
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    console = None

    def log_message(self, *args):
        pass

    def _json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/state":
            return self._json(self.console.state())
        page = PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        c = self.console
        c.advance()
        if self.path == "/api/request":
            c.request(body.get("skill", "math"), body.get("allowed", 20), body.get("deps", ()),
                      body.get("target"), int(body.get("count", 1)))
        elif self.path == "/api/node":
            c.step({"type": "register", "agent": dict(id=body["id"], skills=body.get("skills", ["math"]),
                                                       capacity=int(body["capacity"]), delay=int(body["delay"]),
                                                       cost=int(body["cost"]))})
        elif self.path == "/api/toggle":
            nid = body["id"]
            if nid in c.switch.nodes:
                c.step({"type": "offline", "id": nid})
            else:
                c.step({"type": "register", "agent": dict(id=nid, skills=sorted(c.switch.known[nid].skills),
                                                           capacity=c.switch.known[nid].capacity,
                                                           delay=c.switch.known[nid].delay,
                                                           cost=c.switch.known[nid].cost)})
        elif self.path == "/api/mode":
            c.mode = body["mode"]
        elif self.path == "/api/pause":
            c.paused = not c.paused
            c.wall = time.monotonic() - c.now / c.speed
        elif self.path == "/api/reset":
            c.reset()
        elif self.path == "/api/demo":
            demo(c)
        self._json(c.state())


def demo(c):
    """演示：T1 派给 A；第 1 秒 A 下线，T1 改派到其他 math 节点；随后突发请求展示排队与公平分配。"""
    c.reset()
    c.paused = True
    c.now = 0
    c.request("math", 20)
    c.advance_to(1)
    c.step({"type": "offline", "id": "A"})
    c.request("math", 20, count=3)
    c.request("code", 20, count=2)
    c.advance_to(12)
    c.step({"type": "register", "agent": dict(DEMO_NODES[0])})
    c.paused = False
    c.wall = time.monotonic() - c.now / c.speed


def advance_to(c, target):
    """暂停状态下手动把时钟推进到 target（供演示脚本使用）。"""
    while c.heap and c.heap[0][0] <= target:
        when, _, _, ev = heapq.heappop(c.heap)
        c.now = when
        if ev["type"] == "done" and c.running.get(ev["id"]) != (ev["agent"], when):
            continue
        if ev["type"] == "tick" and ev["id"] in c.outcome:
            continue
        c.step(ev)
    c.now = target


Console.advance_to = lambda self, target: advance_to(self, target)


def main():
    ap = argparse.ArgumentParser(description="AgentSwitch 本地操作台")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--speed", type=float, default=1.0, help="仿真秒 / 真实秒")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    Handler.console = Console(args.speed)
    url = f"http://127.0.0.1:{args.port}"
    print(f"AgentSwitch 操作台已启动：{url}（Ctrl+C 退出）", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
