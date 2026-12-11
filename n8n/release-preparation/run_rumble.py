"""Run an isolated Rumble n8n job and its Windows browser bridge."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent


def write(path, data):
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    temp.replace(path)


def run_n8n(stage, mode):
    for name in ('rumble_job.py', 'rumble_rehearsal.py', 'rumble_status.py'):
        shutil.copyfile(HERE / name, stage / name)
    flow = json.loads((HERE / 'rumble-workflow.json').read_text(encoding='utf-8'))
    flow['id'] = 'rumble' + uuid.uuid4().hex
    write(stage / 'workflow.json', flow)
    write(stage / 'mode.json', {'mode': mode})
    podman = shutil.which('podman') or str(Path(os.environ['LOCALAPPDATA']) / 'Programs/Podman/podman.exe')
    cmd = [podman, 'run', '--rm', '--pull=never', '--network=none', '--user=1000:1000',
           '--env', 'N8N_DIAGNOSTICS_ENABLED=false', '--env', 'N8N_VERSION_NOTIFICATIONS_ENABLED=false',
           '--env', 'N8N_TEMPLATES_ENABLED=false', '--env', 'NODES_EXCLUDE=[]',
           '--volume', f'{stage}:/work:rw', 'localhost/bodycam-release-n8n:2.50.8',
           '/bin/sh', '-c', 'n8n import:workflow --input=/work/workflow.json && n8n execute --id=' + flow['id']]
    result = subprocess.run(cmd, capture_output=True, timeout=240)
    if result.returncode or not (stage / 'result.json').exists():
        raise RuntimeError('Podman n8n failed. Check the machine, local image and job inputs. ' +
                           result.stdout.decode('utf-8', 'replace')[-350:])
    return json.loads((stage / 'result.json').read_text(encoding='utf-8'))


def event(folder, message):
    with (folder / 'rumble-events.log').open('a', encoding='utf-8') as f:
        f.write(datetime.now(timezone.utc).isoformat() + ' ' + ' '.join(message.split()) + '\n')


def dispatch(folder, mode, approval, batch, receipt):
    cmd = [sys.executable, str(HERE / 'rumble_submit.py'), str(batch),
           '--ledger', str(folder / 'rumble-ledger.json')]
    if mode == 'simulate':
        cmd.append('--simulate')
    elif mode == 'submit' and approval and not receipt.exists():
        cmd.extend(['--execute', '--approval', str(approval.resolve(strict=True))])
    else:
        raise ValueError('No live authorization or existing receipt')
    output = json.loads(subprocess.run(cmd, check=True, stdout=subprocess.PIPE,
                                      text=True, encoding='utf-8').stdout)
    if mode == 'submit':
        sources = json.loads(batch.read_text(encoding='utf-8-sig'))['videos']
        records = verified_records(sources, output['results'])
        if records:
            with receipt.open('x', encoding='utf-8') as f:
                json.dump({'account': 'DonutDispatch', 'videos': records,
                           'source': 'All Videos after submission'}, f, indent=2)
    return output


def verified_records(sources, results):
    by_part = {s['part']: s for s in sources}
    records = []
    for result in results:
        if result['status'] != 'verified':
            continue
        row = by_part[result['part']]
        remote = result['remote']
        when = datetime.fromisoformat(remote['schedule'])
        records.append({'part': row['part'], 'title': row['metadata']['title'],
                        'video_sha256': row['video']['sha256'], 'link': remote['link'],
                        'status': 'Scheduled', 'zone': 'America/Chicago',
                        'scheduled': when.strftime('%A, %B %d, %Y %I:%M%p')})
    return records


def stop_monitor(folder):
    subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-File',
                    str(HERE / 'stop-rumble-monitor.ps1'), '-CaseFolder', str(folder)],
                   check=True, timeout=45)


def run(folder, mode, approval=None):
    folder = folder.resolve(strict=True)
    receipt = folder / 'rumble-verified.json'
    batch = folder / 'rumble-batch.json'
    state = folder / 'rumble-monitor.json'
    with tempfile.TemporaryDirectory(prefix='rumble-job-') as temp:
        stage = Path(temp)
        if receipt.exists():
            shutil.copyfile(receipt, stage / 'receipt.json')
        if mode == 'monitor':
            if not receipt.is_file():
                raise ValueError('Missing verified video receipt')
            if state.exists():
                shutil.copyfile(state, stage / 'previous.json')
            subprocess.run([sys.executable, str(HERE / 'rumble_live.py'), '--receipt', str(receipt),
                            '--output', str(stage / 'snapshot.json')], check=True, timeout=180)
            report = run_n8n(stage, mode)
            for change in report['changes']:
                event(folder, change)
            if not state.exists():
                event(folder, 'Monitoring started for %d videos' % len(report['results']))
            write(folder / 'rumble-status.json', json.loads((stage / 'snapshot.json').read_text(encoding='utf-8-sig')))
            write(state, report)
            health = 'ok'
            if report['all_seven_monetized']:
                stop_monitor(folder)
                health = 'complete'
                event(folder, 'All seven videos monetized. Recurring monitor disabled.')
            write(folder / 'rumble-health.json', {'status': health, 'observed_at': report['observed_at']})
            return report
        shutil.copyfile(batch, stage / 'batch.json')
        result = run_n8n(stage, mode)
        if mode == 'simulate':
            result['synthetic_test'] = dispatch(folder, mode, None, batch, receipt)
            return result
        if mode == 'check' or result['decision'] == 'hold':
            return result
        if hashlib.sha256(batch.read_bytes()).hexdigest() != result['batch_sha256'] or receipt.exists():
            raise ValueError('Inputs changed during screening')
        return dispatch(folder, mode, approval, batch, receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['monitor', 'check', 'simulate', 'submit'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--approval', type=Path)
    args = parser.parse_args()
    if (args.mode == 'submit') != bool(args.approval):
        parser.error('Only submit requires a specific approval file')
    try:
        print(json.dumps(run(args.folder, args.mode, args.approval)))
    except Exception as exc:
        if args.mode == 'monitor' and args.folder.is_dir():
            health = args.folder / 'rumble-health.json'
            if not health.exists() or json.loads(health.read_text(encoding='utf-8')).get('status') != 'failed':
                event(args.folder, 'Check failed. Verify Chrome, login, account, Podman and receipt. Prior results retained.')
            write(health, {'status': 'failed', 'attempted_at': datetime.now(timezone.utc).isoformat(),
                           'error': type(exc).__name__})
        raise


if __name__ == '__main__':
    main()
