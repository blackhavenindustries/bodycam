"""Compare a read-only All Videos snapshot with a previously verified batch."""
from datetime import datetime
from rumble_rehearsal import chicago_time


def compare(receipt, snapshot):
    if receipt.get('account') != 'DonutDispatch' or snapshot.get('zone') != 'America/Chicago':
        raise ValueError('Unexpected account or browser time zone')
    observed = datetime.fromisoformat(snapshot['observed_at'].replace('Z', '+00:00'))
    if observed.utcoffset() is None:
        raise ValueError('Missing observation time zone')
    results = []
    for row in receipt['videos']:
        matches = [v for v in snapshot['videos'] if v.get('link') == row['link']
                   or v.get('title') == row['title']]
        item = matches[0] if len(matches) == 1 else {}
        same = item.get('link') == row['link'] and item.get('title') == row['title']
        expected = datetime.fromisoformat(chicago_time(row['scheduled']))
        schedule_ok = same and expected.strftime('%m/%d/%Y - %I:%M %p').lower() == item.get('scheduled')
        label = item.get('label', '') if same else ''
        status = {'ready to share. monetization pending': 'pending',
                  'monetized': 'monetized', 'ads free': 'ads_free',
                  'monetization rejected': 'rejected', 'monetization denied': 'rejected',
                  'monetization pending': 'pending'}.get(label.lower(), 'review')
        results.append({'part': row['part'], 'schedule_matches': schedule_ok,
                        'monetization': status, 'label': label})
    return {'observed_at': observed.isoformat(), 'results': results}
