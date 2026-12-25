(() => {
"use strict"
const $=id=>document.getElementById(id)
const icons={
 switch:'M3 6h4c4 0 6 12 10 12h4m-4-4 4 4-4 4M3 18h4c1.4 0 2.4-1.4 3.4-3M14 9c1-2 2-3 3-3h4m-4-4 4 4-4 4',
 save:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 reset:'M4 11a8 8 0 1 1 2 7M4 4v7h7',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
 layers:'M2 7 12 2l10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
 step:'M5 4v16l12-8ZM20 4v16',play:'M6 4v16l13-8Z',pause:'M8 5v14M16 5v14',
 net:'M9 3h6v6H9zM2 16h6v5H2zM16 16h6v5h-6zM12 9v4H5v3m7-3h7v3',
 client:'M3 4h18v13H3zM8 21h8m-4-4v4M7 8l3 2.5L7 13m6 0h4',
 send:'m3 10 18-7-7 18-3-8Zm8 3L21 3',
 info:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 11v5m0-9v.8',
 plus:'M5 12h14M12 5v14',
 arrow:'M4 12h16m-6-6 6 6-6 6',
 servers:'M3 4h18v6H3zM3 14h18v6H3zM7 7h1m-1 10h1',
 pulse:'M2 12h5l3-9 4 18 3-9h5',
 queue:'M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5',
 check:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0m-13 0 3 3 5-6',
 coins:'M4 6a8 3 0 1 0 16 0A8 3 0 1 0 4 6M4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0'
}
const icon=k=>'<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="'+icons[k]+'"/></svg>'
document.querySelectorAll('[data-i]').forEach(el=>el.innerHTML=icon(el.dataset.i))
const types={math:'数学',text:'文本',image:'图像'}
const names={run:'执行中',wait:'排队中',result:'已交付',expire:'已超时',reject:'已拒绝',cancelled:'已取消'}
const policies={static:'在可用节点中选择编号最小的节点',random:'用种子 42 初始化随机数，从可用节点中抽取',round_robin:'按节点编号排序，每次成功轮询派发后游标加一',least_load:'选择占用比例最低的节点，并列时按节点编号',custom:'优先选择预计能按时完成的节点，综合时延、费用和负载评分'}
const hints={
 demo:'点击节点字母可调容量，右侧开关控制上下线。点击任务编号查看选路。',queue:'初始时 A、B 各有一个并发位。增加节点容量或取消执行中的任务，观察等待队列及资源占用的变化。',
 join:'T1 完成后，T2 和 T3 可以并行。T4 必须等待两个分支全部成功。',
 timeout:'第 4 秒 T1 到期，T2 接替。查看事件日志中的同刻回执。',
 empty:'选择服务能力并发起请求。点击节点字母更改容量，开关可切换在线状态。'
}
let state, activeTab='all',timer=null,locked=false,toastHandle
function tip(t){$('toast').textContent=t;$('toast').style.display='block';clearTimeout(toastHandle);toastHandle=setTimeout(()=>$('toast').style.display='none',3000)}
function playLabel(){
 $('play').innerHTML=icon(timer?'pause':'play')+(timer?'暂停运行':'自动运行')
}
function pause(){clearInterval(timer);timer=null;playLabel()}
function call(data){
 if(locked)return Promise.resolve(false)
 locked=true
 return fetch(data?'/control':'/state',data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'})
 .then(async res=>{
   if(!res.ok){const e=await res.json().catch(()=>({}));throw Error(e.error||'连接失败，请检查终端')}
   state=await res.json()
   $('link').innerHTML='<i></i>本地仿真';$('link').className='live'
   if(timer&&!state.pending&&!state.snapshot.waiting.length&&!Object.keys(state.snapshot.active).length)pause()
   render();return true
 }).catch(e=>{
   pause();tip(e.message)
   if(e instanceof TypeError){$('link').className='live err';$('link').innerHTML='<i></i>连接中断'}
   return false
 }).finally(()=>locked=false)
}
function isOnline(id){return state.snapshot.online.includes(id)}
function status(j){return j.result||(state.snapshot.waiting.includes(j.id)?'wait':'run')}
function busy(id){return Object.values(state.snapshot.active).filter(x=>x===id).length}
function render(){
 const s=state.snapshot, jobs=state.jobs, done=jobs.filter(j=>j.result==='result').length
 $('time').textContent=state.time+' s'
 $('scene').value=state.scene;$('mode').value=state.mode
 $('netmode').textContent=state.mode;$('reqinfo').textContent=jobs.length+' 个请求'
 const count=Object.keys(s.active).length
 const finished=jobs.filter(j=>j.result==='result')
 const avg=done?(finished.reduce((v,j)=>v+j.end-j.arrival,0)/done).toFixed(2)+' s':'—'
 $('summary').textContent='已交付平均时延 '+avg+'　·　单位成功成本 '+(done?(state.cost/done).toFixed(2):'—')
 const stats=[['servers','在线节点',s.online.length+'<span> / 4</span>'],['pulse','执行中',count],['queue','等待中',s.waiting.length],['check','已交付',done+'<span> / '+jobs.length+'</span>'],['coins','累计费用',state.cost]]
 $('metrics').innerHTML=stats.map(([i,l,n])=>'<div class="metric"><div class="ico">'+icon(i)+'</div><div><small>'+l+'</small><b>'+n+'</b></div></div>').join('')
 $('hint').textContent=state.scene==='fault'?
 (state.time<=3&&isOnline('A')?'前进到第 3 秒，关闭 A 的开关，观察 T1 改派至 B。':'查看第 5 秒 A 的旧回执及第 7 秒 B 的有效回执。点击事件查看原始动作。'):hints[state.scene]
 $('nodes').innerHTML=Object.values(state.nodes).map(a=>{
   const id=a.id, up=isOnline(id), n=busy(id), ids=Object.keys(s.active).filter(t=>s.active[t]===id)
   return '<div id="node'+id+'" class="node '+(!up?'off':n?'busy':'')+'">'+
    '<button class="nodeId" data-node="'+id+'" title="查看节点 '+id+' 并调整容量">'+id+'</button>'+
    '<div class="nodeMain" data-node="'+id+'"><b>'+a.skills.map(x=>types[x]).join(' · ')+'</b><small>'+(up?a.delay+' s · 费用 '+a.cost:'已离线')+'</small></div>'+
    '<div class="load" title="'+(ids.join('、')||'无执行任务')+'">'+n+' / '+a.capacity+'<div>'+
    Array.from({length:a.capacity},(_,i)=>'<i class="'+(i<n?'full':'')+'"></i>').join('')+'</div></div>'+
    '<button role="switch" aria-checked="'+up+'" aria-label="节点 '+id+' 在线" class="toggle" title="'+(up?'下线':'上线')+' '+id+'" data-toggle="'+id+'"></button></div>'
 }).join('')
 renderJobs()
 $('logs').innerHTML=state.logs.map((entry,i)=>{
   const e=entry.event, a=entry.actions
   let tone='go', msg=''
   if(e.type==='register') msg=e.agent.id+' 注册 · 容量 '+e.agent.capacity
   if(e.type==='offline'){msg=e.id+' 下线';tone='bad'}
   if(e.type==='request'&&!a.length){msg=e.task.id+' 进入等待队列';tone='bad'}
   if(e.type==='done'&&!a.some(k=>k[0]==='result'&&k[1]===e.id)){msg='忽略 '+e.agent+' 的旧回执 '+e.id;tone='bad'}
   a.forEach(([op,id,aid])=>{
     if(msg)msg+=' · '
     if(op==='start'){msg+=id+' → '+aid+' 派发';return}
     tone=op==='result'?'good':'bad';msg+=id+' '+names[op]
   })
   return '<button class="logline" data-log="'+i+'"><time>'+e.time+' s</time><span class="dot '+tone+'"></span>'+msg+'</button>'
 }).join('')
 targets()
 draw()
}
function renderJobs(){
 const list=state.jobs.filter(j=>activeTab==='all'||(activeTab==='end'?j.result:status(j)===activeTab))
 $('jobs').innerHTML=list.map(j=>{
   const st=status(j),path=j.routes.map(r=>r.node).join(' → ')||'—'
   return '<tr><td><button class="textBtn" data-job="'+j.id+'">'+j.id+'</button></td><td>'+types[j.skill]+'</td><td><span class="badge '+st+'">'+names[st]+'</span></td><td>'+path+'</td><td>'+j.deadline+' s</td><td>'+j.cost+'</td><td>'+(j.result?'<button class="textBtn" data-job="'+j.id+'">详情</button>':'<button class="textBtn" data-cancel="'+j.id+'">取消</button>')+'</td></tr>'
 }).join('')||'<tr><td class="empty" colspan="7">暂无对应任务</td></tr>'
}
function targets(){
 const target=$('target'),prev=target.value
 const skill=$('form').elements.skill.value
 const html='<option value="">自动匹配</option>'+Object.values(state.nodes).filter(n=>n.skills.includes(skill)).map(n=>'<option value="'+n.id+'">节点 '+n.id+(isOnline(n.id)?'':'（离线）')+'</option>').join('')
 if(html!==target.innerHTML){
  target.innerHTML=html
  if([...target.options].some(o=>o.value===prev))target.value=prev
 }
}
function draw(){
 if(!state)return
 const rect=$('map').getBoundingClientRect()
 const box=el=>{const b=el.getBoundingClientRect();return {l:b.left-rect.left,r:b.right-rect.left,x:b.left-rect.left+b.width/2,y:b.top-rect.top+b.height/2,t:b.top-rect.top,b:b.bottom-rect.top}}
 const c=box($('client').querySelector('.device')),s=box($('switch').querySelector('.device'))
 let html=''
 function wire(d,up,on){
   let col=!up?'#ac747e':on?'#42dec6':'#547298'
   html+='<path d="'+d+'" fill="none" stroke="'+col+'" stroke-width="'+(on?2:1.5)+'" '+(!up?'stroke-dasharray="5 5"':'')+'/>'
   if(on)html+='<g class="packet"><circle r="6" fill="#57edd8" opacity=".25"/><circle r="3" fill="#c3fff4"/><animateMotion dur="2s" repeatCount="indefinite" path="'+d+'"/></g>'
 }
 const lines=state.snapshot.active
 wire(c.r>=s.l?'M'+c.x+','+(c.b+27)+' L'+s.x+','+s.t:'M'+c.r+','+c.y+' L'+s.l+','+s.y,true,!!Object.keys(lines).length)
 for(const id of Object.keys(state.nodes)){
   const b=box($('node'+id)),dx=(b.l-s.r)*.45
   const tasks=Object.keys(lines).filter(t=>lines[t]===id)
   const path='M'+s.r+','+s.y+' C'+(s.r+dx)+','+s.y+' '+(b.l-dx)+','+b.y+' '+b.l+','+b.y
   wire(path,isOnline(id),tasks.length)
   if(tasks.length&&b.l-s.r>95){
     const label=tasks[0]+(tasks.length>1?' +'+(tasks.length-1):'')
     const width=label.length*7+17
     html+='<g transform="translate('+(b.l-12-width/2)+' '+(b.y-16)+')"><rect x="'+(-width/2)+'" y="-10" width="'+width+'" height="20" rx="5" fill="#143e4b"/><text y="4" text-anchor="middle" fill="#80f7de" font-family="Consolas,monospace" font-size="12">'+label+'</text></g>'
   }
 }
 $('wires').innerHTML=html
}
function show(title,html){
 pause();$('modalTitle').textContent=title;$('details').innerHTML=html;$('modal').showModal()
}
function raw(title,obj){show(title,'<pre></pre>');$('details').firstChild.textContent=JSON.stringify(obj,null,2)}
function nodeInfo(id){
 const n=state.nodes[id], rows=Object.keys(state.snapshot.active).filter(t=>state.snapshot.active[t]===id)
 let html='<p>'+n.skills.join(' / ')+' · 时延 '+n.delay+' 秒 · 每次派发费用 '+n.cost+'</p><p>执行任务　'+(rows.join('、')||'无')+'</p>'
 if(isOnline(id)){
   html+='<label>并发容量<select id="capacity">'+[1,2,3,4,5,6].map(i=>'<option '+(n.capacity===i?'selected ':'')+(rows.length>i?'disabled':'')+'>'+i+'</option>').join('')+'</select></label><button class="primary" id="apply">更新容量</button>'
 }else html+='<p>节点已离线。使用拓扑中的开关恢复上线。</p>'
 show('节点 '+id,html)
 if($('apply'))$('apply').onclick=async()=>{const ok=await call({op:'capacity',id,capacity:Number($('capacity').value)});if(ok)$('modal').close()}
}
function jobInfo(id){
 const j=state.jobs.find(j=>j.id===id)
 let html='<p>'+types[j.skill]+' · '+names[status(j)]+' · 费用 '+j.cost+'</p><p>到达 '+j.arrival+' s　截止 '+j.deadline+' s　结束 '+(j.end===null?'—':j.end+' s')+'</p><p>指定目标　'+(j.target||'自动匹配')+'　前驱　'+(j.deps.join('、')||'无')+'</p>'
 for(const r of j.routes)html+='<hr><p><b>'+r.start+' s　交换机 → '+r.node+'</b>　预计 '+r.due+' s 返回</p><p>'+r.mode+' · '+policies[r.mode]+'。本次费用 '+r.cost+'。</p>'
 if(!j.routes.length)html+='<p>'+(j.result==='reject'?'无匹配的在线节点':'尚未派发')+'</p>'
 show('任务 '+id+' · 选路记录',html)
}
function setTab(tab){
 activeTab=tab
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('chosen',b.dataset.tab===tab))
 if(state)renderJobs()
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-node],[data-toggle],[data-job],[data-cancel],[data-tab],[data-log]')
 if(!el||!state||locked)return
 const d=el.dataset
 if(d.node)nodeInfo(d.node)
 if(d.toggle)await call({op:isOnline(d.toggle)?'offline':'online',id:d.toggle})
 if(d.job)jobInfo(d.job)
 if(d.cancel)await call({op:'cancel',id:d.cancel})
 if(d.tab)setTab(d.tab)
 if(d.log!=null)raw('事件、返回动作及快照',state.logs[d.log])
})
$('form').onsubmit=async e=>{
 e.preventDefault()
 const count=Number($('count').value)
 const ok=await call({op:'submit',count,ttl:Number($('ttl').value),target:$('target').value||null,skill:$('form').elements.skill.value})
 if(ok){setTab('all');const box=$('jobs').closest('.scroll');box.scrollTop=box.scrollHeight;tip('已处理 '+count+' 个请求 · '+state.jobs.at(-1).id+' '+names[status(state.jobs.at(-1))])}
}
document.querySelectorAll('input[name="skill"]').forEach(r=>r.onchange=targets)
$('play').onclick=()=>{
 if(timer){pause();return}
 if(!state||(!state.pending&&!state.snapshot.waiting.length)){tip('请先发起请求');return}
 timer=setInterval(()=>call({op:'advance'}),1000);playLabel()
}
$('step').onclick=()=>{pause();call({op:'advance'})}
$('mode').onchange=async()=>{if(await call({op:'mode',mode:$('mode').value}))tip('新策略从下一次派发开始生效')}
function restart(scene,mode){
 pause();setTab('all');$('form').reset();$('target').value='';call({op:'reset',scene,mode})
}
$('scene').onchange=()=>restart($('scene').value,$('scene').value==='demo'?'custom':'static')
$('reset').onclick=()=>restart(state.scene,state.scene==='fault'?'static':state.mode)
$('close').onclick=()=>$('modal').close()
$('raw').onclick=()=>raw('Switch.snapshot()',state.snapshot)
new ResizeObserver(draw).observe($('map'))
playLabel();call()

})()
