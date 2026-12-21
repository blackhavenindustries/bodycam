"""Build a private, read-only Studio review snapshot for an exact case ID."""
from style_cards import fields, requirements, stamp, identity
import argparse, csv, hashlib, html, json, os, re
from pathlib import Path
from urllib.parse import quote

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('case_id')
case=parser.parse_args().case_id
if not re.fullmatch(r'[A-Za-z0-9_-]+',case):
    parser.error('Use the exact Studio case ID')
catalog=json.loads((root/'analysis/human-review/catalog.json').read_text(encoding='utf-8-sig'))
cuts=[c for c in catalog if re.fullmatch(re.escape(case)+r'-(long-form|short-\d+)',c['id'])]
if not cuts:
    parser.error('No registered documentary or Shorts for this case ID')
cuts.sort(key=lambda c: -1 if c['id'].endswith('-long-form') else int(c['id'].split('-')[-1]))
base=(root/'deliverables').resolve()
home=base/Path(cuts[0]['video']).parts[1]
if not home.name.startswith(case+' - ') or not home.resolve().is_relative_to(base):
    parser.error('Unexpected case directory')
project=home.name.split(' - ',1)[1]
folder=home/'Validation'/'Studio review'
if not folder.resolve().is_relative_to(home.resolve()):
    parser.error('Invalid output path')
esc=html.escape
def link(p):
    if p.is_file() and p.resolve().is_relative_to(root):
        return quote(os.path.relpath(p,folder).replace(chr(92),'/'))
    return ''
cards=[]
for i,c in enumerate(cuts):
    p=root/c['video']
    if not p.resolve().is_relative_to(home.resolve()) or not p.is_file():
        parser.error('Missing or unexpected video for '+c['id'])
    with p.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=c['sha256']:
            parser.error('Changed video. Refresh Studio registration for '+c['id'])
    doc=c['id'].endswith('-long-form')
    prefix='D' if doc else 'S'+c['id'].split('-')[-1]
    c['label']=('Documentary' if doc else 'Short '+prefix[1:])+' · '+c['revision']
    c['src']=link(p)
    c['cap']=link(root/(c.get('captions') or ''))
    c['map']=link(p.with_suffix('.source-map.csv'))
    d=float(c['duration'])
    cards.extend(requirements(c,i))
cards.sort(key=lambda r:(r['i'],r['start']))
folder.mkdir(parents=True,exist_ok=True)
intro=(root/'docs/reviewer-validation.md').read_text(encoding='utf-8-sig')
(folder/'Agent handbook.md').write_text(intro.replace('(../templates/', '(../../../../templates/').replace('(production-workflow.md)', '(../../../../docs/production-workflow.md)').replace('(frame-privacy-review.md)', '(../../../../docs/frame-privacy-review.md)'),encoding='utf8')
guide=''
for line in intro.splitlines():
    if not line or line.startswith('|---'):
        continue
    text=esc(re.sub(r'\[([^]]+)\]\([^)]+\)',r'\1',line.replace('**','').replace('`','')))
    if line.startswith('|'):
        name,detail=text.strip('|').split('|')
        if name.strip()!='Check':
            guide+='<div class="box"><b>'+name+'</b><p>'+detail+'</p></div>'
    elif line.startswith('#'):
        guide+='<h2>'+text.strip('# ')+'</h2>'
    else:
        guide+='<p>'+text+'</p>'
data=[identity(cuts[r['i']],r)+['Not checked','','','','',''] for r in cards]
with (folder/'Review worksheet.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(fields);w.writerows(data)
page="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PROJECTNAME · Review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f3ee;color:#182c39;font:16px/1.53 system-ui,sans-serif}header{background:#102736;color:#faf9ef;padding:28px max(4vw,20px) 25px}small,.kicker{font:700 12px/1.5 system-ui;letter-spacing:.1em;text-transform:uppercase;color:#09685e}header small{color:#91e1cb}h1,h2,h3,p{margin:0 0 .62em}h1{font:500 clamp(30px,4vw,52px)/1.1 Georgia,serif;margin:9px 0 12px}header p{max-width:820px;color:#dce7e7}nav{display:flex;flex-wrap:wrap;gap:7px}button,select,a.pill{font:600 14px system-ui;color:inherit;background:white;cursor:pointer;border:1px solid #b8cbc8;border-radius:7px;padding:9px 12px}button:hover,a:hover{color:#057567}button:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #ec9940}header a{color:#a8ebdd}nav button{background:#254453;border:1px solid #466574;color:white}nav button.on,nav button:hover{background:#a5ecda;color:#102736}main{max-width:1460px;margin:auto;padding:24px 4vw 60px}#guide{max-width:1040px;margin:auto}h2{font:600 26px Georgia,serif;margin:1.25em 0 .6em}h3{font-size:20px;line-height:1.25}a{color:#07665e}table{border-collapse:collapse;width:100%;font-size:15px;background:white}td{vertical-align:top;width:33%;padding:12px;border:1px solid #d5dedb}tr:first-child{background:#d7eae5;font-weight:700}li{margin-bottom:10px}#inspect{display:grid;grid-template-columns:minmax(300px,43fr) minmax(330px,57fr);gap:24px}aside{position:sticky;top:14px;align-self:start}video{display:block;width:100%;max-height:52vh;background:#081720;border-radius:10px;margin:12px 0}article,details,.box{padding:20px;border:1px solid #d5dfdc;border-radius:12px;margin-bottom:14px;background:white}article.active{border:2px solid #098676;padding:19px}article p{font-size:15px}article .ref{color:#596970;font-size:14px}summary{cursor:pointer;font-weight:700}details p{margin:12px 0 0}.links{display:flex;gap:12px;flex-wrap:wrap;font-size:14px}.row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}textarea{width:100%;resize:vertical;font:15px system-ui;border:1px solid #bccdc8;padding:8px;border-radius:6px;margin:5px 0}label{display:block;font-size:13px;font-weight:600}#count{font-size:14px}#export,.seek{background:#09685e;color:white;border:0}#export:hover,.seek:hover{background:#154b47}#guide .box{border-left:5px solid #098676}.box p:last-child{margin:0}.tip{font-size:14px;color:#52626d;margin-top:12px}code{overflow-wrap:anywhere;font-size:12px}#guide a{overflow-wrap:anywhere}[hidden]{display:none!important}@media(max-width:810px){#inspect{display:block}aside{position:static}video{max-height:42vh}td{padding:6px;font-size:13px;overflow-wrap:anywhere}main{padding:15px}h3{font-size:18px}}@media print{nav,video,button,.tip,.row select{display:none}aside{position:static}#inspect{display:block}article,tr{break-inside:avoid}header{color:black;background:white}header p,header small{color:#333}}
</style>
<header><small>Donut Dispatch &nbsp; / &nbsp; Private review &nbsp; / &nbsp; CASEID</small><h1>PROJECTNAME</h1><p>Follow the question, find the evidence and keep the moments that change the story.</p><nav id="nav"></nav></header>
<main><div class="row"><div class="links"><a href="Agent%20handbook.md">Agent handbook</a><a href="Review%20worksheet.csv">Blank worksheet</a></div><div><span id="count"></span> &nbsp; <button id="export">Export notes</button></div></div>
<section id="guide"><div class="box"><b>Start with the film.</b> Watch each cut cold. Then choose its tab to revisit the exact local video with a two-second lead-in. The times on the buttons belong to the registered edits. Check earlier decisions against the source map before carrying them forward.<p class="tip">Notes stay in this tab until you export them. Nothing is sent to Studio. Keep this book in its Validation folder for playback.</p></div>GUIDE</section>
<section id="inspect" hidden><aside><div class="kicker" id="cut"></div><video controls preload="metadata" id="movie" playsinline></video><div class="row"><b id="clock"></b><button id="restart">From beginning</button></div><div class="links" id="links"></div><p class="tip">Use normal playback with sound. Each jump includes two seconds of lead-in and continues past the selected interval. Enter the reviewer as Name | YYYY-MM-DD. Export before closing. These notes never approve a cut.</p><details><summary>Exact video hash</summary><code id="digest"></code></details></aside><section id="cards"></section></section></main>
<script>
const cuts=CUTDATA, cards=CARDS, sheet=SHEET, fields=FIELDS;
const $=id=>document.getElementById(id);
function make(tag,txt,cls){let a=document.createElement(tag);a.textContent=txt;if(cls)a.className=cls;return a}
function count(){$('count').textContent=sheet.filter(r=>r[8]!=='Not checked').length+' / '+sheet.length+' assessed'}
function seek(t){let m=$('movie');m.currentTime=Math.max(0,t-2);m.play().catch(()=>$('clock').textContent='Press play or open the local video.')}
function show(i){
 let m=$('movie');m.pause();$('guide').hidden=i!==-1;$('inspect').hidden=i===-1;
 [...$('nav').children].forEach((b,j)=>{b.classList.toggle('on',j===i+1);b.setAttribute('aria-pressed',j===i+1)});
 if(i===-1)return;
 let c=cuts[i];m.src=c.src;$('cut').textContent=c.label+' · '+c.durationLabel;$('digest').textContent=c.sha256;
 $('links').replaceChildren();for(const [text,url] of [['Local video',c.src],['Captions',c.captions],['Source map',c.map],['Studio','http://127.0.0.1:8786/#cut='+c.id]]){if(!url)continue;let a=make('a',text);a.href=url;a.target='_blank';a.rel='noopener';$('links').append(a)}
 $('cards').replaceChildren();
 cards.forEach((r,j)=>{if(r.i!==i)return;
 let a=make('article',''),bar=make('div','','row'),btn=make('button','▶  '+sheet[j][4]+' – '+sheet[j][5],'seek');
 btn.onclick=()=>{document.querySelectorAll('article.active').forEach(x=>x.classList.remove('active'));a.classList.add('active');seek(r.start)};
 bar.append(make('small',r.id),btn);a.append(bar,make('h3',r.title),make('p',r.origin,'ref'));
 for(let [title,txt] of [['Why',r.why],['Verify',r.test],['Watch for',r.fail]]){let p=make('p','');p.append(make('b',title+'  '),document.createTextNode(txt));a.append(p)}
 let sel=make('select','');sel.setAttribute('aria-label',r.id+' review status');
 for(let s of ['Not checked','Verified','Fix','Unverified','Decision','N/A'])sel.append(make('option',s));
 sel.value=sheet[j][8];sel.onchange=()=>{sheet[j][8]=sel.value;count()};
 let det=make('details','');det.append(make('summary','Evidence and next steps'));
 for(let k=9;k<fields.length;k++){let label=make('label',fields[k]),t=make('textarea','');t.rows=2;t.value=sheet[j][k];t.oninput=()=>sheet[j][k]=t.value;label.append(t);det.append(label)}
 a.append(sel,det);$('cards').append(a)
 })
}
$('movie').ontimeupdate=()=>{let t=$('movie').currentTime;$('clock').textContent=String(Math.floor(t/60)).padStart(2,'0')+':'+(t%60).toFixed(2).padStart(5,'0')};
$('restart').onclick=()=>seek(0);
['Review style',...cuts.map(x=>x.label)].forEach((s,i)=>{let b=make('button',s);b.onclick=()=>show(i-1);$('nav').append(b)});
$('export').onclick=()=>{let q=v=>'"'+String(v).replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';let csv=[fields,...sheet].map(row=>row.map(q).join(',')).join('\\r\\n');let a=make('a','');a.href=URL.createObjectURL(new Blob(['\\ufeff',csv],{type:'text/csv;charset=utf-8'}));a.download='CASEID-review.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)};
count();show(-1)
</script></html>"""
def js(x):return json.dumps(x,ensure_ascii=False).replace('</','<\\/')
page=page.replace('GUIDE',guide).replace('CUTDATA',js([dict(id=c['id'],label=c['label'],src=c['src'],captions=c['cap'],map=c['map'],sha256=c['sha256'],durationLabel=stamp(c['duration'])) for c in cuts])).replace('CARDS',js(cards)).replace('SHEET',js(data)).replace('FIELDS',js(fields))
page=page.replace('PROJECTNAME',esc(project)).replace('CASEID',case)
(folder/'Review.html').write_text(page,encoding='utf8')
print(len(cards),len(cuts),len(page))
from urllib.parse import unquote
