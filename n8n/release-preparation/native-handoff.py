"""Generate a local-only scheduling handoff from a release manifest."""
import argparse
import datetime as dt
import html
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import quote

from visible_hashtags import append_missing_hashtags

MARKER = '<!-- Bodycam local scheduling handoff v1 -->'
PLATFORMS = {'tiktok': 'TikTok', 'rumble': 'Rumble'}
COMPOSERS = {'tiktok': 'https://www.tiktok.com/tiktokstudio/upload', 'rumble': 'https://rumble.com/upload.php'}


def escape(value):
    return html.escape(str(value), quote=True)


def file_link(value, output_dir):
    p = Path(value)
    if not p.is_absolute() or not p.is_file():
        raise ValueError(f'Missing local file: {p}')
    try:
        return quote(os.path.relpath(p, output_dir).replace('\\', '/'), safe='/')
    except ValueError:
        return p.as_uri()


def copy_field(label, value):
    if isinstance(value, list):
        value = ' '.join(value)
    value = value or ''
    return f'<div class="field"><div class="field-top"><strong>{escape(label)}</strong><button type="button" data-copy="{escape(value)}">Copy</button></div><div class="text">{escape(value) or "<em>None</em>"}</div></div>'


def build(manifest_path, output):
    source = Path(manifest_path).resolve(strict=True)
    output = Path(output).resolve()
    if output == source:
        raise ValueError('Output cannot overwrite the manifest')
    if output.exists() and not output.read_text(encoding='utf-8').startswith('<!doctype html>\n' + MARKER):
        raise ValueError('Output exists and is not a recognized handoff page')
    data = json.loads(source.read_text(encoding='utf-8-sig'))
    entries = [r for r in data['destinations'] if r.get('destination') in PLATFORMS]
    if not entries:
        raise ValueError('No TikTok or Rumble entries in manifest')
    seen = set()
    def sort_key(row):
        instant = dt.datetime.fromisoformat(row['scheduled_at'].replace('Z', '+00:00'))
        if instant.utcoffset() is None:
            raise ValueError('Schedules must include an explicit UTC offset')
        key = (row['destination'], row['part'])
        if key in seen:
            raise ValueError(f'Duplicate destination and part: {key}')
        seen.add(key)
        return instant.timestamp(), row['destination'], row['part']
    entries.sort(key=sort_key)
    cards = []
    for row in entries:
        video = file_link(row['video']['path'], output.parent)
        cover = file_link(row['cover']['path'], output.parent)
        subtitle = file_link(row['subtitle']['path'], output.parent)
        if output in (Path(row['video']['path']).resolve(), Path(row['cover']['path']).resolve(), Path(row['subtitle']['path']).resolve()):
            raise ValueError('Output cannot overwrite media')
        fields = ''.join(copy_field(label, row.get(key)) for label, key in [('Title','title'), ('Description','description'), ('Hashtags','hashtags'), ('First comment','first_comment'), ('Pinned comment','pinned_comment')])
        combined = append_missing_hashtags(row.get('description', ''), row.get('hashtags', [])).strip()
        fields += copy_field('Description + hashtags', combined)
        fields += copy_field('Video path', row['video']['path'])
        fields += copy_field('Cover path', row['cover']['path'])
        platform = row['destination']
        if not row.get('issues'):
            fields += (f'<a href="{COMPOSERS[platform]}" target="_blank" rel="noopener noreferrer" '
                       f'referrerpolicy="no-referrer">Open {PLATFORMS[platform]} uploader</a>')
        issues = ''.join('<li>' + escape(issue) + '</li>' for issue in row.get('issues', []))
        warning = f'<div class="warning"><strong>Manifest review issues</strong><ul>{issues}</ul></div>' if issues else ''
        cards.append(f'''<article class="card"><div class="card-head"><div><span class="badge">{escape(PLATFORMS[row['destination']])}</span> <span class="part">Part {escape(row['part'])}</span><h2>{escape(row.get('title', ''))}</h2></div><div class="time"><time datetime="{escape(row['scheduled_at'])}">{escape(row['scheduled_at'])}</time><span class="past"></span></div></div>
<div class="layout"><div class="media"><video controls preload="metadata" playsinline src="{escape(video)}" poster="{escape(cover)}"></video><div class="links"><a href="{escape(video)}">Open video</a><a href="{escape(cover)}">Open cover</a><a href="{escape(subtitle)}">Open subtitle</a></div><p>Cover frame {escape(row.get('cover_frame', ''))} · {escape(row.get('cover_time', ''))}</p></div><div class="details">{warning}{fields}</div></div></article>''')
    page = '''<!doctype html>
''' + MARKER + '''
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Local scheduling handoff</title><style>
:root{color-scheme:light;font:16px/1.5 system-ui,sans-serif;color:#1f2937;background:#f4f4f0}*{box-sizing:border-box}body{margin:0}main{max-width:1200px;margin:auto;padding:36px 22px}header{margin-bottom:32px}h1{font-size:clamp(2rem,5vw,3.2rem);line-height:1.06;margin:8px 0 12px}h2{font-size:1.2rem;margin:8px 0 0}p{color:#53606c}.intro{max-width:75ch}.card{background:white;border:1px solid #deded6;border-radius:14px;padding:22px;margin:16px 0;box-shadow:0 3px 14px #1b222209}.card-head{display:flex;justify-content:space-between;gap:18px;margin-bottom:20px}.badge{background:#142c29;color:white;font-weight:700;font-size:.78rem;padding:4px 9px;border-radius:5px}.part{color:#53606c;font-size:.85rem}.time{text-align:right;font-weight:700;min-width:200px}.time time{display:block}.past{color:#a44723;font-size:.82rem}.layout{display:grid;grid-template-columns:minmax(180px,240px) 1fr;gap:26px}.media video{display:block;width:100%;max-height:360px;background:#101515;border-radius:8px}.media p{font-size:.85rem}.links{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.links a{color:#165d54;font-size:.87rem}.details{display:grid;grid-template-columns:1fr 1fr;gap:12px}.field{border:1px solid #e3e5e1;border-radius:8px;padding:12px;min-width:0}.field-top{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:.83rem}.text{white-space:pre-wrap;overflow-wrap:anywhere;margin-top:8px;font-size:.92rem}button{cursor:pointer;border:1px solid #c8d3cf;background:#f7faf8;border-radius:6px;padding:5px 10px;color:#194d45}button:focus-visible,a:focus-visible{outline:3px solid #d07832;outline-offset:2px}.warning{grid-column:1/-1;background:#fff4e9;padding:12px;border-radius:8px;color:#793c1a}.warning ul{margin-bottom:0}#notice{position:fixed;bottom:12px;right:12px;background:#142c29;color:white;border-radius:8px;padding:8px 12px}#notice:empty{display:none}@media(max-width:700px){.card-head{display:block}.time{text-align:left;margin-top:14px}.layout{grid-template-columns:1fr}.media video{max-width:220px}.details{grid-template-columns:1fr}}
</style></head><body><main><header><div>LOCAL HANDOFF · NO UPLOADS</div><h1>''' + escape(data.get('series', 'Release schedule')) + '''</h1><p class="intro">TikTok and Rumble entries, ordered by scheduled instant. Dates below display in America/Chicago. Past slots remain visible and need a new time before scheduling. Open the local files and copy each field into the destination's native scheduler.</p></header>''' + '\n'.join(cards) + '''</main><div id="notice" role="status" aria-live="polite"></div><script>
const fmt=new Intl.DateTimeFormat('en-US',{timeZone:'America/Chicago',dateStyle:'full',timeStyle:'short'});
for(const el of document.querySelectorAll('time')){const d=new Date(el.dateTime);el.textContent=fmt.format(d)+' · Chicago';if(d.getTime()<Date.now())el.parentElement.querySelector('.past').textContent='Past scheduled time — reschedule';}
for(const b of document.querySelectorAll('[data-copy]'))b.addEventListener('click',async()=>{const value=b.dataset.copy;let ok=false;try{if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(value);ok=true}}catch(e){}if(!ok){const t=document.createElement('textarea');t.value=value;t.style.position='fixed';t.style.left='-9999px';document.body.append(t);t.select();try{ok=document.execCommand('copy')}catch(e){}t.remove()}const n=document.getElementById('notice');n.textContent=ok?'Copied':'Copy unavailable; select the text manually';setTimeout(()=>n.textContent='',3000)});
</script></body></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=output.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(page)
        os.replace(temp, output)
    finally:
        if temp and temp.exists(): temp.unlink()
    return len(entries)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', help='Path to local release-manifest.json')
    parser.add_argument('--output', help='Output HTML path (default: native-scheduling-handoff.html beside manifest)')
    args = parser.parse_args()
    try:
        output = Path(args.output) if args.output else Path(args.manifest).resolve().parent / 'native-scheduling-handoff.html'
        count = build(args.manifest, output)
        print(f'Wrote {count} local entries to {output}')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Handoff generation failed: {exc}\n')
