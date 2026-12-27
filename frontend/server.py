import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from student import Switch


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>AgentSwitch 操作台</title>
  <style>
    :root { color-scheme: light; font-family: "Microsoft YaHei", sans-serif; }
    body { margin: 0; background: #eef3f8; color: #18304a; }
    header { padding: 18px 24px; background: #18304a; color: white; }
    main { display: grid; grid-template-columns: 340px 1fr; gap: 16px; padding: 16px; }
    section, aside { background: white; border-radius: 8px; padding: 14px; box-shadow: 0 2px 10px #ccd6e2; }
    h2 { margin-top: 0; font-size: 18px; }
    label { display: block; margin: 8px 0; }
    input, select, button { box-sizing: border-box; padding: 7px; margin-left: 4px; }
    input { width: 150px; }
    button { cursor: pointer; background: #2463a0; color: white; border: 0; border-radius: 4px; }
    button:hover { background: #174b7e; }
    #topology { display: flex; flex-wrap: wrap; gap: 12px; min-height: 90px; }
    .node { width: 150px; border: 2px solid #4b89c4; border-radius: 8px; padding: 10px; background: #f7fbff; }
    .node.offline { border-style: dashed; color: #7a8794; }
    .result { background: #f7f9fc; padding: 8px; max-height: 220px; overflow: auto; }
    pre { white-space: pre-wrap; margin: 0; }
  </style>
</head>
<body>
<header><h1>AgentSwitch 智能交换操作台</h1></header>
<main>
  <aside>
    <h2>控制面板</h2>
    <label>节点 ID<input id="nodeId" value="A"></label>
    <label>能力<input id="skills" value="math"></label>
    <label>容量<input id="capacity" type="number" value="2" min="1"></label>
    <label>时延<input id="delay" type="number" value="3" min="1"></label>
    <label>成本<input id="cost" type="number" value="2" min="1"></label>
    <button onclick="registerNode()">注册/更新节点</button>
    <button onclick="offlineNode()">节点下线</button>
    <hr>
    <label>任务 ID<input id="taskId" value="T1"></label>
    <label>能力<input id="taskSkill" value="math"></label>
    <label>截止时间<input id="deadline" type="number" value="20"></label>
    <label>指定节点<input id="target" value=""></label>
    <label>策略
      <select id="mode"><option>custom</option><option>static</option><option>random</option><option>round_robin</option><option>least_load</option></select>
    </label>
    <button onclick="requestTask()">发起请求</button>
    <button onclick="cancelTask()">取消任务</button>
    <button onclick="doneTask()">完成回执</button>
    <button onclick="tick()">推进时钟</button>
  </aside>
  <section>
    <h2>拓扑与负载</h2>
    <div id="topology"></div>
    <h2>队列、活动任务与路由结果</h2>
    <div class="result"><pre id="snapshot"></pre></div>
    <h2>事件日志</h2>
    <div class="result"><pre id="log"></pre></div>
  </section>
</main>
<script>
let now = 0;
let logLines = [];
async function api(event) {
  event.time = now;
  event.mode = document.getElementById("mode").value;
  const response = await fetch("/api/event", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(event)});
  const data = await response.json();
  logLines.unshift(JSON.stringify(event) + " => " + JSON.stringify(data.actions));
  logLines = logLines.slice(0, 100);
  document.getElementById("log").textContent = logLines.join("\n");
  render(data.snapshot);
  if (data.actions.some(a => a[0] === "start")) now += 0;
  return data;
}
function registerNode() {
  const id = document.getElementById("nodeId").value.trim();
  const skills = document.getElementById("skills").value.split(",").map(x=>x.trim()).filter(Boolean);
  return api({type:"register", agent:{id, skills, capacity:+document.getElementById("capacity").value, delay:+document.getElementById("delay").value, cost:+document.getElementById("cost").value}});
}
function offlineNode() { return api({type:"offline", id:document.getElementById("nodeId").value.trim()}); }
function requestTask() {
  const target = document.getElementByById("target").value.trim() || null;
  now += 1;
  return api({type:"request", task:{id:document.getElementById("taskId").value.trim(), skill:document.getElementById("taskSkill").value.trim(), deadline:+document.getElementById("deadline").value, deps:[], target}});
}
function cancelTask() { return api({type:"cancel", id:document.getElementById("taskId").value.trim()}); }
async function doneTask() {
  const taskId = document.getElementById("taskId").value.trim();
  const snap = await api({type:"snapshot"});
  let owner = snap.snapshot.active[taskId];
  if (owner) await api({type:"done", id:taskId, agent:owner});
}
function tick() { now += 1; return api({type:"tick"}); }
function render(snap) {
  document.getElementById("snapshot").textContent = JSON.stringify(snap, null, 2);
  const topology = document.getElementById("topology");
  const online = new Set(snap.online);
  const ids = [...new Set([...online, ...logNodeIds(snap)])].sort();
  topology.innerHTML = ids.map(id => {
    const active = Object.entries(snap.active).filter(([,owner])=>owner===id).map(([task])=>task);
    return `<div class="node ${online.has(id)?"":"offline"}"><b>${id}</b><br>状态：${online.has(id)?"在线":"离线"}<br>活动任务：${active.join(", ")||"无"}</div>`;
  }).join("");
}
let knownNodes = new Set();
function logNodeIds(snap) { return [...knownNodes]; }
async function refresh() {
  const data = await api({type:"snapshot"});
}
refresh();
</script>
</body>
</html>"""


switch = Switch()


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/event":
            self.send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            event = json.loads(self.rfile.read(length).decode("utf-8"))
            if event["type"] == "snapshot":
                actions = []
                snapshot = switch.snapshot()
            else:
                actions = switch.step(event)
                snapshot = switch.snapshot()
            self.send_json(200, {"actions": actions, "snapshot": snapshot})
        except Exception as exc:
            self.send_json(400, {"error": str(exc)})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8080), Handler)
    print("AgentSwitch 操作台：http://127.0.0.1:8080")
    server.serve_forever()
