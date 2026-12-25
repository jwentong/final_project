/* 可选前端逻辑集成测试：Node.js 的最小 DOM 桩 + 真实本地 HTTP 服务。
 * 不进行真实浏览器布局或 CSS 截图，只验证 app.js 的事件处理、状态更新及 SVG 生成。
 * 运行：node frontend/test_frontend_logic.js
 */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {spawn}=require("node:child_process");
const root=path.resolve(__dirname,"..");
const evidence=path.join(root,"docs","evidence","layout_ui");
fs.mkdirSync(evidence,{recursive:true});const html=fs.readFileSync(path.join(__dirname,"index.html"),"utf8");

class Element {
  constructor(tag="div",id=""){this.tagName=tag;this.id=id;this.value="";this.textContent="";this.innerHTML="";this.hidden=false;this.disabled=false;this.children=[];this.attrs={};this.handlers={};this.dataset={};this.classes=new Set();this.classList={toggle:(name,on)=>{if(on)this.classes.add(name);else this.classes.delete(name);}};}
  addEventListener(kind,handler){this.handlers[kind]=handler;}
  setAttribute(k,v){this.attrs[k]=String(v);}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;if(this.tagName==="select" && !nodes.some(x=>x.value===this.value))this.value=nodes[0]?.value??"";}
  emit(kind,fields={}){return this.handlers[kind]?.({target:this,preventDefault(){},...fields});}
}
class Option extends Element {
  constructor(text,value){super("option");this.textContent=text;this.value=value;}
}
const elements=new Map();
for(const match of html.matchAll(/<([a-zA-Z][\w-]*)\b[^>]*\bid="([^"]+)"([^>]*)>/g)){
  const el=new Element(match[1],match[2]);
  const v=match[3].match(/\bvalue="([^"]*)"/);
  if(v)el.value=v[1];
  el.hidden=/\bhidden\b/.test(match[0]);
  elements.set(match[2],el);
}
const $=id=>{assert(elements.has(id),"Missing HTML element "+id);return elements.get(id);};
$("mode").value="custom";$("task-filter").value="all";$("target").value="";
const document={getElementById:$,createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>new Element(tag),
  handlers:{},addEventListener(kind,handler){this.handlers[kind]=handler;}};
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));

async function waitFor(fn,description){
  for(let i=0;i<400;i++){if(fn())return;await sleep(20);}
  throw Error("Timeout: "+description);
}
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function writeSvg(name){
  const rootSvg=$("topology").children[0];assert(rootSvg?.tagName==="svg");
  rootSvg.attrs.xmlns="http://www.w3.org/2000/svg";
  const [,,w,h]=rootSvg.attrs.viewBox.split(" ");
  rootSvg.attrs.width=w;rootSvg.attrs.height=h;rootSvg.attrs["font-family"]="Arial, Microsoft YaHei, sans-serif";
  function serialize(el){return "<"+el.tagName+Object.entries(el.attrs).map(([k,v])=>" "+k+'="'+esc(v)+'"').join("")+">"+esc(el.textContent)+el.children.map(serialize).join("")+"</"+el.tagName+">";}
  fs.writeFileSync(path.join(evidence,name),serialize(rootSvg),"utf8");
}

async function main(){
  const child=spawn(process.env.PYTHON||"python",["frontend/server.py","--port","0"],{cwd:root,stdio:["ignore","pipe","pipe"]});
  let base="",stdout="",stderr="";
  child.stdout.on("data",data=>{stdout+=data;const m=stdout.match(/http:\/\/127\.0\.0\.1:\d+/);if(m)base=m[0];});
  child.stderr.on("data",data=>stderr+=data);
  let timerSet=new Set();
  try{
    await waitFor(()=>!!base,"Python HTTP startup");
    const context=vm.createContext({document,Option,console,
      fetch:(url,options)=>fetch(base+url,options),
      // 自动推进使用较短测试计时，仍由 app.js 触发真实 API。
      setInterval:(fn,ms)=>{const id=setInterval(fn,30);timerSet.add(id);return id;},
      clearInterval:id=>{clearInterval(id);timerSet.delete(id);}});
    const run=expr=>vm.runInContext(expr,context);
    vm.runInContext(fs.readFileSync(path.join(__dirname,"app.js"),"utf8"),context,{filename:"app.js"});
    const settled=()=>waitFor(()=>run("state!==null && !inFlight"),"frontend request");
    const state=()=>JSON.parse(run("JSON.stringify(state)"));
    const click=async id=>{await $(id).emit("click");await settled();};
    const delegate=async (action,id,capacity=null)=>{
      const btn={dataset:{action,id},closest:sel=>sel==="tr"?{querySelector:()=>({value:String(capacity),reportValidity:()=>true})}:btn};
      document.handlers.click({target:btn});
      await settled();
    };
    await settled();
    assert.equal($("m-running").textContent,5);
    assert.equal($("m-waiting").textContent,1);
    assert.match($("nodes-body").innerHTML,/A04/);
    assert.match($("tasks-body").innerHTML,/T004/);
    writeSvg("p4_topology_initial.svg");
    console.log("初始演示：6 请求，5 执行、1 等待；实际 app.js 输出 SVG 与任务表。");

    await click("reset-button");
    assert.equal(state().metrics.submitted,0);
    $("skill").value="math";$("duration").value="24";$("target").value="";$("deps").value="";
    await $("task-form").emit("submit");await settled();
    const first=state().snapshot.active.T001;
    assert(first);
    assert.match($("task-detail").innerHTML,/选路依据/);
    assert.match($("task-detail").innerHTML,/能力不匹配/);
    assert.match($("task-detail").innerHTML,/综合分/);
    assert.match($("task-detail").innerHTML,/加权分项/);
    await click("discover-button");
    assert.match($("discovery-result").innerHTML,/A01、A02/);
    await click("step-button");
    assert.equal(state().time,1);
    await delegate("offline",first);
    assert(!$("discovery-result").innerHTML.includes(first));
    assert.match($("discovery-result").innerHTML,/实时匹配/);
    const second=state().snapshot.active.T001;
    assert(second && second!==first);
    assert.match($("task-detail").innerHTML,/中断/);
    assert.match($("task-detail").innerHTML,new RegExp(second));
    writeSvg("p4_topology_failover.svg");
    console.log("故障改路：T001",first,"→",second,"；真实 SVG 已更新。");
    for(let i=0;i<6&&state().metrics.success!==1;i++)await click("next-button");
    assert.equal(state().metrics.success,1);
    assert.equal($("next-button").disabled,true);
    assert.equal(state().next_event_time,null);
    assert.match($("task-detail").innerHTML,/离线/);
    assert.equal(state().tasks[0].attempts.length,2);
    assert.equal(state().metrics.cost,state().tasks[0].attempts.reduce((sum,a)=>sum+a.cost,0));
    assert.match($("events").innerHTML,/旧回执已丢弃/);
    console.log("结果交付：仅一次 result，2 次派发，费用",state().metrics.cost,"；旧回执记录。");

    await delegate("recover",first);
    assert(state().snapshot.online.includes(first));
    await delegate("capacity",first,3);
    assert.equal(state().nodes.find(n=>n.id===first).capacity,3);
    await click("toggle-node-form");
    assert.equal($("node-form").hidden,false);
    $("node-id").value="A05";$("node-skills").value="diagram";
    $("node-capacity").value="1";$("node-delay").value="2";$("node-cost").value="1";
    await $("node-form").emit("submit");await settled();
    assert(state().snapshot.online.includes("A05"));
    $("skill").value="diagram";$("target").value="A05";
    await click("discover-button");
    assert.match($("discovery-result").innerHTML,/A05/);
    await $("task-form").emit("submit");await settled();
    assert.equal(state().snapshot.active.T002,"A05");
    await delegate("cancel","T002");
    assert.equal(state().tasks[1].status,"cancelled");
    $("mode").value="least_load";$("mode").emit("change");await settled();
    assert.equal(state().mode,"least_load");
    assert.match($("policy-note").textContent,/Least Load.*下次调度/);
    await click("workflow-button");
    assert.equal(state().metrics.submitted,6);
    assert.equal(state().metrics.waiting,3);
    assert.equal(($("dag-view").innerHTML.match(/data-action="dag-task"/g)||[]).length,4);
    const beforeCompare=state();
    await click("compare-button");
    assert.equal($("comparison").hidden,false);
    assert.match($("compare-results").innerHTML,/Static.*Random.*Round Robin.*Least Load.*Custom/s);
    assert.deepEqual(state(),beforeCompare);
    $("task-filter").value="waiting";$("task-filter").emit("change");
    assert.equal(($("tasks-body").innerHTML.match(/data-task-id=/g)||[]).length,3);
    $("task-filter").value="all";$("task-filter").emit("change");
    await click("play-button");
    await waitFor(()=>run("state.metrics.running+state.metrics.waiting===0 && !inFlight"),"auto playback completion");
    assert.equal(state().metrics.success,5);
    assert.equal(run("playback"),null);
    const exported=await(await fetch(base+"/api/export")).json();
    assert.equal(exported.log_count,exported.logs.length);
    assert.equal(exported.metrics.success,5);
    assert.deepEqual(exported.snapshot.active,{});
    fs.writeFileSync(path.join(evidence,"p4_frontend_session.json"),JSON.stringify(exported,null,2)+"\n","utf8");
    console.log("恢复、改容、注册、目标派发、取消、策略切换、协作、筛选、自动推进、导出：全部通过。");
    await click("workflow-button");
    await delegate("cancel","T007");
    assert.match($("dag-note").textContent,/T007 已取消/);
    await delegate("dag-task","T010");
    assert.match($("task-detail").innerHTML,/T007 已取消/);
    console.log("动态服务发现、策略生效提示、五策略重放、依赖图和根因追踪通过。");
    await click("demo-button");
    await delegate("offline","A02");
    const row=()=>$("tasks-body").innerHTML.split('data-task-id="T001"')[1].split("</tr>")[0];
    assert.match(row(),/等待中/);
    assert.match(row(),/<td>—<\/td>/);
    assert(!row().includes("A02"));
    assert.match($("task-detail").innerHTML,/A02 · 第 1 次/);
    await click("next-button");
    await click("next-button");
    assert.match(row(),/<td>A01<\/td>/);
    console.log("重新排队清空当前节点，保留中断记录，再派发显示新节点。");
    console.log("P4 前端逻辑测试通过（DOM 桩 + 真实 HTTP 后端；不代表浏览器排版及截图验收）。");
  }finally{
    for(const id of timerSet)clearInterval(id);
    child.kill();
    if(stderr)console.error(stderr);
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});

