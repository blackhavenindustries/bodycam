"""Bind explicit, private Studio decisions to exact review drafts. No publishing action."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import human_review as studio

PREFIX = re.compile(r'^\[studio-playback-v1 (confirm|override) ([a-f0-9]{64}|none)\](?: |$)')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def cut_ids(manifest):
    if not (studio.HOME / 'catalog.json').is_file():
        return {}
    cuts, media = studio.catalog()
    by_path = {media[c['video']]: c for c in cuts.values() if c.get('video') and not c.get('withheld')}
    result = {}
    for asset in manifest['assets']:
        if asset['kind'] == 'video':
            c = by_path.get(Path(asset['id']).resolve())
            if c and c['sha256'] == asset['sha256']:
                result[asset['id']] = c['id']
    return result


def bindings(path, manifest):
    cuts, media = studio.catalog()
    assets = {a['id']: a for a in manifest['assets']}
    draft = sha(path)
    for video, cut_id in cut_ids(manifest).items():
        cut = cuts[cut_id]
        binding = manifest['privacy_review']['artwork'].get(video)
        if not binding or not binding.get('gallery') or not cut.get('cover'):
            continue
        cover = media[cut['cover']]
        gallery = [media[o['url']] for o in cut['thumbnailOptions'] if not o.get('priorRevision')]
        if (cover != Path(binding['cover']).resolve() or
                sorted(gallery) != sorted(Path(p).resolve() for p in binding['gallery'])):
            continue
        names = [video, binding['cover'], *binding['gallery']]
        if any(n not in assets or Path(n).resolve() != (path.parent / assets[n]['path']).resolve()
               or sha(Path(n)) != assets[n]['sha256'] for n in names):
            continue
        token = hashlib.sha256(json.dumps([draft, cut_id, cut['revision'], cut['sha256']]).encode()).hexdigest()
        yield video, cut, dict(token=token, draft=manifest['revision'], revision=cut['revision'],
                               sha256=cut['sha256'], gallery=len(gallery))


def register(path):
    file = studio.HOME / 'catalog.json'
    if not file.exists():
        return []
    raw = file.read_bytes()
    rows = json.loads(raw.decode('utf-8-sig'))
    manifest = json.loads(path.read_text(encoding='utf-8-sig'))
    if manifest.get('status') != 'private review only':
        raise ValueError('Bind a private draft before review')
    ids = set(cut_ids(manifest).values())
    linked = {c['id']: data for _, c, data in bindings(path, manifest)}
    for row in rows:
        if row['id'] in ids:
            row.pop('playbackBinding', None)
        if row['id'] in linked:
            row['playbackBinding'] = linked[row['id']]
    if ids:
        tmp = file.with_suffix('.binding.tmp')
        tmp.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
        if file.read_bytes() != raw:
            raise ValueError('Studio changed during registration. Retry with current catalog.')
        os.replace(tmp, file)
    return sorted(linked)


def decisions(path, manifest):
    if not (studio.HOME / 'feedback.sqlite').is_file() or not (studio.HOME / 'catalog.json').is_file():
        return {}
    cuts, _ = studio.catalog()
    latest = {row['cut']: row for row in studio.records(cuts) if row.get('issue') == '__cut__'}
    if not any(PREFIX.match(row.get('text','')) for row in latest.values()):
        return {}
    result = {}
    for video, cut, data in bindings(path, manifest):
        row = latest.get(cut['id'])
        if not row or row.get('action') != 'approve' or cut.get('playbackBinding') != data:
            continue
        match = PREFIX.match(row.get('text',''))
        if not match or match[2] != data['token']:
            continue
        result[video] = dict(cut_id=cut['id'], note_id=row['id'], created=row['created'],
                             revision=cut['revision'], playback_confirmed=True, override=match[1]=='override',
                             reviewer='Local Studio reviewer', note=row['text'][match.end():], binding=data)
    return result


def overrides(manifest_path, manifest):
    return {k:v for k,v in decisions(manifest_path, manifest).items() if v['override']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('draft', type=Path)
    parser.add_argument('--register', action='store_true')
    args = parser.parse_args()
    if args.register:
        print('Registered', register(args.draft))
    print(json.dumps(decisions(args.draft, json.loads(args.draft.read_bytes())), indent=2))
