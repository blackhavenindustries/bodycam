"""Shared private review requirements for a single exact export."""
import csv

fields=['Card','Cut','Revision','SHA256','Edit in','Edit out','Review question','Origin','Status','Observed evidence and actual range','Source file and seconds or record page','Smallest fix or reason to keep','Retest and remaining suggestion','Reviewer and date']

def requirements(c, i=0):
    cards=[]
    doc=c['id'].endswith('-long-form')
    prefix='D' if doc else 'S'+c['id'].split('-')[-1]
    d=float(c['duration'])
    def add(a,b,title,why,test,fail,origin='Reviewer preference'):
        cards.append(dict(id=prefix+'-'+str(len(cards)+1).zfill(3),i=i,start=a,end=min(d,b),title=title,why=why,test=test,fail=fail,origin=origin))
    add(0,7 if doc else 6,'What makes me keep watching?','Give context over moving incident footage.',
        'Identify the incident in 4–7 seconds. Check first sound and the handoff.' if doc else 'Measure at least three seconds of clear spoken hook. State its question without the title.',
        'Reject dead openings, invented stakes and promises the ending cannot answer.')
    for a in range(0,int(d+0.999999),60 if doc else 15):
        add(a,a+(60 if doc else 15),'What changed in this stretch?','Protect answers and reactions. Compress empty waiting.',
            'Play through both joins. Check every claim against its speaker or record, every caption and crop, privacy in motion, branding and each quiet interval of at least 0.8 seconds. Record exact defect times.',
            'Flag unexplained gaps, repeated narration, unsupported causality and lost dialogue. Keep the voice natural and speed labels truthful.','Continuous review')
    for issue in c.get('issues',[]):
        a=issue.get('time')
        if isinstance(a,(int,float)) and 0<=a<d:
            add(a,max(a+.1,issue.get('end') or a+3),issue.get('topic') or 'Studio finding','Verify whether this finding still applies.',issue.get('text') or 'Replay in context.','Retain uncertainty until verified.','Catalog issue '+str(issue.get('id','')))
    add(max(0,d-(35 if doc else 9)),d,'Does the ending pay off?','The video must stand on its own.',
        'Separate each person’s outcome and check the final 12-second disclaimer.' if doc else 'Point to the answer or reaction. Check the last frame, attribution and CTA placement. No standard end slide.',
        'Check captions, artwork and copy for contradictory claims. Never infer an outcome.')
    return sorted(cards,key=lambda r:r['start'])


def stamp(t):
    m,s=divmod(round(t*1000),60000)
    return f'{m:02}:{s/1000:06.3f}'.rstrip('0').rstrip('.')


def identity(c,r):
    return [r['id'],c['id'],c['revision'],c['sha256'],stamp(r['start']),stamp(r['end']),r['title'],r['origin']]


def queue_review(home,cut):
    folder=home/'style-review'/cut['sha256']
    folder.mkdir(exist_ok=True,parents=True)
    path=folder/(cut['id']+'.csv')
    with path.with_suffix('.tmp').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(fields)
        for row in requirements(cut):
            writer.writerow(identity(cut,row)+['Not checked','','','','',''])
    path.with_suffix('.tmp').replace(path)
