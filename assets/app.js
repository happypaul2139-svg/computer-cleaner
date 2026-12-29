'use strict';
const $=id=>document.getElementById(id), token=location.hash.slice(1);
let data={}, selected=new Set(), groups=[], only=false, ticket, busy=false;
const fmt=n=>{
 if(n==null)return '暂时无法估算';
 let i=0;
 while(n>=1000&&i<5){i++;n/=1000}
 return n.toLocaleString('zh-CN',{maximumFractionDigits:2})+' '+['B','KB','MB','GB','TB','PB'][i]
};
const sum=rs=>rs.reduce((n,r)=>n+r.size,0);
function bytes(items){
 let total=0;
 const families=new Map();
 for(const r of items){
  if(r.unknown||r.private==null)return null;
  total+=r.private;
  for(const [id,refs,amount] of r.shared||[]){
   const f=families.get(id)||{refs,count:0,amount};
   if(f.refs!==refs||f.amount!==amount||++f.count>refs)return null;
   families.set(id,f)
  }
 }
 for(const f of families.values())if(f.count===f.refs)total+=f.amount;
 return total
}
function estimate(items){
 const n=bytes(items);
 if(n==null)return '暂时无法估算';
 if(!n)return '0 B';
 return n<1e6?'不足 1 MB':'约 '+fmt(n)
}
const labels={
 '崩溃日志':'软件崩溃记录','崩溃转储':'软件崩溃记录','下载的诊断日志':'软件运行日志',
 '微信历史备份':'微信聊天记录备份','设备备份':'手机和平板备份','历史清理副本':'历史清理备份',
 '渲染与预览':'视频渲染与预览','安装包':'软件安装包','重复包':'重复的安装包和压缩包',
 '重复下载文件':'重复下载的文件'
};
const recommended=new Set(['软件崩溃记录','软件安装包','重复下载的文件','重复的安装包和压缩包']);
const tips={
 '软件崩溃记录':['软件异常退出时留下的故障记录。','如果不需要排查以前的故障，可以清理。'],
 '软件运行日志':['下载到电脑上的软件运行记录。','仍需排查故障或留档时，请保留。'],
 '软件安装包':['用来安装或升级软件的文件。','确认已安装且无需离线重装后，可以清理。'],
 '微信聊天记录备份':['用来把以前备份到电脑的聊天记录恢复到手机。','如果没有其他可用备份，删掉后可能无法恢复这些聊天记录。拿不准就先保留。'],
 '手机和平板备份':['用于在换机或重置设备后恢复数据。','没有其他可用备份时，请保留。清理前先结束设备同步。'],
 '历史清理备份':['以前清理电脑时留存的文件副本。','原文件可能已经删除，请确认不再需要恢复。'],
 '视频渲染与预览':['看起来是制作视频时生成的画面或预览文件。','先确认可以重新生成，避免误删唯一的成片。'],
 '项目素材':['制作项目用到的图片、视频或设计文件。','移走后，原项目可能缺少素材或无法导出。'],
 '照片与图像':['包括照片、截图和其他图片。','可能是唯一的原图，请展开核对后再选择。'],
 '文档与表格':['包括文档、表格和笔记。','请确认不再需要，或已在别处保存。'],
 '视频':['包括拍摄的原片和制作好的视频。','请先确认没有剪辑项目还在使用。'],
 '压缩包':['把一个或多个文件打包保存的归档。','先确认已完整解压，或另有副本。']
};
function nameOf(r){return labels[r.kind]||r.kind}
const base=p=>p.split(/[\\/]/).pop();
function advice(name,rs){
 const text=tips[name]|| (rs[0].keeper?['已找到内容相同的文件，系统会保留一份。','清理前请确认其他项目不依赖这些文件的原路径。']:[rs[0].why,'']);
 const result=[text[0]];
 if(name==='微信聊天记录备份'&&rs.length===2){
  const [a,b]=rs, ids=new Set((a.shared||[]).map(x=>x[0]));
  const linked=(b.shared||[]).some(x=>ids.has(x[0]));
  const total=bytes(rs);
  if(linked&&total>1e6&&[a,b].every(r=>bytes([r])<1e6)){
   result.push('这两套备份共用同一批数据。只删一套几乎腾不出空间，两套都删并清空回收站后，预计能腾出'+estimate(rs)+'。')
  }else if(linked)result.push('这两套备份有一部分数据共用，能腾出的空间不能直接相加。')
 }
 result.push(text[1]);
 return result
}
function title(r){
 if(!r.batch)return base(r.path);
 const origin=r.path.includes('old_backup')?'旧备份目录':'应用备份目录';
 return (r.kind==='微信历史备份'?'微信备份 · '+origin:nameOf(r))+' · '+r.batch+' 个文件'
}
function el(parent,tag,text='',cls=''){
 const e=document.createElement(tag);e.textContent=text;e.className=cls;parent.append(e);return e
}
function btn(p,t,fn){const b=el(p,'button',t);b.onclick=fn;return b}
async function api(cmd,extra={}){
 const r=await fetch('/api',{method:'POST',headers:{'X-Session':token,'Content-Type':'application/json'},
 body:JSON.stringify({cmd,version:data.version,...extra})});
 if(!r.ok)throw Error('会话不可用，请使用终端打印的完整链接');
 const d=await r.json();if(d.error)throw Error(d.error);return d
}
window.onunhandledrejection=e=>alert(e.reason.message);
async function locate(r,row){
 document.querySelectorAll('.located').forEach(x=>x.classList.remove('located'));
 document.querySelectorAll('.location-note').forEach(x=>x.remove());
 row.classList.add('located');
 const note=el(row,'div','','location-note');
 const message=el(note,'span','正在请求系统选中目标…');
 btn(note,'复制完整路径',async()=>{await navigator.clipboard.writeText(r.path);message.textContent='已复制目标路径'});
 try{
  const result=await api('show',{ids:[r.id]});
  if(result.mac){
   message.textContent=result.status==='accepted'?'Finder 已接受定位请求。如果没有看到选中项，请点“预览”。':'已尝试通过系统打开 Finder。若未选中，请点“预览”。';
   return
  }
  message.textContent=result.requested?'已请求系统选中上方高亮项。若未选中，可复制完整路径。':'旧服务仅支持打开目录，请重新启动新版清理助手。'
 }catch(e){message.textContent='定位失败 · '+e.message}
}
const chosen=()=>data.rows.filter(r=>selected.has(r.id));
function check(parent,rs,label,card,counter){
 const box=el(parent,'input');box.type='checkbox';box.setAttribute('aria-label',label);
 box.disabled=data.readonly||!rs.every(r=>r.key);
 box.onchange=()=>{
  for(const r of rs)box.checked?selected.add(r.id):selected.delete(r.id);
  if(only)render();else update()
 };
 groups.push({box,rs,card,counter})
}
function update(){
 const rows=chosen(),projects=new Set(rows.map(nameOf));
 const visibleIds=new Set(groups.filter(g=>g.card).flatMap(g=>g.rs.map(r=>r.id)));
 const hidden=rows.filter(r=>!visibleIds.has(r.id)).length;
 $('selectedSize').textContent=fmt(sum(rows));
 $('reclaim').textContent=estimate(rows);
 $('sum').textContent=rows.length?'已选 '+projects.size+' 个项目，共 '+rows.length+' 项'+(hidden?'（其中 '+hidden+' 项不在当前结果中）':'')+' · 预计能腾出 '+estimate(rows):'尚未选择文件';
 $('net').textContent='移入回收站后仍占空间。清空后才能腾出空间，实际结果可能有差异。';
 $('move').disabled=busy||!rows.length||data.readonly;
 $('clear').disabled=!rows.length&&!only;
 for(const {box,rs,card,counter} of groups){
  const count=rs.reduce((v,r)=>v+Number(selected.has(r.id)),0);
  box.checked=count===rs.length;box.indeterminate=count>0&&!box.checked;
  if(counter){
   counter.textContent=(count?'已选 '+count+' / ':'共 ')+rs.length+' 个文件';
   counter.closest('.folder').classList.toggle('marked',count>0)
  }
  if(card){
   card.classList.toggle('picked',count>0);
   card.querySelector('.number').textContent=(count?'已选 '+count+' / ':'共 ')+rs.length+(rs[0].batch?' 套备份':' 个文件')
  }
 }
}
function folderOf(r){
 return r.path.slice(0,Math.max(r.path.lastIndexOf('/'),r.path.lastIndexOf('\\')))
}
function foldersFor(rows){
 const folders=new Map();
 for(const r of rows){
  const path=folderOf(r);
  if(!folders.has(path))folders.set(path,[]);
  folders.get(path).push(r)
 }
 return folders
}
function details(card,rs,folders){
 if(!folders)return fileList(card,rs);
 const body=el(card,'div','','files');
 const sort=$('sort').selectedIndex;
 const list=Array.from(folders,([path,items])=>({path,items,gain:bytes(items),time:items[0].time}));
 list.sort((a,b)=>sort>=2?(sort===2?b.time-a.time:a.time-b.time):
  a.gain==null?Number(b.gain!=null):b.gain==null?-1:(sort===1?a.gain-b.gain:b.gain-a.gain));
 const filtered=$('q').value.trim()||only;
 el(body,'small','按文件所在的文件夹分组。全选只选中本组匹配的文件，包括未展开的文件，不选子文件夹，也不会删除文件夹。','folderHelp');
 let pos=0;
 function moreFolders(){
  const end=Math.min(list.length,pos+30);
  for(;pos<end;pos++){
   const {path,items}=list[pos];
   const panel=el(body,'section','','folder'),head=el(panel,'div','','folderHead');
   const pick=el(head,'label');
   const count=el(head,'small','','folderCount');
   check(pick,items,'全选文件夹 '+path,null,count);
   el(pick,'span',filtered?'全选匹配项':'全选本组');
   const name=el(head,'div','','name');
   el(name,'b',base(path));el(name,'small',path);
   head.append(count);
   const size=el(head,'div','','amount');
   el(size,'strong','可腾出 '+estimate(items));el(size,'small','文件大小 '+fmt(sum(items)));
   let files;
   const expand=btn(head,'展开 ▾',()=>{
    if(!files)files=fileList(panel,items);else files.hidden=!files.hidden;
    expand.textContent=files.hidden?'展开 ▾':'收起 ▴';
    expand.setAttribute('aria-expanded',String(!files.hidden))
   });
   expand.setAttribute('aria-expanded','false')
  }
  if(pos<list.length){
   const b=btn(body,'更多文件夹（剩余 '+(list.length-pos)+' 个）',()=>{b.remove();moreFolders();update()})
  }
 }
 moreFolders();update();return body
}
async function inspect(r,row){
 const modal=$('inspect'),view=$('viewer');
 const key=Symbol();modal.requestKey=key;
 $('itemName').textContent=title(r);
 $('itemPath').textContent=r.path;
 $('itemMeta').textContent=fmt(r.size)+' · 修改于 '+new Date(r.time*1000).toLocaleString();
 $('itemKeeper').textContent=r.keeper?'保留的副本在 '+r.keeper:'';
 $('itemLocate').onclick=()=>{modal.close();locate(r,row)};
 view.replaceChildren();view.textContent='正在读取本机文件…';
 modal.showModal();
 try{
  const response=await api('inspect',{ids:[r.id]});
  if(!modal.open||modal.requestKey!==key)return;
  view.replaceChildren();
  if(response.image){
   const image=el(view,'img');image.alt='文件缩略图';image.src=response.image
  }else if(response.excerpt!=null){
   el(view,'small','文件开头节选');el(view,'pre',response.excerpt)
  }else view.textContent=response.note||'暂无预览'
 }catch(e){if(modal.requestKey===key)view.textContent='无法预览 · '+e.message}
}
function fileList(card,rs){
 const body=el(card,'div','','files');
 let pos=0;
 function more(){
  const end=Math.min(rs.length,pos+40);
  for(;pos<end;pos++){
   const r=rs[pos],row=el(body,'div','','row');
   check(row,[r],title(r));
   const box=el(row,'div','','name');el(box,'b',title(r));el(box,'small',r.path);
   if(r.keeper)el(box,'small','将保留 '+r.keeper);
   const size=el(row,'div','','amount');
   el(size,'strong','单独清理 '+estimate([r]));
   el(size,'small','文件大小 '+fmt(r.size)+' · '+new Date(r.time*1000).toLocaleDateString());
   btn(row,r.batch?'备份信息':'预览',()=>inspect(r,row));
   btn(row,r.batch?'定位备份':'定位文件',()=>locate(r,row));
   if(!data.readonly)btn(row,'忽略',async()=>{
    if(confirm('以后跳过此路径并重新扫描？当前勾选会清空。')){await api('ignore',{ids:[r.id]});load()}
   })
  }
  if(pos<rs.length){const b=btn(body,'继续显示（剩余 '+(rs.length-pos)+' 项）',()=>{b.remove();more();update()})}
 }
 more();update();return body
}
function cardFor(section,g){
 const card=el(section,'article'),lead=el(card,'div','','lead');
 check(lead,g.rows,'选择'+g.name,card);
 el(lead,'h3',g.name);
 el(lead,'strong',g.gain==null?'暂时无法估算':(g.rows.length===1?'可腾出 ':'一起清理可腾出 ')+estimate(g.rows));
 const copy=el(card,'div','','copy');
 const lines=advice(g.name,g.rows);
 lines.forEach((line,i)=>{if(line)el(copy,'p',line,i===lines.length-1&&!g.safe?'warning':'')});
 const actions=el(card,'div','','actions');el(actions,'small','','number');
 const folders=g.rows[0].batch?null:foldersFor(g.rows);
 const showLabel=folders?'按文件夹查看（'+folders.size+'） ▾':'查看详情 ▾';
 let body;
 const toggle=btn(actions,showLabel,()=>{
  if(!body)body=details(card,g.rows,folders);else body.hidden=!body.hidden;
  toggle.textContent=body.hidden?showLabel:'收起详情 ▴';
  toggle.setAttribute('aria-expanded',String(!body.hidden))
 });
 toggle.setAttribute('aria-expanded','false')
}
function render(){
 const list=$('list');list.replaceChildren();groups=[];
 const q=$('q').value.trim().toLowerCase(),sort=$('sort').selectedIndex;
 const projects=new Map();
 for(const r of data.rows){
  if(only&&!selected.has(r.id))continue;
  const name=nameOf(r);
  if(q&&!(name+' '+r.kind+' '+r.path).toLowerCase().includes(q))continue;
  if(!projects.has(name))projects.set(name,{name,rows:[],safe:recommended.has(name),time:sort===3?Infinity:0});
  const g=projects.get(name);g.rows.push(r);g.time=(sort===3?Math.min:Math.max)(g.time,r.time)
 }
 const compare=(a,b)=>sort>=2?(sort===2?b.time-a.time:a.time-b.time):
  a.gain==null?Number(b.gain!=null):b.gain==null?-1:(sort===1?a.gain-b.gain:b.gain-a.gain);
 const all=[...projects.values()];
 for(const g of all){
  g.gain=bytes(g.rows);
  g.rows.sort((a,b)=>compare(a,b)||b.size-a.size)
 }
 all.sort(compare);
 $('hint').textContent=data.readonly?'当前为只读预览，不能勾选。':'勾选项目会选中其中的全部匹配文件。只想清理某个文件夹，请点“按文件夹查看”。';
 for(const safe of [true,false]){
  const part=all.filter(g=>g.safe===safe);if(!part.length)continue;
  const section=el(list,'section','',safe?'suggested':'personal'),header=el(section,'div','','section');
  const label=safe?'建议清理':'自主决定';
  el(header,'h2',label+' · '+part.length+' 个项目');
  if(!data.readonly){
   const pick=el(header,'label');check(pick,part.flatMap(g=>g.rows),'全选'+label);
   el(pick,'span',q?'全选匹配项':'全选本组')
  }
  if(!safe)el(section,'p','这里可能有唯一的原件或备份，请确认不再需要后再选。');
  for(const g of part)cardFor(section,g)
 }
 if(!all.length)el(list,'p',only?'没有匹配的已选项。':q?'没有匹配的清理项目。':'没有找到可清理项目。');
 $('only').textContent=only?'显示全部':'只看已选';$('only').classList.toggle('active',only);update()
}
const working=$('working');
working.oncancel=e=>e.preventDefault();
function duration(seconds){
 return (seconds>=60?Math.floor(seconds/60)+' 分 ':'')+seconds%60+' 秒'
}
function paintProgress(p){
 const moving=p.stage==='move', pct=Math.floor(p.count*100/p.total);
 $('workTitle').textContent=moving?'正在移入回收站':'正在核对文件';
 $('workBar').value=pct;
 $('percent').textContent=pct+'%';
 $('workCount').textContent=(moving?'已移入 ':'已核对 ')+p.count+' / '+p.total+' 项 · '+fmt(p.size);
 $('elapsed').textContent='已用 '+duration(p.elapsed);
 $('workFile').textContent=p.name?((p.step==='recycle'?'正在移动':'正在检查')+' · '+p.name):'准备中…';
 $('workTip').textContent=moving?'请勿重复提交。移入回收站后仍可恢复。':'正在检查文件是否发生变化。此时不会移动文件。';
 if(!working.open)working.showModal()
}
function showResult(p){
 const failed=!!p.failed;
 $('outcome').hidden=false;
 $('outcome').classList.toggle('stopped',failed);
 $('outcomeTitle').textContent=(failed?'已停止':'已完成')+' · 已移入回收站 '+p.count+' / '+p.total+' 项 · '+fmt(p.size)+' · 用时 '+duration(p.elapsed);
 $('reason').textContent=failed?'失败 1 项，后续 '+(p.total-p.count-1)+' 项未处理。停止位置：'+p.failed+'。原因：'+p.message:'这些文件仍在回收站中，可从那里恢复。';
}
async function tracked(stage,payload){
 const moving=stage==='move';
 let active=true, timer;
 busy=true;
 paintProgress({stage,count:0,total:payload.ids.length,elapsed:0,size:0});
 async function poll(){
  try{
   const p=await api('progress');
   if(active&&p.stage===stage&&p.active)paintProgress(p)
  }catch(e){
   if(active)$('workTip').textContent='暂时无法读取进度，请勿重复提交。'
  }
  if(active)timer=setTimeout(poll,350)
 }
 timer=setTimeout(poll,100);
 try{
  return await api(stage,payload)
 }catch(e){
  if(moving){
   $('outcome').hidden=false;$('outcome').classList.add('stopped');
   $('outcomeTitle').textContent='需要核对本次操作结果';
   $('reason').textContent=e.message+'。请刷新查看进度，不要重复提交。';
   $('report').hidden=true;
   return null
  }
  throw e
 }finally{
  active=false;clearTimeout(timer);working.close();busy=false
 }
}
async function resume(){
 let p;
 try{p=await api('progress')}catch(e){return load()}
 if(p.active){paintProgress(p);return setTimeout(resume,400)}
 working.close();
 if(p.stage==='move')showResult(p);
 return load()
}
$('dismiss').onclick=()=>{$('outcome').hidden=true};

function scanSummary(d){
 const roots=d.volumes||[],reasons=d.reasons||{};
 const mode=d.full?(roots.length?'全面扫描':'仅扫描主目录'):d.quick?'快速扫描':'指定目录扫描';
 const scope=$('scope');scope.replaceChildren();
 $('coverage').hidden=false;
 $('status').textContent=mode+' · 已检查 '+d.count.toLocaleString()+' 个文件 · '+(d.elapsed!=null?'用时 '+duration(d.elapsed)+' · ':'')+new Date(d.stamp*1000).toLocaleString();
 if(d.full&&roots.length){
  el(scope,'p','识别到 '+roots.length+' 个已挂载的内置卷。多个卷可以位于同一块硬盘。');
  el(scope,'p','扫描位置：'+roots.map(v=>v.path).join('、'));
 }else el(scope,'p',d.quick?'检查个人文件、微信和设备备份、历史清理副本及崩溃报告。跳过系统目录、其他账户、应用缓存和运行数据。':'本次检查位置：'+d.root);
 el(scope,'p','顶部容量和剩余空间属于主目录所在卷。只展示符合清理条件的个人文件，系统和其他用户的数据不会进入清单。');
 if(d.skipped){
  el(scope,'p','跳过 '+d.skipped.toLocaleString()+' 个入口。一个目录可能包含很多文件，未读取部分的大小无法确定。');
  const labels={PermissionError:'无访问权限',FileNotFoundError:'扫描时文件已移走',OSError:'读取失败',RuntimeError:'路径无法解析',ValueError:'无法验证文件'};
  for(const [reason,count] of Object.entries(reasons))el(scope,'small',(labels[reason]||reason)+' · '+count.toLocaleString());
 }
}
function scanMeter(d){
 const checking=d.phase==='核对重复文件', finishing=d.phase==='汇总结果';
 const folders=d.previous?0:(d.homeDirs||0)+(d.extraDirs||0);
 const done=checking?d.checked:d.count+folders;
 const total=checking?d.checkTotal:d.estimate;
 const elapsed=checking?d.phaseElapsed:d.elapsed;
 const valid=total>0&&done<=total&&!finishing;
 const pct=finishing?null:valid?Math.min(checking?100:99,Math.floor(done*100/total)):null;
 const count=n=>n.toLocaleString('zh-CN');
 let title=d.phase||'正在扫描';
 if(pct!==null&&!finishing)title+=' · '+(checking?'':'约 ')+pct+'%';
 if(checking) title+=' · '+count(done)+' / '+count(total)+' 个文件';
 else title+=' · 已检查 '+count(d.count)+' 个文件';
 const notes=['已用 '+duration(d.elapsed||0)];
 if(!checking&&!finishing&&total){
  notes.push(d.previous?'上次扫描 '+count(total)+' 个文件':'磁盘约有 '+count(total)+' 个文件和目录（含可能跳过的项目）');
 }
 if(finishing)notes.push('正在生成清单');
 else if(d.idle>=8)notes.push('仍在等待读取，暂时无法估时');
 else if(valid&&elapsed>=5&&done>0&&done<total){
  const left=Math.ceil(elapsed*(total-done)/done);
  notes.push((checking?'核对':'扫描')+'预计还需约 '+(left>=60?Math.ceil(left/60)+' 分钟':left+' 秒'));
 }else if(!total||done>total)notes.push('暂无总数，无法估算剩余时间');
 else notes.push('正在估算剩余时间');
 if(d.timeouts)notes.push('已跳过 '+count(d.timeouts)+' 个超时目录');
 return {pct,title,info:notes.join(' · ')};
}
async function load(){
 $('coverage').hidden=true;$('report').hidden=true;$('refresh').disabled=$('move').disabled=true;
 selected.clear();only=false;$('sum').textContent='未选择文件';
 $('scanning').hidden=false;
 let d;
 try{d=await api('state')}catch(e){
  $('status').textContent='读取清单失败 · '+e.message;
  $('scanTiming').hidden=$('scanning').hidden=true;$('refresh').disabled=false;return
 }
 if(d.busy){
  const meter=scanMeter(d),bar=$('scanning');
  $('status').textContent=meter.title;
  $('scanTiming').hidden=false;$('scanTiming').textContent=meter.info;
  if(meter.pct===null)bar.removeAttribute('value');else bar.value=meter.pct;
  return setTimeout(load,900)
 }
 $('scanTiming').hidden=$('scanning').hidden=true;
 if(!d.spaceVersion){$('status').textContent='请重新启动清理助手并使用新的链接。';return}
 data=d;
 data.rows=d.rows.filter(r=>r.key||r.candidate);
 for(const r of data.rows)r.gain=bytes([r]);
 scanSummary(d);
 $('capacity').textContent=fmt(d.disk[0]);$('free').textContent=fmt(d.disk[2]);
 $('ignored').hidden=!d.ignored.length||data.readonly;
 $('report').hidden=false;$('refresh').disabled=false;render()
}
$('ignored').onclick=()=>{
 const list=$('ignoredList');list.replaceChildren();
 for(const path of data.ignored){
  const row=el(list,'div',path);
  btn(row,'取消忽略',async()=>{await api('restore',{path});$('ignores').close();load()})
 }
 $('ignores').showModal()
};
$('q').oninput=render;$('sort').onchange=render;
$('only').onclick=()=>{only=!only;render()};
$('refresh').onclick=async()=>{await api('scan');load()};
$('clear').onclick=()=>{selected.clear();if(only){only=false;render()}else if(data.rows&&!$('report').hidden)update()};
const dialog=$('review');
$('move').onclick=async()=>{
 const rows=chosen(),ids=rows.map(r=>r.id);busy=true;$('move').disabled=true;$('move').textContent='正在校验…';
 let d;try{d=await tracked('preview',{ids})}finally{busy=false;$('move').textContent='核对清单';update()}
 if(ids.join()!==chosen().map(r=>r.id).join())return;
 ticket={ids,ticket:d.ticket};
 const sections=new Map();
 for(const r of rows){
  const name=nameOf(r);
  if(!sections.has(name))sections.set(name,[]);
  sections.get(name).push(r)
 }
 $('files').textContent=[...sections].map(([name,items])=>
  name+' · '+items.length+' 项\n'+advice(name,items).filter(Boolean).join('\n')+'\n'+
  items.map(r=>r.path+(r.keeper?'\n保留 '+r.keeper:'')).join('\n')
 ).join('\n\n');
 const batches=rows.filter(r=>r.batch).length;
 $('reviewTotal').textContent='共 '+ids.length+' 项，清空回收站后预计能腾出 '+estimate(rows)+'。'+(batches?'其中有 '+batches+' 套备份。如果没有其他副本，可能无法恢复原来的数据。':'')+(rows.some(r=>r.kind==='微信历史备份')?'请先退出微信。':'');
 $('phrase').value='';$('confirm').disabled=true;dialog.showModal()
};
$('cancel').onclick=()=>dialog.close();
$('phrase').oninput=()=>$('confirm').disabled=$('phrase').value!=='确认移入';
$('confirm').onclick=async()=>{
 if(busy||$('confirm').disabled)return;
 $('confirm').disabled=true;
 const payload={...ticket,confirm:$('phrase').value};
 dialog.close();
 const result=await tracked('move',payload);
 if(!result)return;
 if(result.summary)showResult(result.summary);
 else if(result.done)showResult({count:result.done.length,total:payload.ids.length,size:0,elapsed:0,failed:result.errorText,message:result.errorText});
 window.scrollTo(0,0);
 load()
};
resume();
