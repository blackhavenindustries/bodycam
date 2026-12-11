"""Pure n8n decision step. No browser, credentials, or upload transport."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from rumble_rehearsal import rehearsal, chicago_time
from rumble_status import compare


def monitor(receipt, snapshot, previous, now):
    report = compare(receipt, snapshot)
    seen = datetime.fromisoformat(report['observed_at'])
    if not -30 <= (now - seen).total_seconds() <= 600:
        raise ValueError('Expired observation')
    if previous and seen <= datetime.fromisoformat(previous['observed_at']):
        raise ValueError('Repeated observation')
    by_link = {v['link']: v for v in previous.get('results', [])}
    changes = []
    if not receipt['videos'] or len({v['link'] for v in receipt['videos']}) != len(receipt['videos']):
        raise ValueError('Missing or duplicate video identities')
    for row, source in zip(report['results'], receipt['videos']):
        link = source['link']
        old = by_link.get(link, {})
        row.update(link=link, title=source['title'])
        row['last_known'] = old.get('last_known') if row['monetization'] == 'review' else row['monetization']
        due = datetime.fromisoformat(chicago_time(source['scheduled']))
        row['schedule'] = ('matched' if row['schedule_matches'] else
                           'check' if seen < due else 'release time passed')
        if old and old['monetization'] != row['monetization']:
            changes.append(f"{source['title']} — {old['monetization']} → {row['monetization']}")
        if row['schedule'] == 'check' and old.get('schedule') != 'check':
            changes.append(source['title'] + ' — verify release time')
        if not old and row['monetization'] == 'review':
            changes.append(source['title'] + ' — unrecognized status')
    report['changes'] = changes
    rows = report['results']
    report['all_seven_monetized'] = (
        len(rows) == 7 and {r['part'] for r in rows} == set(range(7))
        and all(r['monetization'] == 'monetized' for r in rows))
    return report


def decide(root):
    def read(name, default=None):
        path = root / name
        return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default
    mode = read('mode.json')['mode']
    receipt = read('receipt.json')
    if mode == 'monitor':
        return monitor(receipt, read('snapshot.json'), read('previous.json', {}), datetime.now(timezone.utc))
    if mode not in ('simulate', 'submit', 'check'):
        raise ValueError('Unsupported job')
    result = rehearsal(read('batch.json'), receipt)
    result['batch_sha256'] = hashlib.sha256((root / 'batch.json').read_bytes()).hexdigest()
    result['decision'] = 'hold' if receipt is not None else 'require_verified_inventory'
    return result


if __name__ == '__main__':
    root = Path(__file__).parent
    (root / 'result.json').write_text(json.dumps(decide(root)), encoding='utf-8')
