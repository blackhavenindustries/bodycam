"""Compare a local Rumble batch to historical evidence without contacting Rumble."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

CHICAGO = ZoneInfo('America/Chicago')
CHECKS = ['edit path', 'title', 'description', 'tags', 'schedule',
          'Chicago timezone', 'account']


def chicago_time(value):
    """Parse the Studio display and reject inconsistent weekdays and DST folds."""
    match = re.fullmatch(
        r'(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), '
        r'(January|February|March|April|May|June|July|August|September|October|November|December) '
        r'(\d{1,2}), (\d{4}) (\d{1,2}):(\d{2})(AM|PM)', value)
    if not match:
        raise ValueError('Invalid Studio schedule')
    parsed = datetime.strptime(value, '%A, %B %d, %Y %I:%M%p')
    if parsed.strftime('%A') != match[1]:
        raise ValueError('Schedule weekday does not match date')
    local = parsed.replace(tzinfo=CHICAGO)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError('Ambiguous Chicago time')
    if local.astimezone(ZoneInfo('UTC')).astimezone(CHICAGO).replace(tzinfo=None) != parsed:
        raise ValueError('Invalid Chicago time')
    return local.isoformat()


def rehearsal(batch, receipt=None):
    rows = batch.get('videos')
    if not isinstance(rows, list) or len(rows) != 7:
        raise ValueError('Expected seven Rumble entries')
    parts = [r.get('part') for r in rows if isinstance(r, dict)]
    if len(parts) != 7 or any(type(p) is not int for p in parts) or set(parts) != set(range(7)):
        raise ValueError('Expected unique parts 0 through 6')
    hashes = []
    for row in rows:
        meta, video = row.get('metadata'), row.get('video')
        if not isinstance(meta, dict) or not isinstance(meta.get('title'), str) or not meta['title'].strip():
            raise ValueError('Missing title')
        if not isinstance(video, dict) or not re.fullmatch(r'[0-9a-f]{64}', video.get('sha256', '')):
            raise ValueError('Missing video hash')
        hashes.append(video['sha256'])
    if len(set(hashes)) != len(hashes):
        raise ValueError('Duplicate video hashes')
    if receipt is not None and (not isinstance(receipt, dict) or
            str(receipt.get('account', '')).casefold().lstrip('@') != 'donutdispatch' or
            not isinstance(receipt.get('videos'), list)):
        raise ValueError('Invalid Rumble receipt or account')
    observed = receipt.get('videos', []) if receipt else []
    if any(not isinstance(item, dict) for item in observed):
        raise ValueError('Invalid receipt entry')
    results = []
    for row in sorted(rows, key=lambda r: r['part']):
        title = row['metadata']['title']
        hits = [item for item in observed if item.get('part') == row['part'] or item.get('title') == title]
        item = hits[0] if len(hits) == 1 else {}
        edit = item.get('edit') if isinstance(item.get('edit'), str) else ''
        shared_edit = bool(edit) and sum(x.get('edit') == edit for x in observed) != 1
        try:
            scheduled = chicago_time(item.get('scheduled', ''))
        except (ValueError, TypeError):
            scheduled = None
        valid = bool(len(hits) == 1 and item.get('part') == row['part'] and
                     item.get('title') == title and item.get('status') == 'Scheduled' and
                     item.get('zone') == 'America/Chicago' and scheduled and
                     re.fullmatch(r'/video/\d+/edit', edit) and not shared_edit and
                     receipt.get('checks') == CHECKS and
                     item.get('checks') == [True] * len(CHECKS) and
                     all(type(v) is bool for v in item.get('checks', [])))
        results.append({
            'part': row['part'],
            'status': 'hold_existing_receipt' if hits else 'hold_live_inventory_required',
            'receipt_matches': valid,
            'scheduled_at': scheduled,
            'video_id': re.fullmatch(r'/video/(\d+)/edit', edit)[1] if
                        re.fullmatch(r'/video/(\d+)/edit', edit) else None,
            'visibility': 'scheduled' if valid else 'unknown',
            'asset_hash_verified_by_receipt': False,
        })
    return {'mode': 'offline_rehearsal', 'uploads': 0, 'live_inventory_checked': False,
            'historical_monetization': receipt.get('monetization') if receipt else None,
            'current_monetization': 'unknown', 'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch')
    parser.add_argument('receipt', nargs='?')
    args = parser.parse_args()
    read = lambda p: json.loads(Path(p).read_text(encoding='utf-8-sig'))
    print(json.dumps(rehearsal(read(args.batch), read(args.receipt) if args.receipt else None),
                     indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
