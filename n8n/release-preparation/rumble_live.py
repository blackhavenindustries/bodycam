"""Collect a read-only Rumble status snapshot from the existing Blackhaven session."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
STUDIO_ACCOUNT = 'Open account menu, signed in as @DonutDispatch'


def cli(*args):
    node = shutil.which('node.exe') or shutil.which('node')
    if not node:
        raise RuntimeError('Node.js is unavailable')
    script = Path(node).parent / 'node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools.js'
    if not script.is_file():
        raise RuntimeError('Chrome DevTools CLI is unavailable')
    result = subprocess.run([node, str(script), *map(str, args)], capture_output=True,
                            text=True, encoding='utf-8', timeout=90)
    if result.returncode:
        raise RuntimeError('Chrome DevTools request failed')
    return result.stdout.strip()


def session_identity():
    """Check the named Chrome profile and the main Chrome process."""
    root = Path(os.environ['LOCALAPPDATA']) / 'Google/Chrome/User Data'
    state = json.loads((root / 'Local State').read_text(encoding='utf-8'))
    name = state['profile']['info_cache']['Profile 1']['name']
    if ' '.join(name.split()) != 'Blackhaven Industries':
        raise ValueError('Blackhaven Profile 1 is unavailable')
    query = r"""Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.ExecutablePath -eq 'C:\Program Files\Google\Chrome\Application\chrome.exe' -and $_.CommandLine -notmatch '--type=' } | Select-Object -ExpandProperty CommandLine"""
    process = subprocess.run(['powershell.exe', '-NoProfile', '-Command', query],
                             capture_output=True, text=True, timeout=20, check=True).stdout
    lines = [line for line in process.splitlines() if line.strip()]
    if len(lines) != 1 or not re.search(r'--profile-directory=(?:"Profile 1"|Profile 1)(?:\s|$)', lines[0], re.I):
        raise ValueError('Cannot establish the active Chrome Profile 1')
    if re.search(r'--user-data-dir(?:=|\s)', lines[0], re.I):
        raise ValueError('Custom Chrome data directory is not verified')


def value(result):
    data = json.loads(result)
    message = data.get('message', '')
    match = re.search(r'```json\s*([\s\S]*?)\s*```', message)
    if not match:
        raise ValueError('Unexpected Chrome response')
    return json.loads(match.group(1))


def pages(data):
    targets = {}
    for page in data.get('pages', []):
        url = urlparse(page.get('url', ''))
        if url.scheme != 'https':
            continue
        key = (url.hostname, url.path.rstrip('/'))
        if key in (('rumble.com', '/account/content'), ('studio.rumble.com', '/content')):
            if key in targets:
                raise ValueError('Multiple matching Rumble tabs')
            targets[key] = page['id']
    try:
        return targets[('studio.rumble.com', '/content')], targets[('rumble.com', '/account/content')]
    except KeyError as exc:
        raise ValueError('Open Rumble Studio Content and All Videos in Blackhaven Chrome') from exc


def collect(receipt, *, command=cli, verify_profile=session_identity):
    if receipt.get('account') != 'DonutDispatch' or not receipt.get('videos'):
        raise ValueError('Invalid Rumble receipt')
    status = command('status')
    match = re.search(r'^args=(\[.*\])$', status, re.MULTILINE)
    if 'daemon is running.' not in status or not match or not any(
            re.fullmatch(r'--auto(?:Connect|-connect)(?:=true)?', a, re.I) for a in json.loads(match.group(1))):
        raise ValueError('Chrome DevTools autoConnect session is unavailable')
    verify_profile()
    studio, listing = pages(json.loads(command('list_pages', '--output-format=json')))
    def read(page, expr):
        return value(command('evaluate_script', expr, '--pageId', page, '--output-format=json'))
    account = read(studio, '()=>document.querySelector(\'[aria-label*="signed in as"]\')?.ariaLabel')
    if account != STUDIO_ACCOUNT:
        raise ValueError('Rumble Studio account is not DonutDispatch')
    profile = '()=>[...document.querySelectorAll("header a[href]")].filter(a=>a.pathname.startsWith("/user/")).map(a=>[a.pathname,a.innerText.trim()])'
    if read(listing, profile) != [['/user/DonutDispatch', '@DonutDispatch']]:
        raise ValueError('Rumble All Videos account is not DonutDispatch')
    command('navigate_page', listing, '--type', 'reload', '--output-format=json')
    if read(listing, profile) != [['/user/DonutDispatch', '@DonutDispatch']]:
        raise ValueError('Rumble account changed during refresh')
    snapshot = read(listing, (HERE / 'rumble_status.js').read_text(encoding='utf-8'))
    now = datetime.now(timezone.utc)
    timestamp = datetime.fromisoformat(snapshot['observed_at'].replace('Z', '+00:00'))
    if timestamp.utcoffset() is None or abs((now - timestamp).total_seconds()) > 120:
        raise ValueError('Rumble observation is stale')
    if snapshot.get('zone') != 'America/Chicago' or not isinstance(snapshot.get('videos'), list):
        raise ValueError('Rumble snapshot has unexpected timezone or rows')
    for row in receipt['videos']:
        matches = [v for v in snapshot['videos'] if v.get('link') == row['link'] or v.get('title') == row['title']]
        if len(matches) != 1 or matches[0].get('link') != row['link'] or matches[0].get('title') != row['title']:
            raise ValueError('Rumble live inventory is incomplete or ambiguous')
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.resolve() == args.output.resolve():
        parser.error('Output must not overwrite the receipt')
    receipt = json.loads(args.receipt.read_text(encoding='utf-8-sig'))
    snapshot = collect(receipt)
    temporary = args.output.with_suffix(args.output.suffix + '.tmp')
    try:
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(temporary, args.output)
    finally:
        if temporary.exists():
            temporary.unlink()
    print(json.dumps({'observed_at': snapshot['observed_at'], 'videos': len(snapshot['videos']), 'output': str(args.output)}))


if __name__ == '__main__':
    main()
