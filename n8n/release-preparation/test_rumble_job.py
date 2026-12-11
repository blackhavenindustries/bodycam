import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from rumble_job import monitor
from rumble_cli_driver import StudioCLI


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
        row = dict(part=1, title='One', link='https://rumble.com/shorts/v123')
        self.receipt = dict(account='DonutDispatch', videos=[
            dict(row, scheduled='Friday, December 11, 2026 7:00PM')])
        self.snapshot = dict(zone='America/Chicago', observed_at=self.now.isoformat(),
                             videos=[dict(row, scheduled='12/11/2026 - 07:00 pm',
                                          label='Ready to share. Monetization pending')])

    def tick(self, previous, label):
        self.now += timedelta(minutes=1)
        self.snapshot['observed_at'] = self.now.isoformat()
        self.snapshot['videos'][0]['label'] = label
        return monitor(self.receipt, self.snapshot, previous, self.now)

    def test_stop_only_on_seven_current_approvals(self):
        for source in (self.receipt, self.snapshot):
            source['videos'] = [dict(source['videos'][0], part=i, title=str(i),
                                     link=f'https://rumble.com/v{i}') for i in range(7)]
        for row in self.snapshot['videos']:
            row['label'] = 'Monetized'
        def done():
            return monitor(self.receipt, self.snapshot, {}, self.now)['all_seven_monetized']
        self.assertTrue(done())
        for label in ('Monetization pending', 'Monetization denied', 'Ads free', 'Unknown'):
            self.snapshot['videos'][0]['label'] = label
            self.assertFalse(done())
        self.snapshot['videos'].pop(0)
        self.assertFalse(done())
        self.receipt['videos'].pop(0)
        self.assertFalse(done())

    def test_transition_once_and_unknown_preserves_last(self):
        initial = monitor(self.receipt, self.snapshot, {}, self.now)
        approved = self.tick(initial, 'Monetized')
        self.assertEqual(len(approved['changes']), 1)
        repeated = self.tick(approved, 'Monetized')
        self.assertFalse(repeated['changes'])
        unknown = self.tick(repeated, 'unexpected response')
        self.assertEqual(unknown['results'][0]['last_known'], 'monetized')
        self.assertEqual(unknown['results'][0]['monetization'], 'review')

    def test_old_or_repeated_capture_is_not_live(self):
        initial = monitor(self.receipt, self.snapshot, {}, self.now)
        with self.assertRaises(ValueError):
            monitor(self.receipt, self.snapshot, initial, self.now)
        with self.assertRaises(ValueError):
            monitor(self.receipt, self.snapshot, {}, self.now + timedelta(hours=1))

    def test_indexing_lag_does_not_repeat_finish(self):
        driver = StudioCLI(command=lambda *a: self.fail('No browser allowed'))
        found = {'title': 'One', 'link': 'https://rumble.com/shorts/v123',
                 'scheduled': '12/11/2026 - 07:00 pm'}
        with patch.object(driver, 'inventory', side_effect=[{'videos': []}, {'videos': [found]}]), \
                patch('rumble_cli_driver.time.sleep'):
            result = driver.verify({'metadata': {'title': 'One'}}, '2026-12-11T19:00:00-06:00')
            self.assertEqual(result['link'], found['link'])

    def test_real_schedule_script_against_in_memory_controls(self):
        script = Path(__file__).with_name('rumble_schedule.js').read_text(encoding='utf-8')
        fixture = """
        const assert=require('node:assert/strict')
        const location={origin:'https://studio.rumble.com',pathname:'/content'}
        const setTimeout=f=>f()
        let clicks=0
        const box=()=>({v:'false',getAttribute(){return this.v},click(){this.v='true'}})
        const controls={scheduled:box(),rumble_only:box()}
        const finish={click(){clicks++},getAttribute(){return null}}
        const dialog={innerText:'clip.mp4\\nChecks complete. No issues found.',
          querySelector:s=>s.includes('Finish')?finish:box()}
        const field={value:'',click(){}}
        const document={querySelector(s){
          if(s.includes('role=dialog'))return dialog
          if(s.includes('Open account'))return {}
          if(s.includes('value='))return controls[s.includes('scheduled')?'scheduled':'rumble_only']
          if(s.includes('Pick a time'))return field
          if(s.includes('current-month'))return {innerText:'December 2026'}
          if(s.includes('day--'))return {click(){},getAttribute(){return null}}
          if(s==='.react-datepicker')return {}
        },querySelectorAll:s=>s.includes('role=dialog')?[dialog]:[
          {innerText:'7:00 PM',className:'',click(){field.value='Friday, December 11, 2026 7:00PM'}}]}
        const act=SCRIPT
        ;(async()=>{
          let job={name:'clip.mp4',month:'December 2026',day:'011',slot:'7:00 PM',
                   expected:'Friday, December 11, 2026 7:00PM',action:'prepare'}
          assert.equal(await act(job),true)
          assert.equal(clicks,0)
          job.action='finish'
          assert.equal(await act({...job,expected:'wrong'}),false)
          assert.equal(clicks,0)
          assert.equal(await act(job),true)
          assert.equal(clicks,1)
        })().catch(e=>{console.error(e);process.exitCode=1})
        """
        import os
        subprocess.run(['node', '-e', fixture.replace('SCRIPT', script)], check=True,
                       env={**os.environ, 'TZ': 'America/Chicago'}, timeout=15)
