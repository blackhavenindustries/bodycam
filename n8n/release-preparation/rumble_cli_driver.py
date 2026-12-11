"""Authorized jobs only. Use an existing Blackhaven Chrome DevTools session."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

from rumble_live import cli, pages, session_identity, value, STUDIO_ACCOUNT, HERE
from rumble_batch import digest


class StudioCLI:
    def __init__(self, command=cli):
        self.command = command
        self.prepared = None

    def js(self, expr, listing=False):
        return value(self.command('evaluate_script', expr, '--pageId',
                                  self.listing if listing else self.studio, '--output-format=json'))

    def verify_account(self):
        session_identity()
        if not re.search(r'--auto(?:Connect|-connect)', self.command('status'), re.I):
            raise ValueError('Chrome autoConnect is required')
        self.studio, self.listing = pages(json.loads(self.command('list_pages', '--output-format=json')))
        if self.js("""()=>[document.querySelector('[aria-label*="signed in as"]')?.ariaLabel,
                         Intl.DateTimeFormat().resolvedOptions().timeZone]""") != [STUDIO_ACCOUNT, 'America/Chicago']:
            raise ValueError('Check Studio account and Chicago time')
        if self.js("""()=>[...document.querySelectorAll('header a[href]')].filter(a=>a.pathname.startsWith('/user/')).map(a=>a.pathname)""", True) != ['/user/DonutDispatch']:
            raise ValueError('Check Rumble account')

    def inventory(self):
        self.verify_account()
        self.command('navigate_page', self.listing, '--type', 'reload')
        self.verify_account()
        data = self.js((HERE / 'rumble_status.js').read_text(encoding='utf-8'), True)
        clear = self.js("""()=>!document.querySelector('a[rel=next],.pagination a,[aria-label="Next page"]') &&
            ![...document.querySelectorAll('a,button')].some(b=>/^next( page)?$/i.test(b.innerText.trim())) &&
            (document.querySelectorAll('article').length>0 || /no videos|upload your first/i.test(document.body.innerText))""", True)
        if not clear or any(not v.get('title') for v in data['videos']):
            raise ValueError('Inventory missing or paginated')
        return dict(account='DonutDispatch', complete=True, videos=data['videos'])

    def uid(self, label):
        snapshot = self.command('take_snapshot', self.studio)
        found = re.findall(r'uid=(\d+_\d+)\s+' + label, snapshot)
        if len(found) != 1:
            raise ValueError('Missing or ambiguous Rumble control: ' + label)
        return found[0]

    def click(self, label):
        self.command('click', self.studio, self.uid(label))

    def file(self, label, asset):
        uid = self.uid(label)
        if digest(Path(asset['path'])) != asset['sha256']:
            raise ValueError('Changed asset')
        self.command('upload_file', self.studio, uid, asset['path'])

    def prepare(self, item, scheduled):
        self.verify_account()
        meta = item['metadata']
        if self.js("()=>!!document.querySelector('[role=dialog]')"):
            raise ValueError('Another upload is open')
        self.command('select_page', self.studio)
        if self.js("()=>document.body.innerText.includes('Upload Now')"):
            self.click('button "Upload Now"')
        else:
            self.click('button "Create"')
            self.click('menuitem "Upload Video ')
        self.file('button "Choose video file to upload"', item['video'])
        name = Path(item['video']['path']).name
        deadline = time.monotonic() + 43200
        while time.monotonic() < deadline:
            state = self.js("""()=>{let d=document.querySelector('[role=dialog]');
                if(!d || /upload failed|upload error/i.test(d.innerText))return 'error';
                return d.innerText.includes('Checks complete. No issues found.')?'ready':'waiting'}""")
            if state == 'ready':
                break
            if state == 'error':
                raise ValueError('Upload failed')
            time.sleep(5)
        else:
            raise TimeoutError('Rumble checks incomplete')
        fields = [name, meta['title'], meta['description'], ','.join(t.lstrip('#') for t in meta['tags'])]
        if not self.js("""async()=>{let [name,title,desc,tags]=""" + json.dumps(fields) + """;
            let d=document.querySelector('[role=dialog]');
            if(!d.innerText.includes(name)||!d.innerText.includes('/user/DonutDispatch'))return false;
            let pairs=[['input[placeholder^=Title]',title],['textarea',desc],['input[placeholder="Add tags"]',tags]];
            for(let [s,v] of pairs){let e=d.querySelector(s);
              Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value').set.call(e,v);
              e.dispatchEvent(new Event('input',{bubbles:true}))}
            await new Promise(r=>setTimeout(r,400));
            return pairs.every(([s,v])=>d.querySelector(s).value===v)}"""):
            raise ValueError('Metadata did not match')
        if meta['category'] != 'News':
            raise ValueError('Unsupported category')
        if not self.js("""()=>[...document.querySelectorAll('[role=dialog] button')].some(b=>b.innerText.trim()==='News')"""):
            self.click('button "Primary category')
            self.click('"News"')
        self.click('button "Upload thumbnail"')
        self.file('button "Continue"', item['cover'])
        for _ in range(15):
            if self.js("""()=>!!document.querySelector('img[alt="custom-thumbnail-preview"]')?.naturalWidth &&
                [...document.querySelectorAll('[role=dialog] button')].some(b=>b.innerText.trim()==='News')"""):
                break
            time.sleep(1)
        else:
            raise ValueError('Cover or category not confirmed')
        if not self.js("""()=>{let d=document.querySelector('[role=dialog]');
            return [d.querySelector('input[placeholder^=Title]').value,d.querySelector('textarea').value,
                    d.querySelector('input[placeholder="Add tags"]').value].every((v,i)=>v===""" +
                       json.dumps(fields[1:]) + """[i])}"""):
            raise ValueError('Rumble metadata changed after cover selection')
        self.click('button "Go to next step"')
        self.action(item, scheduled, 'prepare')
        self.prepared = (item['video']['sha256'], scheduled)

    def action(self, item, scheduled, action):
        when = datetime.fromisoformat(scheduled)
        if when <= datetime.now(timezone.utc):
            raise ValueError('Scheduled time has passed')
        data = dict(name=Path(item['video']['path']).name, action=action,
                    month=when.strftime('%B %Y'), day=f'{when.day:03d}',
                    slot=when.strftime('%I:%M %p').lstrip('0'),
                    expected=when.strftime('%A, %B %d, %Y ') + when.strftime('%I:%M%p').lstrip('0'))
        script = (HERE / 'rumble_schedule.js').read_text(encoding='utf-8')
        if self.js('async()=>await (' + script + ')(' + json.dumps(data) + ')') is not True:
            raise ValueError('Rumble schedule or licensing mismatch')

    def finish(self, item, scheduled):
        if self.prepared != (item['video']['sha256'], scheduled):
            raise ValueError('Unprepared job')
        self.verify_account()
        self.prepared = None
        self.action(item, scheduled, 'finish')

    def verify(self, item, scheduled):
        expected = datetime.fromisoformat(scheduled).strftime('%m/%d/%Y - %I:%M %p').lower()
        for pause in (4, 10, 20, 40, 60, 90):
            time.sleep(pause)
            matches = [r for r in self.inventory()['videos'] if r['title'] == item['metadata']['title']]
            if len(matches) > 1:
                raise ValueError('Ambiguous saved title')
            if matches and matches[0].get('scheduled') == expected:
                return {'link': matches[0]['link'], 'schedule': scheduled, 'status': 'Scheduled'}
        raise TimeoutError('Unverified submission. Review inventory before retry.')
