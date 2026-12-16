"""Join conservative format assessments to ranked cases without counting camera overlap as story time."""
import hashlib
import json
from pathlib import Path
from footage_capacity import WORK
from rank_incidents import ROOT, RESEARCH


def runtime(n):
    if n is None:
        return "Unknown"
    h,s=divmod(round(n),3600)
    return f"{h}:{s//60:02d}:{s%60:02d}"


def attach(tabs):
    data=json.loads((WORK/'capacity.json').read_text(encoding='utf8'))
    assessment_file=RESEARCH/'footage-assessments.json'
    refs=json.loads(assessment_file.read_text(encoding='utf8')) if assessment_file.is_file() else {}
    cache=json.loads((WORK/'capacity-private-cache.json').read_text(encoding='utf8'))['entries']
    shared=cache.get('original.webm',{}).get('sha256')
    details=[['Incident','Format eligibility','Nine-minute assessment','Longest file','Exact copies removed','Distinct files','Raw runtime after exact deduplication','Prior evidence','Case ID']]
    def add(name,key,c,label,reason,prior):
        details.append([name,label,reason,runtime(c.get('longest_seconds')),c.get('duplicate_files',0),
                        c.get('unique_files',0),runtime(c.get('total_unique_seconds')),prior,key])
    for tab,idx in [('Priority',3),('Provisional and unmatched',2)]:
        rows=tabs[tab]
        rows[0].insert(idx,'Format eligibility')
        unmatched=iter(sorted(data['unmatched'],key=lambda c:Path(c['group'])))
        for row in rows[1:]:
            key=row[-1]
            name=row[1] if idx==3 else row[0]
            prior='Inventory only'
            label='Needs review'
            if key in data['cases']:
                c=data['cases'][key]
                r=refs.get(key,{})
                valid=bool(r.get('content')) and c.get('content_fingerprint')==r['content'] and not c['ambiguous']
                if r.get('shared_hash') and shared!=r['shared_hash']:
                    valid=False
                for path,h in r.get('evidence_hashes',{}).items():
                    f=ROOT/path
                    if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=h:
                        valid=False
                if valid:
                    label,reason=r['label'],r['reason']
                    prior='Prior review and inventory' if r['evidence'] else 'Inventory and case research'
                elif not c['ambiguous'] and c['total_unique_seconds'] is not None and 0<c['total_unique_seconds']<540:
                    label,reason='Shorts only','Even the combined video runtime is below nine minutes. Check context before using excerpts.'
                else:
                    reason='New or changed source set or review evidence. Reassess distinct scenes and overlap before assigning a format.'
                if row[14 if idx==3 else 3]!=c['files']:
                    raise ValueError('Inventory changed. Run footage_capacity.py again.')
            elif key in refs or row[2]!='Unmatched':
                c={}
                reason='No local video. Recheck the delivery.'
            else:
                c=next(unmatched)
                reason='Confirm the incident before assigning format. Multiple cameras may overlap.'
                if c['group']=='original.webm' and shared:
                    matches=[k for k,v in refs.items() if v.get('shared_hash')==shared]
                    if len(matches)==1:
                        label='Reference only'
                        row[1]='Verified shared source. Excluded from additional incident counts.'
                        row[2]='Linked to '+matches[0]
                        reason='Do not add shared footage to the agency runtime.'
            row.insert(idx,label)
            add(name,key,c,label,reason,prior)
    tabs["Footage"]=details
    return tabs
