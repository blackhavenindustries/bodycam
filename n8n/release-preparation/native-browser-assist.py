"""Inspect a native scheduling page and optionally fill guarded metadata only."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

URLS = {'tiktok': 'https://www.tiktok.com/tiktokstudio/upload', 'rumble': 'https://rumble.com/upload.php'}


def cli_base():
    node = shutil.which('node.exe') or shutil.which('node')
    if not node:
        raise ValueError('Node.js is not on PATH')
    cli = Path(node).parent / 'node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools.js'
    if not cli.is_file():
        raise ValueError('chrome-devtools CLI was not found beside Node.js')
    return [node, str(cli)]


def cli(*args):
    result = subprocess.run(cli_base() + list(args), capture_output=True, text=True, encoding='utf-8', timeout=45)
    if result.returncode:
        raise RuntimeError('Chrome DevTools command failed: ' + result.stderr.strip()[:1000])
    return result.stdout.strip()


def verify_session(status):
    if 'daemon is running.' not in status:
        raise ValueError('Start the existing Chrome DevTools daemon in autoConnect mode first')
    match = re.search(r'^args=(\[.*\])$', status, re.MULTILINE)
    if not match or not any(re.fullmatch(r'--auto(?:Connect|-connect)(?:=true)?', a, re.I) for a in json.loads(match.group(1))):
        raise ValueError('The running Chrome DevTools daemon is not verified as autoConnect')


def choose_page(data, platform, requested=None):
    pages = data.get('pages')
    if not isinstance(pages, list):
        raise ValueError('Chrome DevTools did not return a structured page list')
    host = 'www.tiktok.com' if platform == 'tiktok' else 'rumble.com'
    matches = []
    for page in pages:
        url = urlparse(page.get('url', ''))
        if url.scheme == 'https' and url.hostname == host and url.path == urlparse(URLS[platform]).path:
            if requested is None or page.get('id') == requested:
                matches.append(page)
    if len(matches) != 1:
        raise ValueError('Expected exactly one matching native page; specify --page-id or open it explicitly')
    return matches[0]['id']


def result_from_cli(text):
    data = json.loads(text)
    chunks = data if isinstance(data, list) else [data]
    for chunk in chunks:
        if isinstance(chunk, dict):
            chunk = chunk.get('message') or chunk.get('text', '')
        if isinstance(chunk, str):
            match = re.search(r'```json\s*([\s\S]*?)\s*```', chunk)
            if match:
                return json.loads(match.group(1))
    raise ValueError('Unexpected evaluate_script response')


def read_manifest(path, platform, part):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    rows = [r for r in data['destinations'] if r.get('destination') == platform and r.get('part') == part]
    if len(rows) != 1:
        raise ValueError('Manifest must contain exactly one entry for this platform and part')
    return rows[0]


def make_script(row, platform, account, action):
    params = {'platform': platform, 'account': account.lstrip('@'), 'filename': Path(row['video']['path']).name, 'action': action}
    if action == 'fill':
        if platform != 'rumble' or row.get('issues') or row.get('status') != 'ready_for_manual_review':
            raise ValueError('Metadata entry requires a validated Rumble row')
        params.update(title=row['title'], description=row['description'], size=row['video']['bytes'])
    payload = json.dumps(params, ensure_ascii=True)
    return r'''() => {
      const p = PAYLOAD;
      const goodHost = location.protocol === 'https:' && (p.platform === 'rumble' ? location.hostname === 'rumble.com' && location.pathname === '/upload.php' : location.hostname === 'www.tiktok.com' && location.pathname.startsWith('/tiktokstudio'));
      if (!goodHost) return {error:'Unexpected page location'};
      const visible = e => !!(e && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).display !== 'none');
      const clean = x => (x || '').trim().toLowerCase();
      let account = false;
      if (p.platform === 'rumble') {
        const profiles = [...document.querySelectorAll('header a[href]')].filter(e=>e.origin===location.origin && e.pathname.startsWith('/user/') && e.textContent.trim().startsWith('@'));
        account = profiles.length===1 && clean(profiles[0].pathname) === '/user/'+clean(p.account) && clean(profiles[0].textContent)==='@'+clean(p.account);
      } else {
        const profiles = [...document.querySelectorAll('a[href]')].filter(visible).map(e => {try{return new URL(e.href, location.href).pathname}catch{return ''}}).filter(x=>/^\/@[^/]+\/?$/.test(x));
        const handles = [...new Set(profiles.map(x=>clean(x.replace(/^\/@|\/$/g,''))))];
        account = handles.length === 1 && handles[0] === clean(p.account);
      }
      if (p.action === 'open-menu') {
        if (p.platform !== 'tiktok') return {error:'Profile menu only applies to TikTok'};
        const buttons = [...document.querySelectorAll('button[aria-haspopup="dialog"]')].filter(visible);
        if (buttons.length !== 1) return {error:'Profile menu button not unique'};
        buttons[0].click(); return {profile_menu_opened:true, recheck_required:true};
      }
      const selected = [...document.querySelectorAll(p.platform==='rumble'?'input#Filedata[type=file]':'input[type=file]')].flatMap(e=>[...e.files]);
      const files = selected.map(f=>f.name);
      const clip = files.some(x=>clean(x)===clean(p.filename));
      const visibleFields = sel => [...document.querySelectorAll(sel)].filter(e=>visible(e) && !e.disabled && !e.readOnly);
      const title = p.platform === 'rumble' ? visibleFields('input#title') : [];
      const description = p.platform === 'rumble' ? visibleFields('textarea#description') : [];
      const schedule = p.platform === 'rumble' ? document.querySelector('#scheduler_datetime') : null;
      const result = {account_match:account, clip_match:clip, observed_filenames:files, title_field_available:title.length===1, description_field_available:description.length===1, visible_schedule:schedule && visible(schedule) ? schedule.value : null};
      if (!account) { result.error='Account not verified on page'; return result; }
      if (p.action === 'fill') {
        if (!clip || selected.length!==1 || selected[0].size!==p.size) { result.error='Expected video name and size not verified'; return result; }
        if (title.length!==1 || description.length!==1) { result.error='Unique verified metadata fields unavailable'; return result; }
        if ((title[0].value && title[0].value!==p.title) || (description[0].value && description[0].value!==p.description)) return {error:'Existing copy differs; review manually'};
        for (const [e, value] of [[title[0],p.title],[description[0],p.description]]) {
          const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(proto,'value').set.call(e,value);
          e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}));
        }
        result.filled = true;
        result.title_readback = title[0].value;
        result.description_readback = description[0].value;
        result.filled = result.title_readback === p.title && result.description_readback === p.description;
        if (!result.filled) result.error='Metadata readback did not match';
      }
      return result;
    }'''.replace('PAYLOAD', payload, 1)


def evaluate(page_id, script):
    path = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', suffix='.js', delete=False) as f:
            f.write(script)
            path = f.name
        output = cli('evaluate_script', '--sourcePath', path, '--pageId', str(page_id), '--waitForStableDom=false', '--output-format=json')
        return result_from_cli(output)
    finally:
        if path: Path(path).unlink(missing_ok=True)


def self_test():
    verify_session('chrome-devtools-mcp daemon is running.\nargs=["--autoConnect"]')
    try: verify_session('chrome-devtools-mcp daemon is running.\nargs=[]')
    except ValueError: pass
    else: raise AssertionError('Unverified connection accepted')
    pages = {'pages':[{'id':16,'url':'https://www.tiktok.com/tiktokstudio/upload'}, {'id':17,'url':'https://evil.example/upload.php'}]}
    assert choose_page(pages,'tiktok') == 16
    try: choose_page(pages,'rumble')
    except ValueError: pass
    else: raise AssertionError('Wrong host accepted')
    assert result_from_cli(json.dumps(['Script ran on page and returned:\n```json\n{"account_match":false}\n```']))['account_match'] is False
    assert 'input#title' in make_script({'video':{'path':'C:/x.mp4'}},'rumble','owner','inspect')
    print('Offline fixture checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', nargs='?')
    parser.add_argument('--platform', choices=URLS)
    parser.add_argument('--part', type=int)
    parser.add_argument('--account', help='Exact expected handle for this platform')
    parser.add_argument('--page-id', type=int)
    parser.add_argument('--profile-verified', action='store_true', help='Confirm the autoConnected browser is Chrome Profile 1')
    parser.add_argument('--open-page', action='store_true', help='Explicitly open the native upload page')
    parser.add_argument('--open-profile-menu', action='store_true', help='Explicitly open the unique TikTok profile menu')
    parser.add_argument('--fill-metadata', action='store_true', help='Explicitly fill only verified title and description fields')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test(); sys.exit(0)
    if not (args.manifest and args.platform and args.part and args.account and args.profile_verified):
        parser.error('manifest, --platform, --part, --account and --profile-verified are required')
    if sum((args.open_page, args.open_profile_menu, args.fill_metadata)) > 1:
        parser.error('Choose at most one explicit action')
    try:
        row = read_manifest(args.manifest, args.platform, args.part)
        verify_session(cli('status'))
        pages = json.loads(cli('list_pages', '--output-format=json'))
        if args.open_page:
            previous = {page['id'] for page in pages['pages']}
            cli('new_page', URLS[args.platform], '--output-format=json')
            pages = json.loads(cli('list_pages', '--output-format=json'))
            pages['pages'] = [page for page in pages['pages'] if page['id'] not in previous]
        page_id = choose_page(pages, args.platform, None if args.open_page else args.page_id)
        action = 'open-menu' if args.open_profile_menu else 'fill' if args.fill_metadata else 'inspect'
        observed = evaluate(page_id, make_script(row, args.platform, args.account, action))
        print(json.dumps({'platform': args.platform, 'part': args.part, 'expected_account': args.account,
                          'expected_filename': Path(row['video']['path']).name, 'scheduled_at': row['scheduled_at'],
                          'schedule_action': 'manual', 'page_id': page_id, 'page': observed}, ensure_ascii=False, indent=2))
        if observed.get('error'): sys.exit(1)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        parser.exit(1, f'Native browser assist failed: {exc}\n')
