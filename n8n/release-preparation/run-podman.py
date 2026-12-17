"""Run the local release-preparation n8n workflow in a disposable Podman container."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
PRODUCER = 'Bodycam local release preparation'


def run(config_name, distribution, image, tiktok_schedule=None, tiktok_receipt=None):
    config_path = Path(config_name).resolve(strict=True)
    config = json.loads(config_path.read_text(encoding='utf-8-sig'))
    output = Path(config['output_manifest'])
    if not output.is_absolute():
        raise ValueError('output_manifest must be an absolute Windows path')
    output = output.resolve()
    if output == config_path:
        raise ValueError('output_manifest must not overwrite the configuration')
    original_output = output.read_text(encoding='utf-8') if output.exists() else None
    if original_output is not None:
        try:
            previous = json.loads(original_output)
            if previous.get('producer') != PRODUCER or previous.get('version') != 1:
                raise ValueError('output_manifest exists but is not a recognized release manifest')
        except (json.JSONDecodeError, AttributeError) as exc:
            raise ValueError('output_manifest exists but is not a recognized release manifest') from exc

    if distribution:
        wsl = ['wsl.exe', '-d', distribution, '--exec']
        podman = wsl + ['podman']
        def mount_path(path):
            return subprocess.run(wsl + ['wslpath', '-a', str(path)], check=True, capture_output=True, text=True).stdout.strip()
        user_options = ['--userns=keep-id']
    else:
        executable = shutil.which('podman') or str(Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Podman' / 'podman.exe')
        if not Path(executable).is_file():
            raise ValueError('Windows Podman CLI was not found on PATH or in LOCALAPPDATA/Programs/Podman')
        podman = [executable]
        def mount_path(path):
            return str(path)
        user_options = ['--user=1000:1000']

    # A fresh n8n state and workflow ID per batch avoid cross-run execution history.
    with tempfile.TemporaryDirectory(prefix='bodycam-release-') as tmp:
        stage = Path(tmp)
        for script in ('prepare.py', 'youtube_batch.py', 'youtube_uploader.py', 'youtube_captions.py', 'instagram_reels.py', 'tiktok_rehearsal.py',
                       'visible_hashtags.py'):
            shutil.copyfile(HERE / script, stage / script)
        if tiktok_receipt and not tiktok_schedule:
            raise ValueError('A TikTok receipt requires a schedule')
        for source, name in ((tiktok_schedule, 'tiktok-schedule.json'), (tiktok_receipt, 'tiktok-verified.json')):
            if source:
                shutil.copyfile(Path(source).resolve(strict=True), stage / name)
        config['ffprobe'] = 'ffprobe'
        config['output_manifest'] = '/work/manifest.json'
        mounts = []
        substitutions = {}
        source_to_container = {}
        counter = 0
        variants = [v for r in config.get('youtube_batch', [])
                    for v in r.get('youtube_ab_test', {}).get('variants', [])]
        for group in (config.get('defaults', {}).values(), config.get('destinations', {}).values(), config.get('clips', []), config.get('youtube_batch', []), variants):
            for fields in group:
                for key in ('video', 'cover', 'subtitle'):
                    value = fields.get(key)
                    if not isinstance(value, str) or not value:
                        continue
                    source = Path(value)
                    if not source.is_absolute():
                        continue
                    source = source.resolve()
                    if source == output:
                        raise ValueError('output_manifest must not overwrite an input file')
                    if str(source) not in source_to_container:
                        counter += 1
                        container_path = f'/assets/media-{counter}{source.suffix.lower()}'
                        source_to_container[str(source)] = container_path
                        substitutions[container_path] = value
                        if source.is_file():
                            mounts.extend(['--volume', f'{mount_path(source)}:{container_path}:ro'])
                    fields[key] = source_to_container[str(source)]
        (stage / 'config.json').write_text(json.dumps(config, ensure_ascii=False), encoding='utf-8')
        workflow = json.loads((HERE / 'workflow.json').read_text(encoding='utf-8'))
        workflow_id = 'release' + uuid.uuid4().hex
        workflow['id'] = workflow_id
        for node in workflow['nodes']:
            if node['name'] == 'Prepare release and validate YouTube batch':
                node['parameters']['command'] = 'python3 /work/prepare.py /work/config.json'
            elif node['name'] == 'Rehearse TikTok offline':
                node['parameters']['command'] = 'python3 /work/tiktok_rehearsal.py /work/tiktok-schedule.json /work/tiktok-verified.json --optional --output /work/tiktok-rehearsal.json'
        (stage / 'workflow.json').write_text(json.dumps(workflow), encoding='utf-8')
        command = podman + ['run', '--rm', '--pull=never', '--network=none'] + user_options + [
                         '--env', 'N8N_DIAGNOSTICS_ENABLED=false', '--env', 'N8N_VERSION_NOTIFICATIONS_ENABLED=false',
                         '--env', 'N8N_TEMPLATES_ENABLED=false', '--env', 'NODES_EXCLUDE=[]',
                         '--volume', f'{mount_path(stage)}:/work:rw'] + mounts + [image, '/bin/sh', '-c',
                         'n8n import:workflow --input=/work/workflow.json && n8n execute --id=' + workflow_id]
        result = subprocess.run(command)
        if result.returncode:
            raise RuntimeError(f'n8n container failed with exit code {result.returncode}')
        manifest_path = stage / 'manifest.json'
        if not manifest_path.is_file():
            raise RuntimeError('n8n completed without producing a manifest')
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('producer') != PRODUCER or manifest.get('version') != 1:
            raise RuntimeError('n8n produced an unrecognized manifest')
        # Restore the user's paths, including in diagnostic messages.
        def restore(value):
            if isinstance(value, str):
                for internal, original in sorted(substitutions.items(), key=lambda pair: -len(pair[0])):
                    value = value.replace(internal, original)
                return value
            if isinstance(value, list):
                return [restore(item) for item in value]
            if isinstance(value, dict):
                return {key: restore(item) for key, item in value.items()}
            return value
        manifest = restore(manifest)
        content = json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'
        old = output.read_text(encoding='utf-8') if output.exists() else None
        if old != original_output:
            raise RuntimeError('output_manifest changed during execution; no output was replaced')
        changed = old != content
        if changed:
            output.parent.mkdir(parents=True, exist_ok=True)
            temp = None
            try:
                with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=output.parent, delete=False) as f:
                    temp = Path(f.name)
                    f.write(content)
                os.replace(temp, output)
            finally:
                if temp and temp.exists():
                    temp.unlink()
        rehearsal_path = stage / 'tiktok-rehearsal.json'
        if not rehearsal_path.is_file():
            raise RuntimeError('n8n completed without the TikTok rehearsal result')
        return {'output_manifest': str(output), 'changed': changed, 'destination_count': len(manifest['destinations']),
                'destinations_needing_review': sum(bool(item['issues']) for item in manifest['destinations']),
                'tiktok_rehearsal': json.loads(rehearsal_path.read_text(encoding='utf-8'))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', help='Absolute Windows path to the local JSON configuration')
    parser.add_argument('--distribution', help='Use rootless Podman in this WSL distribution instead of Windows Podman')
    parser.add_argument('--image', default='localhost/bodycam-release-n8n:2.50.8', help='Prebuilt local Podman image')
    parser.add_argument('--native-handoff', action='store_true', help='Refresh the TikTok and Rumble page for a validated series')
    parser.add_argument('--uploader-queues', action='store_true', help='Validate both GitHub uploader queues offline')
    parser.add_argument('--rehearse-youtube', action='store_true', help='Rehearse all YouTube entries against an in-memory server')
    parser.add_argument('--check-adapters', action='store_true', help='Check all supported destinations offline on Windows')
    parser.add_argument('--verify-youtube', action='store_true', help='Read existing YouTube schedules, files, captions, covers and playlist on Windows')
    parser.add_argument('--tiktok-schedule', help='Optional TikTok schedule for offline rehearsal')
    parser.add_argument('--tiktok-receipt', help='Optional saved verification receipt to hold known posts')
    parser.add_argument('--instagram-suite-folder', type=Path, help='Build the offline six-Reel local handoff after n8n exits')
    parser.add_argument('--rumble-case-folder', type=Path, help='Validate the full video and six Shorts locally without opening Rumble')
    parser.add_argument('--rumble-series-manifest', type=Path, help='Source manifest containing six Rumble entries')
    args = parser.parse_args()
    if bool(args.rumble_case_folder) != bool(args.rumble_series_manifest):
        parser.error('Supply both Rumble case folder and series manifest')
    if sys.platform != 'win32':
        parser.error('Run this entry point from Windows Python')
    try:
        result = run(args.config, args.distribution, args.image, args.tiktok_schedule, args.tiktok_receipt)
        if args.rumble_case_folder:
            folder = args.rumble_case_folder.resolve(strict=True)
            config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
            python = HERE.parents[1] / 'tools/uploader-venv/Scripts/python.exe'
            destination = folder / 'rumble-batch.json'
            subprocess.run([str(python), str(HERE / 'rumble_batch.py'), str(folder),
                            '--series-manifest', str(args.rumble_series_manifest.resolve(strict=True)),
                            '--ffprobe', config.get('ffprobe') or 'ffprobe', '--output', str(destination)], check=True)
            result['rumble_local_handoff'] = str(destination)
            from rumble_rehearsal import rehearsal as rehearse_rumble
            from rumble_status import compare
            receipt = folder / 'rumble-verified.json'
            evidence = json.loads(receipt.read_text(encoding='utf-8-sig')) if receipt.exists() else None
            result['rumble_rehearsal'] = rehearse_rumble(
                json.loads(destination.read_text(encoding='utf-8-sig')), evidence)
            snapshot = folder / 'rumble-status.json'
            if evidence and snapshot.exists():
                result['rumble_last_observation'] = compare(
                    evidence, json.loads(snapshot.read_text(encoding='utf-8-sig')))
        if args.instagram_suite_folder:
            from instagram_suite import build, rehearsal
            folder = args.instagram_suite_folder.resolve(strict=True)
            config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
            handoff = build(folder, config.get('ffprobe') or 'ffprobe')
            receipt = folder / 'instagram-suite-verified.json'
            evidence = json.loads(receipt.read_text(encoding='utf-8-sig')) if receipt.exists() else None
            result['instagram_rehearsal'] = rehearsal(handoff, evidence)
            destination = folder / 'instagram-suite-drafts.json'
            if destination.exists() and json.loads(destination.read_text(encoding='utf-8-sig')) != handoff:
                raise ValueError('Existing Instagram handoff differs. Review before replacing it.')
            if not destination.exists():
                with destination.open('x', encoding='utf-8') as stream:
                    json.dump(handoff, stream, indent=2, ensure_ascii=False)
            result['instagram_local_handoff'] = str(destination)
        if args.verify_youtube:
            python = HERE.parents[1] / 'tools/uploader-venv/Scripts/python.exe'
            subprocess.run([str(python), str(HERE / 'youtube_verify.py'), result['output_manifest']], check=True)
            result['youtube_audit'] = 'verified read-only'
        if args.check_adapters:
            python = HERE.parents[1] / 'tools/uploader-venv/Scripts/python.exe'
            subprocess.run([str(python), str(HERE / 'release_router.py'), result['output_manifest']], check=True)
            result['adapter_checks'] = 'offline only'
        if args.rehearse_youtube:
            python = HERE.parents[1] / 'tools/uploader-venv/Scripts/python.exe'
            subprocess.run([str(python), str(HERE / 'youtube_rehearsal.py'), result['output_manifest']], check=True)
            result['youtube_rehearsal'] = 'offline only'
        if args.uploader_queues:
            python = HERE.parents[1] / 'tools/uploader-venv/Scripts/python.exe'
            subprocess.run([str(python), str(HERE / 'uploader-queues.py'), result['output_manifest']], check=True)
            result['uploader_queues'] = str(Path(result['output_manifest']).parent / 'uploader-queues')
        if args.native_handoff:
            manifest_path = Path(result['output_manifest'])
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            rows = [row for row in manifest['destinations'] if row['destination'] in ('tiktok', 'rumble')]
            if not manifest.get('series') or not rows or any(row['issues'] for row in rows):
                raise ValueError('Handoff was not refreshed. Check the series manifest for missing or invalid entries.')
            subprocess.run([sys.executable, str(HERE / 'native-handoff.py'), str(manifest_path)], check=True)
            result['handoff'] = str(manifest_path.with_name('native-scheduling-handoff.html'))
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        parser.exit(1, f'Podman release preparation failed: {exc}\n')
