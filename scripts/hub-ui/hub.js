const $=id=>document.getElementById(id), dialog=document.querySelector('dialog'), video=document.querySelector('video');
let data, snapshot='', busy=false;
function node(tag,text,cls){
 const el=document.createElement(tag); if(text!=null)el.textContent=text; if(cls)el.className=cls; return el;
}
function render(){
 if(!data)return;
 const selected=$('case').value, filter=$('filter').value, query=$('query').value.toLowerCase().trim();
 const open=new Set([...document.querySelectorAll('details[open]')].map(d=>d.id));
 const rows=data.rows.filter(r=>(!selected||selected===r.case)&&(!filter||filter===r.status||filter==='Review rooms'&&r.kind==='archive'||filter==='Open notes'&&r.notes>0||
  filter==='Needs attention'&&['On hold','Check job','Unavailable','Missing media'].includes(r.status))&&
  [r.case,r.title,r.path,...(r.versions||[]).map(v=>v.movie+' '+v.label+' V'+v.id)].join(' ').toLowerCase().includes(query));
 $('count').textContent=rows.length+' results · Archived revisions are grouped by cut. File-only videos have no review history.';
 const list=$('list');list.replaceChildren();
 if(!rows.length)list.append(node('p','No matching videos. Try another case or clear the filters.'));
 for(const group of new Set(rows.map(r=>r.case))){
  const groupRows=rows.filter(r=>r.case===group),heading=node('h2',group);
  heading.append(node('small',groupRows.length));list.append(heading);
  for(const r of groupRows){
   const archive=r.kind==='archive',row=node('article',null,'row '+r.kind),info=node('div',null,'info'),actions=node('div',null,'actions');
   info.append(node('div',r.title,'title'));
   const status=node('span',r.status,'status '+(['On hold','Check job','Unavailable','Missing media'].includes(r.status)?'warn':''));
   actions.append(status);
   if(archive){
    const v=r.versions.at(-1);
    info.append(node('div',[v?'V'+v.id+' · '+v.label:'No revision',r.holds+' held',r.pending+' pending',r.notes+' open notes',r.fixes+' proofs',r.decode==='complete'?'Full decode passed':'Decode pending'].join('  ·  '),'meta'));
    const details=node('details');details.id='jobs-'+r.id;details.open=open.has(details.id);
    details.append(node('summary','Production & revision history'));
    const grid=node('div',null,'jobs');
    for(const j of r.jobs){const d=node('div');d.append(node('span',j.name),node('b',j.status));grid.append(d)}
    details.append(grid);
    for(const version of r.versions)details.append(node('p','V'+version.id+' · '+version.label+' · '+version.movie+(version.available?'':' · Missing media'),'meta'));
    info.append(details);
    if(r.status!=='Unavailable'){
     const link=node('a','Review ↗','open');link.href='/cut/'+r.id+'/';actions.append(link);
    }
   }else{
    info.append(node('div',r.path+' · '+(r.size/1048576).toFixed(1)+' MB','meta'));
    const play=node('button','Play');play.onclick=()=>{$('filename').textContent=r.title;$('path').textContent=r.path;video.src='/file/'+r.id;dialog.showModal()};actions.append(play);
   }
   row.append(info,actions);list.append(row);
  }
 }
}
async function refresh(){
 if(busy)return;busy=true;
 try{
  const res=await fetch('/catalog',{cache:'no-store'});if(!res.ok)throw Error();
  const body=await res.text();
  if(body!==snapshot){
   data=JSON.parse(body);snapshot=body;
   const old=$('case').value;$('case').replaceChildren(new Option('All cases and folders',''),...data.cases.map(c=>new Option(c,c)));
   if(data.cases.includes(old))$('case').value=old;
   $('stats').replaceChildren();
   $('reports').replaceChildren();
   for(const report of data.reports){const a=node('a',report.name+' ↗');a.href='/report/'+report.id;const p=node('p');p.append(a);$('reports').append(p)}
   $('references').hidden=!data.reports.length;
   for(const [label,num,filter] of [['Delivery videos',data.files,''],['Review rooms',data.archives,''],['Scene holds',data.rows.reduce((n,r)=>n+(r.holds||0),0),'On hold'],['Open notes',data.rows.reduce((n,r)=>n+(r.notes||0),0),'']]){
    const b=node('button',null,label==='Scene holds'&&num?'warn':'');b.append(node('strong',num),node('span',label));
    b.onclick=()=>{$('filter').value=label==='Review rooms'?'Review rooms':label==='Open notes'?'Open notes':filter;$('case').value='';$('query').value='';render()};$('stats').append(b);
   }
   render();
  }
  $('live').className='';$('live').textContent='Live · '+new Date().toLocaleTimeString();
 }catch{$('live').className='error';$('live').textContent='Offline · retrying'}finally{busy=false}
}
$('refresh').onclick=refresh;
for(const id of ['case','filter','query'])$(id).oninput=render;
$('close').onclick=()=>dialog.close();dialog.onclose=()=>{video.pause();video.removeAttribute('src');video.load()};
video.onerror=()=>{if(video.getAttribute('src'))$('path').textContent='Playback unavailable in this browser. '+$('path').textContent};
refresh();setInterval(refresh,5000);
