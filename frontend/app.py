import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from student import Switch


class Engine:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.sw = Switch()
        self.time = 0
        self.mode = "custom"
        self.nodes = {}
        self.logs = []
        self.results = []
        self.timers = []
        self.seq = 0
        self._timer_seq = 0

    def _add_timer(self, time, priority, event):
        self._timer_seq += 1
        self.timers.append((time, priority, self._timer_seq, event))
        self.timers.sort(key=lambda x: (x[0], x[1], x[2]))

    def _record(self, event, actions):
        self.seq += 1
        self.logs.append(
            {
                "seq": self.seq,
                "time": event.get("time", self.time),
                "event": event,
                "actions": actions,
            }
        )
        for act in actions:
            if act and act[0] == "result" and len(act) >= 2:
                self.results.append(act[1])

    def dispatch(self, event, schedule_tick=True):
        event = dict(event)
        event.setdefault("time", self.time)
        event.setdefault("mode", self.mode)
        typ = event.get("type")

        if typ == "register":
            a = event["agent"]
            self.nodes[a["id"]] = dict(a, _online=True)
        elif typ == "offline":
            nid = event.get("id")
            if nid in self.nodes:
                self.nodes[nid]["_online"] = False

        actions = self.sw.step(event)
        if not isinstance(actions, list):
            actions = []
        self._record(event, actions)

        if typ == "request" and schedule_tick:
            t = event["task"]
            self._add_timer(
                t["deadline"],
                -1,
                {
                    "type": "tick",
                    "time": t["deadline"],
                    "mode": event["mode"],
                    "id": t["id"],
                },
            )

        for act in actions:
            if act and act[0] == "start" and len(act) >= 3:
                tid, nid = act[1], act[2]
                node = self.nodes.get(nid)
                delay = node.get("delay", 2) if node else 2
                self._add_timer(
                    event["time"] + delay,
                    0,
                    {
                        "type": "done",
                        "time": event["time"] + delay,
                        "mode": event["mode"],
                        "id": tid,
                        "agent": nid,
                    },
                )

        return actions

    def advance_next(self):
        if not self.timers:
            return False
        t, _, _, ev = self.timers.pop(0)
        self.time = max(self.time, t)
        self.dispatch(ev, schedule_tick=False)
        return True

    def advance_to(self, target):
        while self.timers and self.timers[0][0] <= target:
            self.advance_next()
        self.time = max(self.time, target)

    def state(self):
        snap = self.sw.snapshot()
        nodes_view = []
        active_count = {}
        for tid, nid in snap.get("active", {}).items():
            active_count[nid] = active_count.get(nid, 0) + 1

        for nid, node in sorted(self.nodes.items()):
            nodes_view.append(
                {
                    "id": nid,
                    "skills": node.get("skills", []),
                    "capacity": node.get("capacity", 1),
                    "delay": node.get("delay", 2),
                    "cost": node.get("cost", 2),
                    "online": node.get("_online", True),
                    "busy": active_count.get(nid, 0),
                }
            )

        return {
            "time": self.time,
            "mode": self.mode,
            "snapshot": snap,
            "nodes": nodes_view,
            "logs": self.logs[-300:],
            "results": self.results,
            "next_timer": self.timers[0][0] if self.timers else None,
        }

    def setup_demo_nodes(self):
        self.dispatch(
            {
                "type": "register",
                "time": 0,
                "agent": {
                    "id": "A",
                    "skills": ["math"],
                    "capacity": 1,
                    "delay": 4,
                    "cost": 2,
                },
            }
        )
        self.dispatch(
            {
                "type": "register",
                "time": 0,
                "agent": {
                    "id": "B",
                    "skills": ["math"],
                    "capacity": 1,
                    "delay": 4,
                    "cost": 6,
                },
            }
        )

    def run_demo(self, name):
        self.reset()
        self.setup_demo_nodes()
        self.time = 1
        self.dispatch(
            {
                "type": "request",
                "time": 1,
                "task": {
                    "id": "T1",
                    "skill": "math",
                    "deadline": 10,
                    "deps": [],
                    "target": None,
                },
            }
        )
        if name == "fault":
            self.advance_to(3)
            self.dispatch({"type": "offline", "time": 3, "id": "A"})
            self.advance_to(7)
        else:
            self.advance_to(5)
        return self.state()


ENGINE = Engine()

HTML = r"""<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>AgentSwitch 操作台</title>
<style>
body{font-family:system-ui,"Microsoft YaHei",sans-serif;margin:20px;background:#f6f8fa;color:#222}
h1,h2{margin:0 0 8px}
.panel{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px;margin-bottom:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.nodes{display:flex;gap:12px;flex-wrap:wrap}
.node{border:2px solid #2ca02c;border-radius:8px;padding:8px 12px;min-width:140px}
.node.off{border-color:#d62728;background:#fff0f0}
.node.busy{background:#fff8e1}
.badge{display:inline-block;padding:2px 6px;border-radius:4px;background:#eee;margin-left:4px;font-size:12px}
button{padding:6px 10px;margin:2px;cursor:pointer}
input,select{padding:4px;margin:2px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid #ddd;padding:4px;text-align:left;vertical-align:top}
code{background:#eee;padding:1px 4px;border-radius:3px}
</style>
</head>
<body>
<h1>AgentSwitch 操作台</h1>
<div class="panel">
  <b>当前仿真时间：</b><span id="time">0</span>
  &nbsp; <b>策略：</b>
  <select id="mode" onchange="setMode(this.value)">
    <option value="custom">custom</option>
    <option value="static">static</option>
    <option value="random">random</option>
    <option value="round_robin">round_robin</option>
    <option value="least_load">least_load</option>
  </select>
  &nbsp;
  <button onclick="demo('normal')">运行 PRD 正常路径</button>
  <button onclick="demo('fault')">运行 PRD 故障改路</button>
  <button onclick="reset()">重置</button>
</div>

<div class="grid">
  <div class="panel">
    <h2>节点拓扑与负载</h2>
    <div id="nodes" class="nodes"></div>
  </div>
  <div class="panel">
    <h2>快照</h2>
    <div><b>在线：</b><span id="online"></span></div>
    <div><b>等待队列：</b><span id="waiting"></span></div>
    <div><b>活动路径：</b><span id="active"></span></div>
    <div><b>已交付结果：</b><span id="results"></span></div>
  </div>
</div>

<div class="panel">
  <h2>手动操作</h2>
  <div>
    <input id="reqId" placeholder="任务ID" value="T2" size="6">
    <input id="reqSkill" placeholder="技能" value="math" size="6">
    <input id="reqDeadline" placeholder="截止时间" value="30" size="6">
    <input id="reqTarget" placeholder="指定节点(可空)" size="8">
    <button onclick="addRequest()">发起请求</button>
  </div>
  <div style="margin-top:8px">
    <button onclick="setNode('A', true)">A 上线</button>
    <button onclick="setNode('A', false)">A 下线</button>
    <button onclick="setNode('B', true)">B 上线</button>
    <button onclick="setNode('B', false)">B 下线</button>
    <button onclick="advanceNext()">推进到下一事件</button>
    <button onclick="advanceTo(10)">推进到 t=10</button>
    <button onclick="advanceTo(30)">推进到 t=30</button>
  </div>
</div>

<div class="panel">
  <h2>真实事件与动作日志</h2>
  <table>
    <thead><tr><th>#</th><th>时间</th><th>事件</th><th>交换机动作</th></tr></thead>
    <tbody id="logs"></tbody>
  </table>
</div>

<script>
async function api(path, body){
  const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body||{})});
  return await r.json();
}
async function refresh(){
  const r = await fetch('/api/state');
  const s = await r.json();
  document.getElementById('time').textContent = s.time;
  document.getElementById('mode').value = s.mode;

  const nodesEl = document.getElementById('nodes');
  nodesEl.innerHTML = '';
  for (const n of s.nodes){
    const d = document.createElement('div');
    d.className = 'node' + (n.online ? '' : ' off') + (n.busy > 0 ? ' busy' : '');
    d.innerHTML = `<b>${n.id}</b> <span class="badge">${n.online ? '在线' : '离线'}</span><br>
      技能: ${n.skills.join(',')}<br>
      容量: ${n.busy}/${n.capacity} &nbsp; 时延:${n.delay}s &nbsp; 费用:${n.cost}`;
    nodesEl.appendChild(d);
  }

  document.getElementById('online').textContent = JSON.stringify(s.snapshot.online);
  document.getElementById('waiting').textContent = JSON.stringify(s.snapshot.waiting);
  document.getElementById('active').textContent = JSON.stringify(s.snapshot.active);
  document.getElementById('results').textContent = JSON.stringify(s.results);

  const logsEl = document.getElementById('logs');
  logsEl.innerHTML = '';
  for (const row of s.logs.slice().reverse()){
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${row.seq}</td><td>${row.time}</td>
      <td><code>${JSON.stringify(row.event)}</code></td>
      <td><code>${JSON.stringify(row.actions)}</code></td>`;
    logsEl.appendChild(tr);
  }
}
async function reset(){ await api('/api/reset'); await refresh(); }
async function demo(name){ await api('/api/demo', {name}); await refresh(); }
async function setMode(mode){ await api('/api/mode', {mode}); await refresh(); }
async function addRequest(){
  await api('/api/request', {
    id: document.getElementById('reqId').value,
    skill: document.getElementById('reqSkill').value,
    deadline: Number(document.getElementById('reqDeadline').value),
    target: document.getElementById('reqTarget').value || null
  });
  await refresh();
}
async function setNode(id, online){
  await api('/api/node', {id, online});
  await refresh();
}
async function advanceNext(){ await api('/api/advance', {next:true}); await refresh(); }
async function advanceTo(t){ await api('/api/advance', {to:t}); await refresh(); }
refresh();
setInterval(refresh, 1000);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else str(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            self._send(200, HTML, "text/html; charset=utf-8")
        elif self.path == "/api/state":
            with ENGINE.lock:
                self._json(ENGINE.state())
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {}

        with ENGINE.lock:
            if self.path == "/api/reset":
                ENGINE.reset()
                self._json(ENGINE.state())
            elif self.path == "/api/mode":
                ENGINE.mode = body.get("mode", "custom")
                self._json(ENGINE.state())
            elif self.path == "/api/demo":
                self._json(ENGINE.run_demo(body.get("name", "normal")))
            elif self.path == "/api/node":
                nid = body.get("id")
                if body.get("online"):
                    existing = ENGINE.nodes.get(nid)
                    if existing:
                        agent = {
                            "id": nid,
                            "skills": existing.get("skills", ["math"]),
                            "capacity": existing.get("capacity", 1),
                            "delay": existing.get("delay", 4),
                            "cost": existing.get("cost", 2),
                        }
                    else:
                        agent = {
                            "id": nid,
                            "skills": ["math"],
                            "capacity": 1,
                            "delay": 4,
                            "cost": 2,
                        }
                    ENGINE.dispatch({"type": "register", "time": ENGINE.time, "agent": agent})
                else:
                    ENGINE.dispatch({"type": "offline", "time": ENGINE.time, "id": nid})
                self._json(ENGINE.state())
            elif self.path == "/api/request":
                tid = body.get("id") or "T1"
                skill = body.get("skill") or "math"
                deadline = body.get("deadline") or (ENGINE.time + 20)
                target = body.get("target") or None
                ENGINE.dispatch(
                    {
                        "type": "request",
                        "time": ENGINE.time,
                        "task": {
                            "id": tid,
                            "skill": skill,
                            "deadline": deadline,
                            "deps": [],
                            "target": target,
                        },
                    }
                )
                self._json(ENGINE.state())
            elif self.path == "/api/advance":
                if body.get("next"):
                    ENGINE.advance_next()
                else:
                    ENGINE.advance_to(float(body.get("to", ENGINE.time + 1)))
                self._json(ENGINE.state())
            else:
                self._send(404, "not found", "text/plain; charset=utf-8")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("AgentSwitch 操作台已启动：http://127.0.0.1:8000")
    print("按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()