"use strict";
const $ = id => document.getElementById(id);
const labels = {running:"执行中",waiting:"等待中",success:"已交付",expired:"已超时",
  rejected:"已拒绝",cancelled:"已取消",interrupted:"中断"};
const modeLabels = {custom:"Custom",static:"Static",random:"Random",
  round_robin:"Round Robin",least_load:"Least Load"};
const eventNames = {register:"节点注册",offline:"节点下线",discover:"服务发现",
  request:"任务请求",done:"执行回执",cancel:"取消任务",tick:"截止检查",
  discarded_done:"旧回执已丢弃",mode:"切换策略",offline_config:"离线容量配置"};
const actionNames = {start:"派发",result:"成功交付",expire:"到期释放",reject:"拒绝",
  cancelled:"取消确认",found:"匹配节点"};
const escapeHTML = s => String(s ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const short = (s,len) => { const a=Array.from(String(s)); return a.length>len ? a.slice(0,len-1).join("")+"…" : a.join(""); };
const fmt = (value,digits=1) => value === null || value === undefined ? "—" : Number(value).toFixed(digits);
const percent = v => v === null || v === undefined ? "—" : (100*v).toFixed(1)+"%";
let state = null, inFlight = false, playback=null, selectedTask=null;

function notify(message,error=false){
  const el=$("message");
  el.textContent=message;
  el.hidden=!message;
  el.classList.toggle("error",error);
}
function stopPlayback(){
  if(playback!==null)clearInterval(playback);
  playback=null;
  $("play-button").textContent="▶ 自动推进";
}
async function post(action, extra={}, quiet=false) {
  if(inFlight){ if(!quiet)notify("上一项操作正在处理，请稍候。"); return false; }
  inFlight=true;
  if(!quiet)notify("");
  try{
    const res=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({action,...extra})});
    const data=await res.json();
    if(!res.ok)throw new Error(data.error||"操作失败");
    state=data;
    if(action==="demo"||action==="reset"){
      selectedTask=null;dagRoot=null;comparison=null;$("comparison").hidden=true;
    }
    if(action==="workflow"){dagRoot=null;selectedTask=state.tasks.at(-4).id;}
    if(action==="request")selectedTask=state.tasks.at(-1)?.id;
    render();
    if(playback!==null && state.metrics.running+state.metrics.waiting===0)stopPlayback();
    return true;
  }catch(err){
    notify(err.message||"无法连接本地仿真引擎",true);
    stopPlayback();
    return false;
  }finally{inFlight=false;}
}
async function loadState(){
  try{
    const res=await fetch("/api/state");
    if(!res.ok)throw new Error("无法读取仿真状态");
    state=await res.json();
    render();
  }catch(e){notify(e.message,true);}
}

function render(){
  const m=state.metrics;
  $("clock").innerHTML=escapeHTML(String(state.time).padStart(3,"0"))+" <span>s</span>";
  $("m-submitted").textContent=m.submitted;
  $("m-running").textContent=m.running;
  $("m-waiting").textContent=m.waiting;
  $("m-success").textContent=m.success;
  $("m-cost").textContent=m.cost;
  $("m-delay").textContent=fmt(m.mean_delay);
  $("m-utilization").textContent="有效容量利用率 "+percent(m.utilization);
  $("m-rate").textContent="按时完成率 "+percent(m.completion_rate);
  $("m-cost-success").textContent="单位成功成本 "+fmt(m.cost_per_success,2);
  $("mode").value=state.mode;
  $("next-button").disabled=state.next_event_time===null;
  renderTopology();
  renderOptions();
  renderNodes();
  renderTasks();
  $("policy-note").textContent=modeLabels[state.mode]+" · 新请求立即使用。切换本身不触发重排，等待任务在下次调度时使用新策略，执行中任务不迁移。";
  renderDag();
  renderComparison();
  renderDiscovery();
  renderEvents();
}

function renderOptions(){
  const skills=[...new Set(state.nodes.flatMap(n=>n.skills))].sort();
  $("skill-options").replaceChildren(...skills.map(s=>{
    const option=document.createElement("option");option.value=s;return option;
  }));
  const target=$("target"), prev=target.value;
  const opts=[new Option("自动选路",""),...state.nodes.map(n=>new Option(n.id+(n.online?"":"（离线）"),n.id))];
  target.replaceChildren(...opts);
  if(opts.some(x=>x.value===prev))target.value=prev;
}

let dagRoot=null, comparison=null;
function failureText(t){
  return Object.entries(t.blocked_by||{}).map(([id,status])=>id+" "+labels[status]).join("、");
}
function renderDag(){

  const links=new Map();
  for(const t of state.tasks)for(const id of t.deps){
    if(!links.has(id))links.set(id,[]);
    if(!links.has(t.id))links.set(t.id,[]);
    links.get(id).push(t.id);
    links.get(t.id).push(id);
  }
  $("dag-panel").hidden=!links.size;
  if(!links.size){dagRoot=null;return;}
  const seen=new Set(), groups=[];
  for(const t of state.tasks){
    if(!links.has(t.id)||seen.has(t.id))continue;
    const group=[t.id];
    seen.add(t.id);
    for(const id of group)for(const near of links.get(id)){
      if(!seen.has(near)){seen.add(near);group.push(near);}
    }
    groups.push(group);
  }
  const group=groups.find(g=>g.includes(dagRoot))||groups.at(-1);
  dagRoot=group[0];
  const picker=$("dag-choice");
  picker.replaceChildren(...groups.map(g=>new Option(g[0]+" · "+g.length+" 个任务",g[0])));
  picker.value=dagRoot;
  const members=new Set(group), levels=[], depths=new Map();
  for(const t of state.tasks)if(members.has(t.id)){
    const level=t.deps.length?1+Math.max(...t.deps.map(id=>depths.get(id))):0;
    depths.set(t.id,level);
    (levels[level]??=[]).push(t);
  }
  const width=levels.length*200-36, height=Math.max(...levels.map(col=>col.length))*94;
  const pos=new Map(), cards=[], arrows=[], causes=new Set();
  levels.forEach((col,x)=>col.forEach((t,i)=>{
    const left=x*200, top=(height-col.length*94)/2+i*94+8;
    pos.set(t.id,{left,top});
    const failed=t.blocked_by&&t.status==="waiting";
    const reason=failureText(t);
    if(failed)causes.add(reason);
    const status=failed?"依赖失败":labels[t.status];
    cards.push(`<button type="button" class="dag-node ${failed?"blocked":t.status}" data-action="dag-task" data-id="${escapeHTML(t.id)}" style="left:${left}px;top:${top}px" title="${escapeHTML([t.id,t.skill,reason||status].join(" · "))}"><b>${escapeHTML(t.id)} · ${escapeHTML(t.skill)}</b><span>${status}</span><small>${escapeHTML(reason||t.current_agent||("截止 "+t.deadline+"s"))}</small></button>`);
    for(const parent of t.deps){
      const p=pos.get(parent), a=p.left+164, b=p.top+39, y=top+39;
      const color=t.blocked_by?"#b84b57":"#7296a4";
      arrows.push(`<path d="M${a} ${b} C${a+18} ${b} ${left-18} ${y} ${left-7} ${y}" stroke="${color}" fill="none" stroke-width="1.8"/><path d="M${left-9} ${y-4}l8 4-8 4Z" fill="${color}"/>`);
    }
  }));
  $("dag-view").innerHTML=`<div class="dag-stage" style="width:${width}px;height:${height}px"><svg width="${width}" height="${height}" aria-hidden="true">${arrows.join("")}</svg>${cards.join("")}</div>`;
  $("dag-note").textContent=causes.size?"依赖失败 · "+[...causes].join("、")+"。受影响任务无法派发，按协议保留至截止，也可手动取消。":"所有前驱成功后，后继任务才可派发。";
}
$("dag-choice").addEventListener("change",()=>{dagRoot=$("dag-choice").value;renderDag();});

function renderComparison(){
  $("compare-button").disabled=!state.tasks.length;
  if(!comparison)return;
  const rows=comparison.rows;
  const cell=(row,key,format)=>{
    const values=rows.map(r=>r[key]).filter(v=>v!==null);
    const best=key==="completion_rate"?Math.max(...values):Math.min(...values);
    const win=new Set(values).size>1&&row[key]===best;
    return `<td class="${win?"compare-best":""}">${format(row[key])}</td>`;
  };
  const body=rows.map(row=>`<tr><td>${modeLabels[row.mode]}</td><td>${row.success} / ${comparison.submitted}</td>
    ${cell(row,"completion_rate",percent)}${cell(row,"mean_delay",v=>fmt(v,2))}
    <td>${row.cost}</td>${cell(row,"cost_per_success",v=>fmt(v,2))}</tr>`).join("");
  const stale=comparison.log_count!==state.log_count;
  $("compare-results").innerHTML=`<div class="compare-info">${stale?"会话已更新，点击「对比五种策略」重新计算。":"本次共 "+comparison.submitted+" 个请求。五种策略各自从头运行至任务结束，当前会话保持不变。"}</div>
    <div class="table-scroll"><table><thead><tr><th>策略</th><th>成功 / 提交</th><th>完成率 ↑</th><th>平均时延（秒）↓</th><th>总费用</th><th>单位成功成本 ↓</th></tr></thead><tbody>${body}</tbody></table></div>
    <div class="compare-info">重放相同的请求、节点变更与取消操作，Random 种子为 42。时延只统计成功任务，费用包含重试。无成功任务时以 — 表示。绿色标出有差异的最优值。</div>`;
}
$("compare-button").addEventListener("click",async()=>{
  if(inFlight||!state?.tasks.length)return;
  stopPlayback();
  inFlight=true;
  const button=$("compare-button");
  button.disabled=true;button.textContent="正在对比…";
  try{
    const res=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"compare"})});
    const data=await res.json();
    if(!res.ok)throw new Error(data.error||"对比失败");
    comparison=data;
    $("comparison").hidden=false;
    renderComparison();
  }catch(err){notify(err.message,true);}
  finally{button.disabled=false;button.textContent="对比五种策略";inFlight=false;}
});
$("close-comparison").addEventListener("click",()=>{$("comparison").hidden=true;});

function renderDiscovery(){
  const d=state.latest_discovery;
  if(!d){
    $("discovery-result").innerHTML='<span class="dot muted-dot"></span>查询匹配能力的在线节点（包括忙节点）。';
  } else {
    $("discovery-result").innerHTML='<span class="dot '+(d.nodes.length?"online":"muted-dot")+'"></span><span><b>'+escapeHTML(d.skill)+'</b>'+(d.target?' → '+escapeHTML(d.target):'')+' · 实时匹配 t='+d.as_of+'s（含忙节点）<br>'+ (d.nodes.length ? escapeHTML(d.nodes.join("、")) : "未发现匹配节点")+'</span>';
  }
}

const NS="http://www.w3.org/2000/svg";
function svgEl(tag,attrs={},text){
  const el=document.createElementNS(NS,tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));
  if(text!==undefined)el.textContent=text;
  return el;
}
// 观察画布而非整个窗口，侧栏变化或缩放时仅重绘拓扑。
let compactTopology=false;
if(typeof ResizeObserver!=="undefined"){
  const observer=new ResizeObserver(([entry])=>{
    const compact=entry.contentRect.width<590;
    if(compact===compactTopology)return;
    compactTopology=compact;
    if(state)renderTopology();
  });
  observer.observe($("topology"));
}
function renderTopology(){
  const m=state.metrics,snap=state.snapshot;
  const compact=compactTopology;
  const rows=state.nodes, H=compact?190+rows.length*75:Math.max(300,rows.length*75+24);
  const svg=svgEl("svg",{viewBox:(compact?"0 0 400 ":"0 0 770 ")+H,role:"img","aria-label":"任务入口通过交换机连接所有节点"});
  const cy=compact?80:H/2, startX=compact?12:28, coreX=compact?201:266;
  const nodeX=compact?136:554, cardW=compact?250:190, rail=compact?55:498;
  const colors={active:"#087f82",idle:"#b1c7d4",offline:"#c66b75",ink:"#173b50",muted:"#647c8a"};
  const defs=svgEl("defs");
  for(const kind of ["active","idle","offline"]){
    const marker=svgEl("marker",{id:"arrow-"+kind,markerWidth:8,markerHeight:8,refX:6,refY:3,orient:"auto",markerUnits:"strokeWidth"});
    marker.append(svgEl("path",{d:"M0 0 L6 3 L0 6 Z",fill:colors[kind]}));defs.append(marker);
  }
  svg.append(defs);
  const text=(x,y,value,size=12,fill=colors.ink,opts={})=>svgEl("text",{x,y,fill,"font-size":size,...opts},String(value));
  const lineKind=m.running||m.waiting?"active":"idle";
  svg.append(svgEl("path",{d:`M ${startX+145} ${cy} H ${coreX-3}`,stroke:colors[lineKind],"stroke-width":3,fill:"none","marker-end":"url(#arrow-"+lineKind+")"}));
  const input=svgEl("g");
  input.append(svgEl("rect",{x:startX,y:cy-51,width:145,height:102,rx:12,fill:"#fff",stroke:"#c3d7e0","stroke-width":1.4}));
  input.append(svgEl("circle",{cx:startX+23,cy:cy-28,r:10,fill:"#e3f2f2"}));
  input.append(svgEl("path",{d:`M ${startX+19} ${cy-28} h 8 m -4 -4 v 8`,stroke:"#087f82","stroke-width":1.6,"stroke-linecap":"round"}));
  input.append(text(startX+40,cy-24,"任务入口",13,colors.ink,{"font-weight":700}));
  input.append(text(startX+14,cy+0,"已提交  "+m.submitted,11,colors.muted));
  input.append(text(startX+14,cy+23,"排队  "+m.waiting,17,m.waiting?"#a16a17":"#436273",{"font-weight":700}));
  svg.append(input);

  const core=svgEl("g");
  core.append(svgEl("rect",{x:coreX,y:cy-66,width:186,height:132,rx:13,fill:"#173b50",stroke:"#254e64","stroke-width":1.5}));
  core.append(svgEl("rect",{x:coreX+13,y:cy-49,width:160,height:24,rx:6,fill:"#285069"}));
  core.append(text(coreX+93,cy-33,"APPLICATION SWITCH",10,"#d8edf2",{"text-anchor":"middle","font-weight":"700","letter-spacing":1}));
  core.append(text(coreX+93,cy+0,"AgentSwitch",21,"#fff",{"text-anchor":"middle","font-weight":"750"}));
  core.append(text(coreX+93,cy+24,modeLabels[state.mode]+" · "+snap.online.length+" 在线",12,"#b4dfe1",{"text-anchor":"middle"}));
  core.append(text(coreX+93,cy+46,m.running+" 执行 / "+m.waiting+" 等待",11,"#b5c9d5",{"text-anchor":"middle"}));
  svg.append(core);
  const rowY=i=>compact?219+i*75:(H-((rows.length-1)*75+60))/2+30+i*75;
  if(rows.length){
    svg.append(svgEl("path",{d:compact?`M ${coreX+93} 146 V 168 H ${rail} V ${rowY(0)}`:`M 452 ${cy} H ${rail}`,stroke:colors[m.running?"active":"idle"],"stroke-width":2.7,fill:"none"}));
    svg.append(svgEl("path",{d:`M ${rail} ${rowY(0)} V ${rowY(rows.length-1)}`,stroke:colors.idle,"stroke-width":1.8,fill:"none"}));
  }
  rows.forEach((node,i)=>{
    const y=rowY(i);
    const active=Object.entries(snap.active).filter(([,id])=>id===node.id).map(([tid])=>tid);
    const kind=!node.online?"offline":active.length?"active":"idle";
    const stroke=colors[kind];
    // 真实会话决定链路颜色和任务标签；离线链路明确用虚线表示。
    const d=`M ${rail} ${y} H ${nodeX-5}`;
    svg.append(svgEl("path",{d,stroke,"stroke-width":kind==="active"?2.7:1.8,
      fill:"none","stroke-dasharray":kind==="offline"?"5 5":"none","marker-end":"url(#arrow-"+kind+")"}));
    if(active.length){
      const label=short(active[0]+(active.length>1?"+"+(active.length-1):""),8);
      svg.append(text(nodeX-6,y-13,label,compact?12:10,"#087f82",{"font-weight":700,"text-anchor":"end"}));
    }
    const g=svgEl("g",{"data-node":node.id});
    g.append(svgEl("title",{},node.id+" · "+(node.online?"在线":"离线")+" · "+node.skills.join(", ")+" · "+active.join(", ")));
    g.append(svgEl("rect",{x:nodeX,y:y-30,width:cardW,height:60,rx:9,
      fill:kind==="active"?"#eefaf8":kind==="offline"?"#fcf0f0":"#fff",
      stroke:kind==="active"?"#76c0b9":kind==="offline"?"#dfb5bc":"#c4d7e0","stroke-width":1.2}));
    g.append(svgEl("circle",{cx:nodeX+16,cy:y-12,r:4.3,fill:node.online?"#28a78a":"#c66b75"}));
    g.append(text(nodeX+26,y-8,short(node.id,15),13,colors.ink,{"font-weight":750}));
    g.append(text(nodeX+cardW-13,y-8,node.online?node.busy+"/"+node.capacity:"离线",12,kind==="offline"?"#a44651":node.busy>=node.capacity?"#a16a17":"#256a77",{"text-anchor":"end","font-weight":700}));
    g.append(text(nodeX+12,y+9,short(node.skills.join(" · "),compact?19:16),compact?12:10,colors.muted));
    g.append(svgEl("rect",{x:nodeX+12,y:y+18,width:cardW-24,height:4,rx:2,fill:"#dce8ed"}));
    if(node.online&&node.busy>0)g.append(svgEl("rect",{x:nodeX+12,y:y+18,width:(cardW-24)*Math.min(1,node.busy/node.capacity),height:4,rx:2,fill:kind==="active"?"#18a49a":"#afc7d4"}));
    svg.append(g);
  });
  $("topology").replaceChildren(svg);
  $("topology-summary").textContent=snap.online.length+" / "+rows.length+" 个节点在线 · "+m.running+" 条执行会话";
  $("topology-footer").textContent="快照已同步 · "+state.log_count+" 条事件";
  $("next-event-text").textContent=state.next_event_time===null?"无有效事件":"下一有效事件 t="+state.next_event_time+"s";
}

function renderNodes(){
  $("nodes-body").innerHTML=state.nodes.map(n=>{
    const percentUsed=100*n.busy/n.capacity;
    return `<tr data-node-id="${escapeHTML(n.id)}">
      <td class="node-id">${escapeHTML(n.id)}</td>
      <td><span class="badge ${n.online?"is-online":"is-offline"}">${n.online?"在线":"离线"}</span></td>
      <td>${n.skills.map(s=>'<span class="skill-tag">'+escapeHTML(s)+'</span>').join("")}</td>
      <td><div class="load-cell"><div class="load-bar ${percentUsed>=100?"full":""}"><span style="width:${Math.min(100,percentUsed)}%"></span></div><span>${n.busy}/${n.capacity}</span></div></td>
      <td>${n.delay} s</td><td>${n.cost}</td>
      <td><div class="cap-edit"><input type="number" aria-label="${escapeHTML(n.id)} 容量" value="${n.capacity}" min="1" max="16" class="capacity-input"><button class="button secondary small" data-action="capacity" data-id="${escapeHTML(n.id)}">应用</button></div></td>
      <td><button class="button small ${n.online?"danger":"restore"}" data-action="${n.online?"offline":"recover"}" data-id="${escapeHTML(n.id)}">${n.online?"下线":"恢复上线"}</button></td>
    </tr>`;
  }).join("");
}
function renderTasks(){
  const filter=$("task-filter").value;
  let tasks=state.tasks.filter(t=>filter==="all"||(filter==="terminal"?t.terminal!==null:t.status===filter));
  // 等待表按实际快照入队顺序排序；其余按提交顺序。
  if(filter==="waiting"){const order=state.snapshot.waiting;tasks.sort((a,b)=>order.indexOf(a.id)-order.indexOf(b.id));}
  if(!tasks.some(t=>t.id===selectedTask))selectedTask=tasks[0]?.id??null;
  $("tasks-body").innerHTML=tasks.length?tasks.map(t=>`<tr data-task-id="${escapeHTML(t.id)}" class="${t.id===selectedTask?"selected-task":""}">
      <td><button type="button" data-action="select-task" data-id="${escapeHTML(t.id)}" class="task-link">${escapeHTML(t.id)}</button></td>
      <td><span class="skill-tag">${escapeHTML(t.skill)}</span></td>
      <td><span class="badge ${t.status}">${t.blocked_by&&t.status==="waiting"?"依赖失败":labels[t.status]}</span></td>
      <td>${escapeHTML(t.current_agent||(t.status==="success"?t.attempts.at(-1)?.agent:"—"))}</td>
      <td>t=${t.deadline}s</td><td>${t.attempts.length}</td>
      <td>${t.terminal===null?'<button class="button danger small" data-action="cancel" data-id="'+escapeHTML(t.id)+'">取消</button>':"—"}</td>
    </tr>`).join(""):'<tr><td colspan="7" class="empty">当前没有符合条件的任务</td></tr>';
  $("queue-summary").textContent="点击任务编号查看选路依据 · 等待顺序："+(state.snapshot.waiting.length?state.snapshot.waiting.join(" → "):"空");
  renderTaskDetail();
}
function routeCard(r, title, expanded){
  if(!r)return "";
  const pool=r.rows.filter(n=>!n.reason);
  const winner=pool.find(n=>n.id===r.chosen);
  const custom=r.mode==="custom";
  const rules={
    static:"按节点 ID 升序选第一个。",
    random:"在可用节点中等概率抽取，随机种子为 42。",
    least_load:"优先选择占用比例最低的节点，同分按 ID 升序。",
    round_robin:"按 ID 升序轮询。游标 "+r.cursor+"，本轮选择第 "+(r.cursor%Math.max(1,pool.length)+1)+" 个候选。",
    custom:"只比较能在截止前完成的节点，综合分最低者优先，同分按 ID 升序。"
  };
  let explanation=winner?rules[r.mode]:(pool.length?"当前条件预览，尚未派发。":"没有可用候选，排除原因见下表。");
  if(winner && custom){
    const runner=pool.filter(n=>n!==winner).sort((a,b)=>a.score-b.score)[0];
    explanation=(!runner?"仅此节点可用。":winner.score===runner.score?
      "最低分相同，按 ID 升序选中 "+escapeHTML(winner.id)+"。":
      "最低分 "+fmt(winner.score,5)+"，次低为 "+escapeHTML(runner.id)+" 的 "+fmt(runner.score,5)+"。")+explanation;
  }
  const rows=r.rows.map(n=>{
    const chosen=n===winner;
    return `<tr class="${chosen?"route-chosen":""}"><td>${escapeHTML(n.id)}</td>
      <td>${n.busy===undefined?"—":n.busy+"/"+n.capacity}</td>
      <td>${n.delay===undefined?"—":n.delay+"s / "+n.cost}</td>
      ${custom?"<td>"+fmt(n.score,5)+"</td>":""}
      <td>${chosen?"✓ 选中":escapeHTML(n.reason||"候选")}</td></tr>`;
  }).join("");
  const breakdown=custom&&pool.length?`<div class="score-note">加权分项依次为时延、费用、负载、公平性。权重为 ${r.weights.join(" / ")}。</div>
    ${pool.map(n=>`<div class="score-line"><b>${escapeHTML(n.id)}</b> ${n.parts.map(v=>fmt(v,5)).join(" + ")} ≈ ${fmt(n.score,5)}</div>`).join("")}
    <div class="score-note">时延除以剩余秒数，费用除以 4，负载取已占容量比例。公平项用累计派发时长加本次时长，除以容量，再按候选中的最大值归一化（分母至少为 1）。</div>`:"";
  return `<details class="route-card" ${expanded?"open":""}><summary>${title} · t=${r.time}s · ${modeLabels[r.mode]} ${winner?"→ "+escapeHTML(winner.id):""}</summary>
    <div class="route-body"><b>候选 ${pool.length} / ${r.rows.length} · 剩余 ${r.slack}s</b>　${explanation}
    <div class="table-scroll"><table><thead><tr><th>节点</th><th>占用</th><th>时延 / 费用</th>${custom?"<th>综合分 ↓</th>":""}<th>选路结果</th></tr></thead><tbody>${rows}</tbody></table></div>${breakdown}</div></details>`;
}

function renderRoutes(t){
  const cards=t.attempts.map((a,i)=>routeCard(a.route,"第 "+(i+1)+" 次派发",!t.route&&i===t.attempts.length-1));
  if(t.route)cards.push(routeCard(t.route,t.status==="waiting"?"当前等待条件":"请求被拒绝",true));
  return cards.length?'<h3 class="route-heading">选路依据</h3>'+cards.reverse().join(""):"";
}


function renderTaskDetail(){
  const t=state.tasks.find(x=>x.id===selectedTask);
  if(!t){$("task-detail").innerHTML='<span class="muted">选择任务，查看实际派发路径与回执。</span>';return;}
  const dependency=t.deps.length?" · 前驱 "+escapeHTML(t.deps.join(", ")):"";
  const target=t.target?" · 指定 "+escapeHTML(t.target):"";
  const result=t.end===null?"":" · 结束 t="+t.end+"s";
  const chain=t.attempts.map((a,i)=>`<span class="attempt ${a.status==="interrupted"?"interrupted":""}"><b>${escapeHTML(a.agent)} · 第 ${i+1} 次</b><span>t=${a.start}s → ${a.end===null?"预计 "+a.finish:a.end}s</span><span>${labels[a.status]||a.status} · 费用 ${a.cost}</span></span>`).join('<span aria-hidden="true" style="color:#8ba2ad">→</span>');
  $("task-detail").innerHTML=`<div class="task-detail-title">${escapeHTML(t.id)} · ${labels[t.status]} · 总费用 ${t.total_cost}</div><div class="muted">到达 t=${t.arrival}s · 截止 t=${t.deadline}s${dependency}${target}${result}</div>${t.blocked_by?'<div class="dependency-warning">前驱失败 · '+escapeHTML(failureText(t))+(t.status==="waiting"?"。无法派发，等待截止或手动取消。":"。")+'</div>':""}<div class="attempt-chain">${chain||'<span class="muted">尚未派发</span>'}</div>${renderRoutes(t)}`;
}
function renderEvents(){
  $("log-count").textContent=state.log_count+" 条 · 最新 120 条";
  $("events").innerHTML=state.logs.slice().reverse().map(log=>{
    const ev=log.event, kind=ev.type; let msg="";
    if(kind==="register")msg=ev.agent.id+" · "+ev.agent.skills.join(", ")+" · 容量 "+ev.agent.capacity;
    else if(kind==="request")msg=ev.task.id+" · "+ev.task.skill+" · deadline="+ev.task.deadline+(ev.task.deps.length?" · deps="+ev.task.deps.join(","):"");
    else if(kind==="done"||kind==="discarded_done")msg=ev.id+" ← "+ev.agent;
    else if(kind==="discover")msg=ev.skill+(ev.target?" → "+ev.target:"");
    else if(kind==="mode")msg=modeLabels[ev.mode];
    else msg=(ev.id??"")+(kind==="offline_config"?" · 容量 "+ev.capacity:"");
    if(log.reason)msg+=(msg?" · ":"")+log.reason;
    const cls=kind==="offline"||kind==="discarded_done"?"fault":log.actions.some(a=>a[0]==="start")?"route":log.actions.some(a=>a[0]==="result")?"complete":"";
    const actions=log.actions.length?log.actions.map(a=>escapeHTML(actionNames[a[0]]||a[0])+"  "+escapeHTML(a.slice(1).map(x=>Array.isArray(x)?x.join(", "):x).join(" → "))).join("\n"):"— 无动作";
    return `<article class="event-item ${cls}"><div class="event-head"><span class="event-time">t=${log.time}s</span><span class="event-label">${escapeHTML(eventNames[kind]||kind)}</span></div><div class="event-info">${escapeHTML(msg)}</div><div class="event-action">${actions}</div></article>`;
  }).join("")||'<div class="empty">暂无事件</div>';
}

$("task-form").addEventListener("submit",e=>{
  e.preventDefault();stopPlayback();
  post("request",{skill:$("skill").value,duration:Number($("duration").value),target:$("target").value||null,deps:$("deps").value.split(/[,，\s]+/).filter(Boolean)});
});
$("discover-button").addEventListener("click",()=>post("discover",{skill:$("skill").value,target:$("target").value||null}));
$("workflow-button").addEventListener("click",()=>{stopPlayback();post("workflow");});
$("mode").addEventListener("change",()=>{stopPlayback();post("mode",{mode:$("mode").value});});
$("step-button").addEventListener("click",()=>{stopPlayback();post("advance",{seconds:1});});
$("next-button").addEventListener("click",()=>{stopPlayback();post("next");});
$("play-button").addEventListener("click",()=>{
  if(playback!==null){stopPlayback();return;}
  if(!state||state.metrics.running+state.metrics.waiting===0){notify("没有未结束的任务，请先提交任务或载入演示。");return;}
  $("play-button").textContent="Ⅱ 暂停推进";
  playback=setInterval(()=>post("advance",{seconds:1},true),650);
  post("advance",{seconds:1},true);
});
$("demo-button").addEventListener("click",()=>{stopPlayback();post("demo");});
$("reset-button").addEventListener("click",()=>{stopPlayback();post("reset");});
$("toggle-node-form").addEventListener("click",()=>{
  const f=$("node-form");f.hidden=!f.hidden;
  $("toggle-node-form").setAttribute("aria-expanded",String(!f.hidden));
});
$("node-form").addEventListener("submit",async e=>{
  e.preventDefault();stopPlayback();
  const ok=await post("register",{node:{id:$("node-id").value.trim(),skills:$("node-skills").value.split(/[,，]/).map(x=>x.trim()).filter(Boolean),capacity:Number($("node-capacity").value),delay:Number($("node-delay").value),cost:Number($("node-cost").value)}});
  if(ok){$("node-form").hidden=true;$("toggle-node-form").setAttribute("aria-expanded","false");}
});
$("task-filter").addEventListener("change",renderTasks);
document.addEventListener("click",e=>{
  const button=e.target.closest("button[data-action]");
  if(!button)return;
  const action=button.dataset.action,id=button.dataset.id;
  if(action==="dag-task"){
    $("task-filter").value="all";selectedTask=id;renderTasks();
    $("task-detail").scrollIntoView?.({block:"center"});return;
  }
  if(action==="select-task"){selectedTask=id;renderTasks();return;}
  stopPlayback();
  if(action==="capacity"){
    const input=button.closest("tr").querySelector(".capacity-input");
    if(!input.reportValidity())return;
    post(action,{id,capacity:Number(input.value)});
  }else post(action,{id});
});
loadState();
