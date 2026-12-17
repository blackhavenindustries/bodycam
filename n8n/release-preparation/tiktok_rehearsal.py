"""Rehearse TikTok scheduling locally without contacting TikTok or a browser."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from visible_hashtags import append_missing_hashtags

CHICAGO = ZoneInfo('America/Chicago')


def studio_time(value):
    local = datetime.fromisoformat(value).astimezone(CHICAGO)
    hour = local.hour % 12 or 12
    zone = local.strftime('%z')
    offset = int(zone[:3])
    return f'{local:%b} {local.day}, {hour}:{local:%M} {local:%p} (GMT{offset:+d}) Chicago'


def rehearse(schedule, receipt=None, check_files=False, expected_account='@donut_dispatch'):
    rows = schedule.get('destinations')
    if not isinstance(rows, list) or not rows:
        raise ValueError('Schedule must contain destination rows')
    existing = receipt.get('results', []) if receipt else []
    if receipt and (not receipt.get('account') or not isinstance(existing, list)):
        raise ValueError('Invalid verification receipt')
    if receipt and receipt['account'].casefold().lstrip('@') != expected_account.casefold().lstrip('@'):
        raise ValueError('Receipt belongs to a different TikTok account')
    output, seen = [], set()
    for row in rows:
        if row.get('destination') != 'tiktok':
            continue
        part = row.get('part')
        if not isinstance(part, int) or part < 1 or part in seen:
            raise ValueError('TikTok parts must be unique positive integers')
        seen.add(part)
        value = row.get('scheduled_at', '')
        when = datetime.fromisoformat(value)
        if when.utcoffset() is None or when.utcoffset() != when.astimezone(CHICAGO).utcoffset():
            raise ValueError(f'Part {part} needs an offset-aware Chicago time')
        if when.second or when.microsecond or when.minute % 5:
            raise ValueError(f'Part {part} must use a five-minute scheduling slot')
        caption = row.get('caption') or append_missing_hashtags(row.get('description', ''), row.get('hashtags', []))
        if not caption.strip() or len(caption) > 4000:
            raise ValueError(f'Part {part} needs a caption within TikTok limits')
        for name in ('video', 'cover'):
            asset = row.get(name) or {}
            path = asset.get('path') if isinstance(asset, dict) else asset
            if not path or (check_files and not Path(path).is_file()):
                raise ValueError(f'Part {part} has a missing {name}')
        hits = [x for x in existing if x.get('part') == part]
        # Receipt evidence can only hold a potential duplicate, never clear one.
        status = 'hold_existing_receipt' if hits else 'hold_live_inventory_required'
        exact = len(hits) == 1 and hits[0].get('match') is True and hits[0].get('count') == 1 and hits[0].get('time') == studio_time(value)
        output.append({'part': part, 'scheduled_at': value, 'status': status,
                       'receipt_matches_time': exact, 'caption_characters': len(caption)})
    if not output:
        raise ValueError('No TikTok rows')
    return {'mode': 'offline_rehearsal', 'account_from_receipt': receipt.get('account') if receipt else None,
            'uploads': 0, 'live_inventory_checked': False, 'asset_files_checked': check_files, 'results': output}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('schedule')
    parser.add_argument('receipt', nargs='?')
    parser.add_argument('--check-files', action='store_true')
    parser.add_argument('--account', default='@donut_dispatch', help='Expected account on the receipt')
    parser.add_argument('--optional', action='store_true', help='Skip if neither optional input is present')
    parser.add_argument('--output')
    args = parser.parse_args()
    if args.optional and not Path(args.schedule).exists() and not (args.receipt and Path(args.receipt).exists()):
        result = {'mode': 'skipped', 'reason': 'No TikTok rehearsal inputs supplied', 'uploads': 0}
    else:
        receipt = read(args.receipt) if args.receipt and (not args.optional or Path(args.receipt).exists()) else None
        result = rehearse(read(args.schedule), receipt, args.check_files, args.account)
    content = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        Path(args.output).write_text(content, encoding='utf-8')
    print(content)


if __name__ == '__main__':
    main()
