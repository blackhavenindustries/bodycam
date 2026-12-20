'use strict';
(() => {
  const launch = $('workflow-open');
  const dialog = node('dialog');
  dialog.id = 'workflow-dialog';
  dialog.setAttribute('aria-labelledby','wf-title');
  dialog.innerHTML = `
    <header><div><small>PRIVATE PRODUCTION · 81 STANDARDS</small>
      <h2 id="wf-title">Workflow Improvement Tracker</h2></div>
      <button type="button" id="wf-close">Close</button></header>
    <div class="wf-controls"><select id="wf-cut" aria-label="Video and revision"></select>
      <select id="wf-filter" aria-label="Workflow status">
        <option value="open">Still pending</option><option value="decision">Requires your decision</option><option value="worker">Production team work</option><option value="blocked">Blocked</option>
        <option value="verified">Reviewer verified</option><option value="implemented">Already implemented</option>
        <option value="excluded">Does not apply</option><option value="remaining">Original 46</option>
        <option value="all">All 81</option></select>
      <input id="wf-search" type="search" placeholder="Search by number, task or owner" aria-label="Find a standard">
    </div>
    <div id="wf-counts"></div>
    <div id="wf-evidence"></div>
    <div id="wf-status" role="status"></div>
    <div id="wf-list"></div>`;
  document.body.append(dialog);
  let record, token=0, dirty=false, busy=false;
  const list = $('wf-list'), select=$('wf-cut'), filter=$('wf-filter'), search=$('wf-search');
  const stateNames={pending:'Pending',blocked:'Blocked',verified:'Verified',implemented:'Implemented',excluded:'Does not apply'};
  const discard = () => !busy && (!dirty || window.confirm('Discard unsaved tracker notes?'));
  const status = message => { $('wf-status').textContent=message; };
  const options = (el, data) => el.replaceChildren(...data.map(([k,v]) => new Option(v,k)));
  async function request(url,init) {
    const response=await fetch(url,init);
    if(!response.ok) throw new Error((await response.json().catch(()=>({}))).error || 'Could not open the tracker. Check the Studio server.');
    return response.json();
  }
  function editor(row,box) {
    const form=node('form'), prior=row.log[0];
    const field=(label,name,tag,value='')=>{
      const group=node('label',label), input=node(tag);
      input.name=name; input.value=value;
      group.append(input); form.append(group); return input;
    };
    const state=field('Review state','state','select');
    options(state,Object.entries(stateNames).filter(([key])=>key!=='implemented'));
    state.value=row.state==='implemented'?'pending':row.state;
    const actor=field('Reviewer','actor','input');
    actor.required=true;
    if(row.id===1) field('Assigned case worker','worker','input',prior?.worker);
    for(const label of row.fields)field(label,label,'input');
    if (row.recommendations) field('Decision needed from you (optional)', 'decision', 'input', prior?.decision || '');
    const note=field('Evidence, time range or reason','note','textarea');
    note.required=true; note.maxLength=4000;
    for(const input of form.elements)if(input.tagName==='INPUT')input.maxLength=150;
    const save=node('button','Save review');save.type='submit';
    form.append(save); form.oninput=()=>{dirty=true;for(const other of list.querySelectorAll('form'))if(other!==form)for(const input of other.elements)input.disabled=true;};
    form.onsubmit=async event=>{
      event.preventDefault();
      if(busy)return;
      busy=true;save.disabled=true;
      try {
        const body={...Object.fromEntries(new FormData(form)),cut:record.cut,revision:record.revision,
          sha256:record.sha256,artworkSignature:record.artworkSignature,assignment:record.rows[0].log[0]?.id,item:row.id,last:prior?.id||0};
        record=await request('/human/workflow',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        dirty=false; render();status('Saved #'+row.id+' locally. Studio approvals are unchanged.');
      } catch(e){status(e.message);}
      finally{busy=false;save.disabled=false;}
    };
    box.append(form);
    for(const event of row.log) box.append(node('p',event.stamp.slice(0,16).replace('T',' ')+' UTC · '+
      event.actor+' · '+stateNames[event.state]+(event.worker?' · Worker '+event.worker:'')+' — '+event.note,'wf-log'));
  }
  function render() {
    if(!record)return;
    const state=filter.value, q=search.value.trim().toLowerCase();
    const all=record.rows;
    const count=s=>all.filter(r=>r.state===s).length;
    const open=r=>['pending','blocked'].includes(r.state);
    const rows=all.filter(r=>(state==='all'||(state==='remaining'?r.baseline:state==='open'?open(r):state==='decision'?open(r)&&r.decision:state==='worker'?open(r)&&!r.decision:r.state===state)) &&
      (!q || (/^#?\d+$/.test(q)?r.id===Number(q.replace('#','')):[r.title,r.owner,r.group,r.before,r.action,r.finding.summary,r.decision,...(r.recommendations || []).flatMap(x=>[x.ref,x.rule,x.evidence])].join(' ').toLowerCase().includes(q))));
    $('wf-counts').replaceChildren(...Object.entries(stateNames).map(([k,v])=>node('span',count(k)+' '+v,'wf-'+k)));
    const c=record.caseBlockers;
    const evidence=$('wf-evidence');
    if (!c) evidence.replaceChildren(node('p','Restart Studio for updated workflow evidence.'));
    else evidence.replaceChildren(node('p',c.standards+' distinct blocked standards across '+c.cutsWithBlockers+
      ' cuts · '+c.instances+' blocked checks in total.'));
    if(record.staleEvidence?.length) evidence.append(node('p','Evidence needs refreshing for this revision · '+record.staleEvidence.join(', ')));
    if(record.publication){
      const platforms=Object.entries(record.publication.platforms);
      evidence.append(node('p',platforms.filter(([,ok])=>ok).length+'/'+platforms.length+' Scheduled · '+
        platforms.map(([name,ok])=>name+' '+(ok?'confirmed':'unconfirmed')).join(' · ')));
    }
    if(record.overrides?.length){
      const history=node('details');
      history.append(node('summary','Privacy override history for this revision'));
      for(const item of record.overrides) history.append(node('p',item.stamp+' · Recorded approval #'+item.id));
      evidence.append(history);
    }
    const worker=all[0].log[0];
    status(rows.length+' shown · '+all.filter(open).length+' outstanding. '+(worker?.worker?'Worker: '+worker.worker+'. ':'')+
      'Findings are advisory. Verification requires a recorded review.');
    list.replaceChildren();
    let group='';
    for(const r of rows) {
      if(group!==r.group){group=r.group;list.append(node('h3',group));}
      const card=node('details'), head=node('summary');
      head.append(node('span','#'+r.id),node('strong',r.title),node('small',r.owner),node('span',stateNames[r.state],'wf-'+r.state));
      card.append(head);list.append(card);
      card.ontoggle=()=>{
        if(!card.open || card.children.length>1)return;
        const box=node('div',null,'wf-details');
        const line=(label,value)=>{const p=node('p');p.append(node('strong',label+'  '),document.createTextNode(value));box.append(p);};
        line('Before',r.before);line('Action',r.action);
        if(r.decision) line('Requires your decision', r.decision);
        for(const control of r.recommendations || []){
          line(control.ref+' · '+control.kind,control.rule);
          line('Acceptance evidence',control.evidence);
        }
        if(r.finding.summary) line('Local finding',r.finding.summary);
        if(r.finding.evidence) line('Evidence',r.finding.evidence);
        if(r.finding.details){
          const d=r.finding.details;
          if([10,11,12,13].includes(r.id)){
            const events=Array.isArray(d)?d:[d];
            line('Review points',events.length+' candidates. Replay with surrounding context.');
            for(const point of events){
              const t=point.edit_time??point.edit_start;
              const b=node('button','Review '+clock(t));
              b.onclick=()=>{if(!discard())return;const item=catalog.find(c=>c.id===record.cut);
                if(!item||item.sha256!==record.sha256)return;
                dialog.close();selectCut(item);reviewJump(t);showReviewVideo();};
              box.append(b);
              const cues=point.cues||[...(point.preceding_cues||[]),point.question_cue,point.next_cue,...(point.following_cues||[])];
              line('Caption context',cues.filter(Boolean).map(c=>c.text).join('  ')||'Check original audio.');
            }
          }else if(r.id===77||r.id===78){
            line('Timing',d.duration_change_seconds+' seconds difference. '+d.method);
            line('Text and source map',[d.captions,d.narration,d.source_map].join(' '));
            for(const [key,name] of [['picture_changed_ranges','Picture'],['audio_changed_ranges','Sound']]){
              const times=d[key]||[];
              line(name,times.length+' changed ranges');
              for(const [start,end] of times){
                const b=node('button',clock(start)+' – '+clock(end));
                b.onclick=()=>{if(!discard())return;const item=catalog.find(c=>c.id===record.cut);
                  if(!item||item.sha256!==record.sha256){status('Reload Studio for the current cut.');return;}
                  dialog.close();selectCut(item);reviewJump(start);showReviewVideo();};
                box.append(b);
              }
            }
          }else if(!Array.isArray(d)){
            for(const [k,v] of Object.entries(d))line(k, r.id===66?('Missing fields — '+(Object.keys(v).filter(key=>!v[key]).join(', ')||'none')):JSON.stringify(v));
          }else for(const item of d)line('Detail',Object.entries(item).map(([k,v])=>k.replaceAll('_',' ')+' '+JSON.stringify(v)).join(' · '));
        }
        if([43,62].includes(r.id)&&r.finding.summary){
          const img=node('img');img.alt=r.id===43?'Mobile framing samples':'Artwork crop previews';
          img.onerror=()=>img.replaceWith(node('p','No current preview available.'));
          img.src='/human/workflow?cut='+encodeURIComponent(record.cut)+'&preview='+record.sha256+(r.id===62?'&art=1':'');
          box.append(img);
        }
        if(r.id===1)line('Scope','The worker assignment applies to the whole case.');
        if(r.id===3)line('First watch','Record unprompted observations and full playback coverage before reading existing feedback.');
        editor(r,box);card.append(box);
      };
    }
    if(!rows.length)list.append(node('p','No matching items. Change the filter or search.'));
  }
  async function load(){
    const id=++token; dirty=false; record=null;list.replaceChildren();$('wf-counts').replaceChildren();$('wf-evidence').replaceChildren();status('Loading review records…');
    try {
      const result=await request('/human/workflow?cut='+encodeURIComponent(select.value));
      if(id!==token)return;
      record=result;render();list.scrollTop=0;
    }catch(e){if(id===token)status(e.message);}
  }
  launch.hidden=false;
  document.addEventListener('studio-workflow',()=>{if(!dialog.open)launch.click();});
  launch.onclick=()=>{
    if(!catalog.length)return;
    const active=publishingProject?catalog.find(c=>c.project===publishingProject):cut;
    options(select,[...catalog].sort((a,b)=>a.project.localeCompare(b.project)||cutOrder(a)-cutOrder(b))
      .map(c=>[c.id,c.project+' · '+cutLabel(c)+' · '+c.revision]));
    select.value=(active||catalog[0]).id;
    search.value='';filter.value='open';dialog.showModal();load();
  };
  select.onchange=()=>{if(discard())load();else if(record)select.value=record.cut;};
  filter.onchange=search.oninput=()=>{if(discard()){dirty=false;render();list.scrollTop=0;}};
  $('wf-close').onclick=()=>{if(discard())dialog.close();};
  dialog.oncancel=e=>{if(!discard())e.preventDefault();};
  dialog.onclose=()=>{token++;dirty=false;};
})();
