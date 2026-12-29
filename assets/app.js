'use strict';
const $=id=>document.getElementById(id), token=location.hash.slice(1);
let data={}, selected=new Set(), visible=[], ticket, last, groups=[];
const fmt=n=>{if(n==null)return '未知';let i=0;while(n>=1024&&i<4){i++;n/=1024}
return n.toLocaleString('zh-CN',{maximumFractionDigits:2})+' '+['B','KiB','MiB','GiB','TiB'][i]};
const sum=(rs,k='size')=>rs.some(r=>r[k]==null)?null:rs.reduce((n,r)=>n+r[k],0);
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
const chosen=()=>data.rows.filter(r=>selected.has(r.id));
// Count a shared clone family once, only when all reported references are selected.
function estimate(items){
 let bytes=0,shared=false,partial=false,complete=false;
 const families=new Map();
 for(const r of items){
  if(r.unknown||r.private==null)return '未知';
  bytes+=r.private;
  for(const [id,refs,amount] of r.shared||[]){
   shared=true;
   const f=families.get(id)||{refs,count:0,amount};
   if(f.refs!==refs||f.amount!==amount||++f.count>refs)return '未知';
   families.set(id,f)
  }
 }
 for(const f of families.values()){
  if(f.count===f.refs){bytes+=f.amount;complete=true}
  else partial=true
 }
 return (bytes?'约 ':'')+fmt(bytes)+(partial?(complete?'（已扣除未选共享部分）':'（仅独占）'):shared?'（共享已去重）':'')
}
async function locate(r,row){
 document.querySelectorAll('.located').forEach(x=>x.classList.remove('located'));
 document.querySelectorAll('.location-note').forEach(x=>x.remove());
 row.classList.add('located');
 const note=el(row,'div','','location-note');
 const message=el(note,'span','正在请求系统选中目标…');
 btn(note,'复制完整路径',async()=>{await navigator.clipboard.writeText(r.path);message.textContent='已复制目标路径'});
 try{
  const result=await api('show',{ids:[r.id]});
  message.textContent=result.requested?'已请求系统选中上方高亮项。若未选中，可复制完整路径。':'旧服务仅支持打开目录，请重新启动新版清理助手。'
 }catch(e){message.textContent='定位失败 · '+e.message}
}
function update(){
 const a=chosen(),shown=new Set(groups.filter(([b,rs])=>rs.length===1&&b.closest('.row')&&b.closest('details').open).map(([b,rs])=>rs[0].id));
 const hidden=a.filter(r=>!shown.has(r.id)).length;
 const selectedSize=fmt(sum(a));
 $('selectedSize').textContent=selectedSize;
 $('reclaim').textContent=estimate(a);
 $('sum').textContent='已选 '+a.length+' 项（隐藏 '+hidden+'） · 逻辑大小 '+selectedSize+' · 清空后预计释放 '+estimate(a);
 $('net').textContent='预计立即释放 ≈ 0 B · 预计剩余 ≈ '+fmt(data.disk[2])+' · 快照和部分共享可能影响估算';
 $('move').disabled=!a.length;
 for(const [box,rs] of groups){
 const n=rs.filter(r=>selected.has(r.id)).length;box.checked=n>0&&n===rs.length;box.indeterminate=n>0&&n<rs.length
 }
}
function checkbox(p,rs){
 const b=el(p,'input');b.type='checkbox';b.disabled=!rs.length;b.title='选择当前筛选范围内的可操作项';
 b.onclick=e=>e.stopPropagation();b.onchange=()=>{for(const r of rs)b.checked?selected.add(r.id):selected.delete(r.id);update()};
 groups.push([b,rs]);return b
}
function panel(p,label,open=false){
 const d=el(p,'details');d.open=open;const s=el(d,'summary');el(s,'b',label);return [d,s]
}
function render(){
 const list=$('list');list.replaceChildren();groups=[];visible=[];
 const q=$('q').value.toLowerCase(), match=x=>x.toLowerCase().includes(q);
 const extra=$('extra');extra.replaceChildren();
 $('hint').textContent=data.readonly?'当前以只读模式启动，所有条目均不可勾选。':'同一批共享数据按组合估算一次。分类与单项估算不可直接相加。清单可能包含唯一原件。用途按路径和格式推断，全选包含未展开的匹配项。移走文件可能使引用失效。';
 const sort=$('sort').selectedIndex;
 const filtered=data.rows.filter(r=>match(r.path+' '+r.kind))
 .sort((a,b)=>[b.size-a.size,a.size-b.size,b.time-a.time,a.time-b.time][sort]);
 visible=filtered.filter(r=>r.key);
 if(!visible.length&&!data.readonly)el(list,'p',q?'没有匹配的可选文件。':'暂无符合清理规则的文件，可展开下方只读信息核查。');
 function showRows(target,items,selectable){
 const kinds=new Map();
 for(const r of items){if(!kinds.has(r.kind))kinds.set(r.kind,[]);kinds.get(r.kind).push(r)}
 for(const [kind,rs] of kinds){
 const [d,s]=panel(target,kind+' · '+rs.length+(rs[0].batch?' 套':' 项'),selectable);
 if(selectable)d.ontoggle=update;
 if(selectable){const label=el(s,'label','全选 '+rs.length+' 项');label.prepend(checkbox(label,rs));label.onclick=e=>e.stopPropagation();}
 el(s,'strong',selectable?'清空后预计释放 '+estimate(rs):'仅查看');
 if(selectable&&!rs[0].keeper&&!rs[0].batch)el(d,'small',rs[0].why,'notice');
 let pos=0;
 function more(){
 const end=Math.min(rs.length,pos+(pos===0?20:100));
 for(;pos<end;pos++){
 const r=rs[pos],row=el(d,'div','','row');if(r.key)checkbox(row,[r]);
 const box=el(row,'div','','name');el(box,'b',r.path.split(/[\\/]/).pop());el(box,'small',r.path);
 if(!selectable||r.keeper||r.batch)el(box,'small',r.why,r.batch?'warning':'');
 el(row,'small',new Date(r.time*1000).toLocaleDateString());
 const amount=el(row,'div','','amount');
 el(amount,'strong',selectable?'单独清理 '+estimate([r]):fmt(r.size));
 if(selectable)el(amount,'small','文件大小 '+fmt(r.size)+(r.shared?' · 共享存储':''));

 btn(row,r.batch?'定位备份':'定位文件',()=>locate(r,row));
 if(!data.readonly)btn(row,'忽略',async()=>{if(confirm('以后跳过此路径并重新扫描？')){await api('ignore',{ids:[r.id]});load()}})
 }
 if(pos<rs.length){const b=btn(d,'继续显示（剩余 '+(rs.length-pos)+' 项）',()=>{b.remove();more();update()})}
 }
 more()
 }
 }
 const locked=filtered.filter(r=>!r.key);
 showRows(list,visible,true);
 const info=panel(extra,'查看受保护文件、备份与扫描详情 · 不计入可选大小',data.readonly||!!q)[0];
 showRows(info,locked,false);
 for(const [name,detail] of data.snapshots)el(panel(info,name)[0],'pre',detail||'未返回记录');
 const dirs=panel(info,'大目录 · 父子目录存在重叠')[0];
 for(const [size,path,blocks,partial] of data.dirs.filter(d=>match(d[1]))){
 const row=el(dirs,'div','','row');el(row,'div',path,'name');el(row,'strong',fmt(size)+(partial?' · 部分':''))}
 const skipped=panel(info,'跳过或无法访问 · '+data.skipped+'（最多展示 300 条）')[0];
 for(const [p,r] of data.errors)if(match(p))el(skipped,'div',r+' · '+p,'row');
 for(const path of data.ignored){const a=el(info,'div',path,'row');if(!data.readonly)btn(a,'取消忽略',async()=>{await api('restore',{path});load()})}
 update()
}
async function load(){
 $('report').hidden=true;$('refresh').disabled=$('move').disabled=true;selected.clear();$('sum').textContent='未选择文件';
 let d=await api('state');
 if(d.busy){$('status').textContent='正在本机扫描 · 已检查 '+d.count+' 个文件';return setTimeout(load,900)}
 data=d;
 if(!d.spaceVersion){$('status').textContent='旧后台无法计算共享空间或精确定位，请重新启动清理助手并使用新的链接。';return}
 const now=new Map(d.rows.map(r=>[r.path,r.size]));
 let delta='';
 if(last){let add=0,change=0;for(const [p,n] of now){if(!last.has(p))add++;else if(last.get(p)!==n)change++}
 delta=' · 新增 '+add+' · 消失 '+(last.size-now.size+add)+' · 大小变化 '+change}
 last=now;
 $('status').textContent=(d.readonly?'只读模式 · ':'')+(d.quick?'快速扫描 · 个人文件与独立备份':'扫描目录 · '+d.root)+' · '+new Date(d.stamp*1000).toLocaleString()+' · '+d.count+' 个文件 · 跳过 '+d.skipped+delta;
 $('stats').replaceChildren();
 for(const [k,v] of [['卷总量',d.disk[0]],['已用',d.disk[1]],['可用',d.disk[2]],['全部可选项预计释放',estimate(d.rows.filter(r=>r.key))]]){
 const a=el($('stats'),'div');el(a,'small',k);el(a,'strong',typeof v==='string'?v:fmt(v))}
 const card=el($('stats'),'div');el(card,'small','已选文件大小');
 const value=el(card,'strong','0 B');value.id='selectedSize';value.setAttribute('aria-live','polite');
 const gain=el($('stats'),'div');el(gain,'small','已选 · 清空后预计释放');
 el(gain,'strong','0 B').id='reclaim';
 $('bar').firstChild.style.width=100*(1-d.disk[2]/d.disk[0])+'%';
 $('report').hidden=false;$('refresh').disabled=false;render()
}
for(const id of ['q','sort'])$(id).oninput=render;
$('refresh').onclick=async()=>{await api('scan');load()};
$('clear').onclick=()=>{selected.clear();if(data.rows&&!$('report').hidden)update()};
const dialog=document.querySelector('dialog');
$('move').onclick=async()=>{
 const ids=[...selected];$('move').disabled=true;$('move').textContent='正在校验…';
 let d;try{d=await api('preview',{ids})}finally{$('move').textContent='核对清单';update()}
 if(ids.join()!==[...selected].join())return;ticket={ids,ticket:d.ticket};
 $('files').textContent=d.files.join('\n\n');
 const batches=chosen().filter(r=>r.batch).length;
 $('reviewTotal').textContent='将移入回收站 '+ids.length+' 项，文件大小合计 '+fmt(sum(chosen()))+'，清空回收站后预计释放 '+estimate(chosen())+'。'+(batches?'其中包含 '+batches+' 套完整备份，移走后将失去相应的本地恢复路径。':'请核对原件、用途和项目引用。');$('phrase').value='';$('confirm').disabled=true;dialog.showModal()
};
$('cancel').onclick=()=>dialog.close();
$('phrase').oninput=()=>$('confirm').disabled=$('phrase').value!=='确认移入';
$('confirm').onclick=async()=>{
 $('confirm').disabled=true;
 let d;try{d=await api('move',{...ticket,confirm:$('phrase').value})}finally{dialog.close()}
 alert('已移入 '+d.done.length+' 项，可用 '+fmt(d.free)+'\n'+d.done.join('\n')+'\n'+d.errorText);load()
};
load();
