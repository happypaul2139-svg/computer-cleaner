'use strict';
const $=id=>document.getElementById(id), token=location.hash.slice(1);
let data={}, tab=0, selected=new Set(), visible=[], ticket, last, groups=[];
const tabs=['清理中心','空间分析','备份管理','保护与遗漏'];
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
function update(){
 const a=chosen(), hidden=a.filter(r=>!visible.includes(r)).length;
 $('sum').textContent='已选 '+a.length+' 项（隐藏 '+hidden+'） · 逻辑大小 '+fmt(sum(a))+' · 分配量 '+fmt(sum(a,'allocated'));
 $('net').textContent='预计立即释放 ≈ 0 B · 预计剩余 ≈ '+fmt(data.disk[2])+' · 清空后净释放未知，上限参考 '+fmt(sum(a));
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
 $('tools').hidden=false;$('risk').disabled=$('sort').disabled=tab===1;
 [...$('tabs').children].forEach((b,i)=>b.classList.toggle('active',i===tab));
 $('hint').textContent=['仅开放 Downloads 顶层的安装包与压缩包。分类全选只影响筛选结果，切换视图保留选择。','按逻辑大小列出前 200 个目录，父子项有重叠。跳过的内容未计入。','备份按目录展示，可能嵌套或共享数据块。不要拆分删除。','保护项仅供查看。跳过明细最多显示 300 条。'][tab];
 if(tab===1){
 for(const [size,path,blocks,partial] of data.dirs.filter(d=>match(d[1]))){
 const row=el(list,'div','','row');el(row,'div',path,'name');el(row,'strong',fmt(size)+(partial?' · 部分':''))}
 }else{
 if(tab===2)for(const [name,info] of data.snapshots){el(panel(list,name)[0],'pre',info||'未返回记录')}
 if(tab===3){
 const d=panel(list,'跳过或无法访问 · '+data.skipped)[0];
 for(const [p,r] of data.errors)if(match(p))el(d,'div',r+' · '+p,'row');
 for(const path of data.ignored){const a=el(list,'div',path,'row');if(!data.readonly)btn(a,'取消忽略',async()=>{await api('restore',{path});load()})}
 }
 const sort=$('sort').selectedIndex;
 visible=data.rows.filter(r=>(tab===0?!!r.key:tab===2?r.kind==='备份与更新':!r.key&&r.kind!=='备份与更新')
 &&match(r.path+' '+r.kind)&&(!$('risk').selectedIndex||$('risk').value===r.risk))
 .sort((a,b)=>[b.size-a.size,a.size-b.size,b.time-a.time,a.time-b.time][sort]);
 const kinds=new Map();
 for(const r of visible){if(!kinds.has(r.kind))kinds.set(r.kind,[]);kinds.get(r.kind).push(r)}
 if(!visible.length)el(list,'p','当前筛选下没有文件条目。');
 for(const [kind,rs] of kinds){
 const [d,s]=panel(list,kind+' · '+rs.length,tab!==3);
 if(tab===0)s.prepend(checkbox(s,rs));
 el(s,'strong',tab===2?'整套核查':fmt(sum(rs)));
 let pos=0;
 function more(){
 const end=Math.min(rs.length,pos+80);
 for(;pos<end;pos++){
 const r=rs[pos],row=el(d,'div','','row');if(r.key)checkbox(row,[r]);
 const box=el(row,'div','','name');el(box,'b',r.path.split(/[\\/]/).pop());el(box,'small',r.path);
 el(box,'small',r.why+' · '+new Date(r.time*1000).toLocaleString());
 el(row,'em',r.risk);el(row,'strong',fmt(r.size));
 btn(row,'所在目录',()=>api('show',{ids:[r.id]}));
 if(!data.readonly)btn(row,'忽略',async()=>{if(confirm('以后跳过此路径并重新扫描？')){await api('ignore',{ids:[r.id]});load()}})
 }
 if(pos<rs.length){const b=btn(d,'展开更多',()=>{b.remove();more();update()})}
 }
 more()
 }
 }
 update()
}
async function load(){
 $('report').hidden=true;$('refresh').disabled=$('move').disabled=true;selected.clear();$('sum').textContent='未选择文件';
 let d=await api('state');
 if(d.busy){$('status').textContent='正在本机扫描 · 已检查 '+d.count+' 个文件';return setTimeout(load,900)}
 data=d;if(d.readonly&&tab===0)tab=1;
 const now=new Map(d.rows.map(r=>[r.path,r.size]));
 let delta='';
 if(last){let add=0,change=0;for(const [p,n] of now){if(!last.has(p))add++;else if(last.get(p)!==n)change++}
 delta=' · 新增 '+add+' · 消失 '+(last.size-now.size+add)+' · 大小变化 '+change}
 last=now;
 $('status').textContent=(d.readonly?'只读模式 · ':'')+d.root+' · '+new Date(d.stamp*1000).toLocaleString()+' · '+d.count+' 个文件 · 跳过 '+d.skipped+delta;
 $('stats').replaceChildren();
 for(const [k,v] of [['卷总量',d.disk[0]],['已用',d.disk[1]],['可用',d.disk[2]],['候选逻辑大小',sum(d.rows.filter(r=>r.key))]]){
 const a=el($('stats'),'div');el(a,'small',k);el(a,'strong',fmt(v))}
 $('bar').firstChild.style.width=100*(1-d.disk[2]/d.disk[0])+'%';
 $('report').hidden=false;$('refresh').disabled=false;render()
}
tabs.forEach((t,i)=>btn($('tabs'),t,()=>{tab=i;$('risk').selectedIndex=0;render()}));
for(const id of ['q','sort','risk'])$(id).oninput=render;
$('refresh').onclick=async()=>{await api('scan');load()};
$('clear').onclick=()=>{selected.clear();if(data.rows)update()};
const dialog=document.querySelector('dialog');
$('move').onclick=async()=>{
 const ids=[...selected],d=await api('preview',{ids});ticket={ids,ticket:d.ticket};
 $('files').textContent=d.files.join('\n');$('phrase').value='';$('confirm').disabled=true;dialog.showModal()
};
$('cancel').onclick=()=>dialog.close();
$('phrase').oninput=()=>$('confirm').disabled=$('phrase').value!=='确认移入';
$('confirm').onclick=async()=>{
 $('confirm').disabled=true;
 const d=await api('move',{...ticket,confirm:$('phrase').value});dialog.close();
 alert('已移入 '+d.done.length+' 项，可用 '+fmt(d.free)+'\n'+d.done.join('\n')+'\n'+d.errorText);load()
};
load();
