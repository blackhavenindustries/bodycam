"""Schedule authorized Rumble videos. Default execution is offline and read-only."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile

from zoneinfo import ZoneInfo

from rumble_batch import digest

ZONE = ZoneInfo('America/Chicago')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(item):
    return item['video']['sha256'].lower()


def validate(batch, schedule, now):
    rows = batch.get('videos')
    if not isinstance(rows, list) or not rows:
        raise ValueError('No videos in batch')
    parts, hashes, titles = set(), set(), set()
    for row in rows:
        part, meta = row['part'], row['metadata']
        video_hash = identity(row)
        if part in parts or video_hash in hashes or meta['title'].casefold() in titles:
            raise ValueError('Duplicate part, video or title')
        parts.add(part)
        hashes.add(video_hash)
        titles.add(meta['title'].casefold())
        for key in ('video', 'cover'):
            asset = row[key]
            path = Path(asset['path'])
            if not path.is_absolute() or not path.is_file() or digest(path) != asset['sha256']:
                raise ValueError('Missing or changed ' + key)
        when = datetime.fromisoformat(schedule[str(part)])
        if when.utcoffset() is None or when.astimezone(ZONE).utcoffset() != when.utcoffset():
            raise ValueError('Schedule must contain the Chicago offset')
        local = when.astimezone(ZONE)
        if (when <= now or local.second or local.microsecond or local.minute % 5 or
                local.replace(fold=1 - local.fold).utcoffset() != local.utcoffset()):
            raise ValueError('Schedule must be a future unambiguous five-minute slot')
        if (meta.get('category') != 'News' or not meta['title'].strip() or len(meta['title']) > 100 or
                not meta['description'].strip() or len(meta['description']) > 5000 or
                not isinstance(meta['tags'], list) or len(meta['tags']) > 10):
            raise ValueError('Invalid metadata')
    if set(schedule) != {str(p) for p in parts}:
        raise ValueError('Schedule must cover the batch exactly')


def authorize(approval, batch_hash):
    return (isinstance(approval, dict) and approval.get('batch_sha256') == batch_hash and
            approval.get('account') == 'DonutDispatch' and approval.get('license') == 'rumble_only' and
            approval.get('visibility') == 'scheduled' and
            approval.get('authorize_upload') is True and approval.get('authorize_terms') is True and
            approval.get('no_exclusive_agreements') is True)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def run(batch, receipt, approval, batch_hash, ledger_path, driver, *, now=None):
    if not authorize(approval, batch_hash):
        raise ValueError('Batch-specific authorization and both declarations required')
    validate(batch, approval['schedule_by_part'], now or datetime.now(timezone.utc))
    ledger_path = Path(ledger_path)
    lock = ledger_path.with_suffix(ledger_path.suffix + '.lock')
    fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        ledger = read(ledger_path) if ledger_path.exists() else {'version': 1, 'items': {}}
        if ledger.get('version') != 1 or not isinstance(ledger.get('items'), dict):
            raise ValueError('Unrecognized upload ledger')
        known = receipt.get('videos', []) if receipt else []
        if receipt and str(receipt.get('account', '')).casefold().lstrip('@') != 'donutdispatch':
            raise ValueError('Receipt account mismatch')
        driver.verify_account()
        inventory = driver.inventory()
        if not inventory.get('complete') or inventory.get('account') != 'DonutDispatch':
            raise ValueError('Complete account inventory required')
        results = []
        for item in batch['videos']:
            key, title = identity(item), item['metadata']['title']
            known_hit = any(r.get('title', '').casefold() == title.casefold()
                            or r.get('video_sha256') == key for r in known)
            saved_hit = any(r.get('title', '').casefold() == title.casefold()
                            or r.get('video_sha256') == key for r in ledger['items'].values())
            live_hit = any(r.get('title', '').casefold() == title.casefold()
                           for r in inventory['videos'])
            if known_hit or saved_hit or live_hit:
                results.append({'part': item['part'], 'status': 'held_existing'})
                continue
            when = approval['schedule_by_part'][str(item['part'])]
            # Persist before file transfer. A crash remains uncertain and blocks a retry.
            ledger['items'][key] = {'title': title, 'video_sha256': key,
                                    'schedule': when, 'status': 'transfer_uncertain'}
            write_json(ledger_path, ledger)
            try:
                driver.prepare(item, when)
                ledger['items'][key]['status'] = 'submission_uncertain'
                write_json(ledger_path, ledger)
                driver.finish(item, when)
                result = driver.verify(item, when)
                if not result:
                    raise RuntimeError('Saved video not yet verified')
                ledger['items'][key].update(status='verified', remote=result)
                write_json(ledger_path, ledger)
                results.append({'part': item['part'], 'status': 'verified', 'remote': result})
                inventory['videos'].append({'title': title})
            except Exception:
                # Preserve the last durable uncertain state for human reconciliation.
                raise
        return {'results': results}
    finally:
        lock.unlink(missing_ok=True)


class SimulatedStudio:
    def __init__(self, failure=None):
        self.events = []
        self.failure = failure

    def verify_account(self):
        self.events.append('account')

    def inventory(self):
        self.events.append('inventory')
        return {'complete': True, 'account': 'DonutDispatch', 'videos': []}

    def prepare(self, item, scheduled):
        self.events.append(('prepare', item['part']))
        if self.failure == 'prepare':
            raise RuntimeError('Simulated transfer interrupted')

    def finish(self, item, scheduled):
        self.events.append(('finish', item['part']))
        if self.failure == 'finish':
            raise RuntimeError('Simulated submission interrupted')

    def verify(self, item, scheduled):
        self.events.append(('verify', item['part']))
        if self.failure == 'verify':
            return None
        return {'edit': '/video/' + str(1000 + item['part']) + '/edit', 'schedule': scheduled}


def simulate():
    with tempfile.TemporaryDirectory(prefix='rumble-simulation-') as tmp:
        root = Path(tmp)
        rows, schedules = [], {}
        for part in range(7):
            assets = {}
            for key in ('video', 'cover'):
                path = root / f'{part}-{key}'
                path.write_text(f'{part}-{key}', encoding='utf-8')
                assets[key] = {'path': str(path.resolve()), 'sha256': digest(path)}
            rows.append({'part': part, **assets, 'metadata': {'title': f'Example {part}',
                         'description': 'Simulated', 'tags': ['Example'], 'category': 'News'}})
            schedules[str(part)] = (datetime.now(ZONE) + timedelta(days=part + 2)).replace(
                hour=19, minute=0, second=0, microsecond=0).isoformat()
        approval = {'batch_sha256': 'simulation', 'authorize_upload': True,
                    'account': 'DonutDispatch', 'license': 'rumble_only', 'visibility': 'scheduled',
                    'authorize_terms': True, 'no_exclusive_agreements': True,
                    'schedule_by_part': schedules}
        driver = SimulatedStudio()
        result = run({'videos': rows}, None, approval, 'simulation', root / 'ledger.json', driver)
        return {'mode': 'simulation', 'uploads': 0, 'submissions_simulated': len(result['results']),
                'verified': sum(r['status'] == 'verified' for r in result['results']),
                'finish_calls_simulated': sum(isinstance(e, tuple) and e[0] == 'finish'
                                              for e in driver.events)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch')
    parser.add_argument('--receipt')
    parser.add_argument('--ledger', required=True)
    parser.add_argument('--approval')

    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--simulate', action='store_true', help='Run a synthetic seven-video local submission')
    args = parser.parse_args()
    if args.simulate and args.execute:
        parser.error('Simulation cannot use the live execute flag')
    if args.simulate:
        print(json.dumps(simulate()))
        return
    if not args.execute:
        print(json.dumps({'mode': 'offline', 'uploads': 0, 'message': 'Execute is disabled'}))
        return
    if not args.approval:
        parser.error('Execute needs batch approval')
    raw = Path(args.batch).read_bytes()
    batch_hash = hashlib.sha256(raw).hexdigest()
    batch = json.loads(raw.decode('utf-8-sig'))
    approval = read(args.approval)
    receipt_path = Path(args.batch).parent / 'rumble-verified.json'
    if receipt_path.exists():
        parser.error('Verified batch is protected against resubmission')
    receipt = read(args.receipt) if args.receipt else None
    if not authorize(approval, batch_hash):
        parser.error('Batch approval mismatch')
    from rumble_cli_driver import StudioCLI
    result = run(batch, receipt, approval, batch_hash, args.ledger, StudioCLI())
    print(json.dumps(result))


if __name__ == '__main__':
    main()
