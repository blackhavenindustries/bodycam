"""Build a local, reviewable Instagram Reel draft handoff without network access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def probe(video, ffprobe):
    output = subprocess.run(
        [str(ffprobe), '-v', 'error', '-select_streams', 'v:0',
         '-show_entries', 'stream=width,height:format=duration', '-of', 'json', str(video)],
        check=True, capture_output=True, text=True, timeout=60)
    info = json.loads(output.stdout)
    stream = info['streams'][0]
    return {'width': int(stream['width']), 'height': int(stream['height']),
            'duration_seconds': float(info['format']['duration'])}


def build(folder, ffprobe, probe_video=probe):
    folder = Path(folder).resolve(strict=True)
    previews = json.loads((folder / 'instagram-offline-preview.json').read_text(encoding='utf-8-sig'))
    manifest = json.loads((folder / 'release-manifest.json').read_text(encoding='utf-8-sig'))
    if manifest.get('producer') != 'Bodycam local release preparation' or manifest.get('version') != 1:
        raise ValueError('Unrecognized release manifest')
    entries = manifest['destinations']
    rows = [r for r in entries if r.get('destination') == 'youtube_shorts']
    expected = {r['part']: r for r in rows}
    incoming = previews['reels']
    if len(rows) != 6 or len(incoming) != 6 or set(expected) != set(range(1, 7)):
        raise ValueError('Expected six distinct source parts')
    if {r['part'] for r in incoming} != set(range(1, 7)):
        raise ValueError('Expected six distinct preview parts')
    results, used_paths = [], {'video': set(), 'cover': set()}
    for item in sorted(incoming, key=lambda r: r['part']):
        part = item['part']
        source = expected[part]
        preview = item['instagram_preview']
        if source.get('issues') or item['title'] != source['title']:
            raise ValueError(f'Part {part} source or title needs review')
        if preview.get('account') != 'donut_dispatch' or preview.get('enabled') is not False or preview.get('status') != 'local_only':
            raise ValueError(f'Part {part} is not a local Instagram preview')
        caption = source['title'] + '\n\n' + source['description']
        missing = [tag for tag in source['hashtags'] if tag not in caption.split()]
        if missing:
            caption += '\n\n' + ' '.join(missing)
        if preview['caption'] != caption or len(caption) > 2200:
            raise ValueError(f'Part {part} caption differs from source or exceeds Instagram limit')
        assets = {}
        for kind in ('video', 'cover'):
            asset = source[kind]
            path = Path(asset['path']).resolve(strict=True)
            if not path.is_relative_to(folder) or path.stat().st_size != asset['bytes'] or path.stat().st_size == 0:
                raise ValueError(f'Part {part} {kind} is outside the folder or changed')
            if path in used_paths[kind]:
                raise ValueError(f'Part {part} repeats a {kind} file')
            used_paths[kind].add(path)
            assets[kind] = {'path': str(path), 'bytes': path.stat().st_size, 'sha256': digest(path)}
        details = probe_video(assets['video']['path'], ffprobe)
        if (details['width'] != source['video']['width'] or details['height'] != source['video']['height']
                or abs(details['duration_seconds'] - source['video']['duration_seconds']) > 0.05
                or details['width'] >= details['height']):
            raise ValueError(f'Part {part} video metadata differs or is not vertical')
        offset = preview['thumb_offset_ms']
        if not isinstance(offset, int) or not 0 <= offset < details['duration_seconds'] * 1000:
            raise ValueError(f'Part {part} thumbnail offset is invalid')
        match = re.fullmatch(r'(\d+):([0-5]\d)\.(\d{2})', source['cover_time'])
        if not match:
            raise ValueError(f'Part {part} source cover time is invalid')
        minutes, seconds, centiseconds = map(int, match.groups())
        if offset != (minutes * 60 + seconds) * 1000 + centiseconds * 10:
            raise ValueError(f'Part {part} thumbnail offset differs from source')
        results.append({'part': part, 'title': source['title'], 'caption': caption,
                        'thumb_offset_ms': offset, 'video': {**assets['video'], **details},
                        'cover': assets['cover']})
    return {'mode': 'local_handoff', 'account': 'donut_dispatch', 'uploads': 0,
            'published': False, 'scheduled': False, 'reels': results}


def rehearsal(batch, receipt=None):
    """A receipt is historical evidence. It can hold an upload, never clear one."""
    if batch.get('account') != 'donut_dispatch' or not isinstance(batch.get('reels'), list):
        raise ValueError('Invalid Instagram handoff')
    if receipt is not None:
        if receipt.get('account') != batch['account'] or not isinstance(receipt.get('reels'), list):
            raise ValueError('Instagram receipt account or entries are invalid')
    existing = receipt.get('reels', []) if receipt else []
    results = []
    for row in batch['reels']:
        candidates = [item for item in existing if item.get('part') == row['part']
                      or item.get('video_sha256') == row['video']['sha256']
                      or ' '.join(item.get('caption', '').split()) == ' '.join(row['caption'].split())]
        results.append({'part': row['part'], 'status': 'hold_existing_receipt' if candidates
                        else 'hold_live_inventory_required',
                        'receipt_matches': len(candidates) == 1 and
                        candidates[0].get('caption') == row['caption'] and
                        candidates[0].get('video_sha256') == row['video']['sha256'] and
                        candidates[0].get('cover_sha256') == row['cover']['sha256']})
    return {'mode': 'offline_rehearsal', 'uploads': 0, 'live_inventory_checked': False,
            'results': results}


def scheduled_display(value):
    when = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if when.utcoffset() is None or when.second or when.microsecond:
        raise ValueError('Schedule must specify an offset and minute')
    local = when.astimezone(ZoneInfo('America/Chicago'))
    if local.utcoffset() != when.utcoffset():
        raise ValueError('Schedule offset does not match Chicago time')
    return f'{local:%a %b} {local.day}, {local.hour % 12 or 12}:{local:%M}{local:%p}'.lower()


def verify_schedule_text(text, rows, *, account, timezone):
    """Classify a visible Meta list. Missing and placeholder rows require review."""
    if account != 'donut_dispatch' or timezone != 'America/Chicago':
        raise ValueError('Instagram account or browser time zone is unconfirmed')
    normalized = ' '.join(text.replace('\u200b', '').split())
    results = []
    for row in rows:
        caption = ' '.join(row['caption'].split())
        pieces = normalized.split(caption)
        expected_time = scheduled_display(row['scheduled_at'])
        expected_tail = ' reel · donut_dispatch open dropdown '
        tail = pieces[1].lower() if len(pieces) == 2 else ''
        verified = bool(caption and tail.startswith(expected_tail) and
                        tail[len(expected_tail):].startswith(expected_time + ' public'))
        results.append({'part': row['part'], 'status': 'verified' if verified else 'hold_for_review'})
    return results


def verify_scheduled(context, rows, *, account, attempts=3):
    """Read the scheduled list with bounded reloads for Meta's transient labels."""
    from browser_connections import page_url, unique
    if not 1 <= attempts <= 5:
        raise ValueError('Expected one to five attempts')
    page = unique([p for p in context.pages if page_url(
        p.url, 'business.facebook.com', '/latest/posts/scheduled_posts')], 'scheduled Instagram list')
    for attempt in range(attempts):
        if attempt:
            page.wait_for_timeout(2500)
            page.reload(wait_until='domcontentloaded')
        timezone = page.evaluate('Intl.DateTimeFormat().resolvedOptions().timeZone')
        results = verify_schedule_text(page.locator('body').inner_text(), rows,
                                       account=account, timezone=timezone)
        if all(row['status'] == 'verified' for row in results):
            break
    return results


def prepare_composer(context, row, *, transfer=False, inventory_confirmed_empty=False):
    """Use a verified Blackhaven context. Never click Share, Schedule or Save."""
    from browser_connections import page_url, unique
    page = unique([p for p in context.pages if page_url(
        p.url, 'business.facebook.com', '/latest/reels_composer')], 'Instagram composer')
    def button(label):
        return page.get_by_role('button', name=label, exact=True)
    def check_account():
        selector = page.get_by_role('combobox', name='Facebook and Instagram donut_dispatch', exact=True)
        if not selector.is_visible() or ' '.join(selector.inner_text().replace('\u200b', '').split()) != 'donut_dispatch':
            raise ValueError('Confirm Instagram-only donut_dispatch selection')
    check_account()
    if not page.get_by_text('Upload video or photos to create a reel.', exact=True).is_visible():
        raise ValueError('Expected an empty composer')
    for key in ('video', 'cover'):
        if digest(Path(row[key]['path'])) != row[key]['sha256']:
            raise ValueError('Reel asset changed')
    if transfer is not True:
        return 'preflight_only'
    if inventory_confirmed_empty is not True:
        raise ValueError('Review the live account inventory before selecting media')
    with page.expect_file_chooser() as video:
        button('Add Video').click()
    video.value.set_files(row['video']['path'])
    page.get_by_text(Path(row['video']['path']).name, exact=True).wait_for()
    page.get_by_text('100%', exact=True).wait_for(timeout=1800000)
    editor = page.get_by_role('textbox', name=re.compile('Describe your reel'))
    if editor.inner_text().strip():
        raise ValueError('Existing caption requires review')
    editor.evaluate("""(e, caption) => {
        e.focus();
        const data = new DataTransfer();
        data.setData('text/plain', caption);
        e.dispatchEvent(new ClipboardEvent('paste', {clipboardData:data, bubbles:true, cancelable:true}));
    }""", row['caption'])
    editor.press('Escape')
    button('Upload image').click()
    with page.expect_file_chooser() as cover:
        page.get_by_role('link', name='Upload image', exact=True).click()
    cover.value.set_files(row['cover']['path'])
    page.get_by_role('link', name='Change image', exact=True).wait_for()
    check_account()
    if editor.inner_text().split() != row['caption'].split():
        raise ValueError('Caption changed during upload')
    page.get_by_text('No copyright issues were found.', exact=True).wait_for(timeout=300000)
    for _ in range(2):
        button('Next').click()
    button('Save as draft').wait_for()
    return 'unsaved_draft_unavailable' if button('Save as draft').is_disabled() else 'unsaved_review_required'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--ffprobe', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve() in {(args.folder / name).resolve() for name in ('release-manifest.json', 'instagram-offline-preview.json')}:
        raise ValueError('Output must not overwrite an input')
    result = build(args.folder, args.ffprobe)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'reels': len(result['reels']), 'uploads': 0, 'output': str(args.output)}))


if __name__ == '__main__':
    main()
