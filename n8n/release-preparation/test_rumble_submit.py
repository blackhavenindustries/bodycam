import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import rumble_submit as submit


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.items = []
        self.schedules = {}
        for part in range(7):
            a = {}
            for kind in ('video', 'cover'):
                p = self.path / f'{part}-{kind}'
                p.write_text(f'{part}-{kind}')
                a[kind] = {'path': str(p), 'sha256': submit.digest(p)}
            self.items.append(dict(part=part, **a, metadata=dict(
                title=f'Video {part}', description='Description', tags=['Tag'], category='News')))
            self.schedules[str(part)] = (datetime.now(submit.ZONE) + timedelta(days=part+3)).replace(
                hour=19, minute=0, second=0, microsecond=0).isoformat()
        self.batch = {'videos': self.items}
        self.approval = dict(batch_sha256='digest', authorize_upload=True, authorize_terms=True,
                             account='DonutDispatch', license='rumble_only', visibility='scheduled',
                             no_exclusive_agreements=True, schedule_by_part=self.schedules)
        self.ledger = self.path / 'ledger.json'

    def run_batch(self, driver, receipt=None, approval=None):
        return submit.run(self.batch, receipt, approval or self.approval, 'digest',
                          self.ledger, driver)

    def test_simulated_full_batch_and_reentry(self):
        d = submit.SimulatedStudio()
        result = self.run_batch(d)
        self.assertEqual([r['status'] for r in result['results']], ['verified'] * 7)
        self.assertEqual(sum(isinstance(e, tuple) and e[0] == 'finish' for e in d.events), 7)
        second = submit.SimulatedStudio()
        self.assertEqual([r['status'] for r in self.run_batch(second)['results']], ['held_existing'] * 7)
        self.assertFalse(any(isinstance(e, tuple) and e[0] == 'finish' for e in second.events))

    def test_cli_driver_with_local_studio_double(self):
        from rumble_cli_driver import StudioCLI
        from datetime import datetime
        events = []
        def command(*args):
            events.append(args)
            if args[0] == 'take_snapshot':
                return ('uid=1_1 button "Create"\nuid=1_2 menuitem "Upload Video Upload Video"\n'
                        'uid=1_3 button "Choose video file to upload"\nuid=1_4 button "Upload thumbnail"\n'
                        'uid=1_5 button "Continue"\nuid=1_6 button "Go to next step"')
            if args[0] not in ('select_page', 'click', 'upload_file'):
                self.fail('Unexpected command')
        driver = StudioCLI(command=command)
        def js(expr, listing=False):
            if 'another' in expr or expr.startswith('()=>!!document.querySelector(\'[role=dialog]'):
                return False
            if 'Upload Now' in expr:
                return False
            if 'upload failed' in expr:
                return 'ready'
            if '"action": "finish"' in expr:
                events.append(('simulated_finish',))
            return True
        saved = [{'title': r['metadata']['title'], 'link': 'local-' + str(r['part']),
                  'scheduled': datetime.fromisoformat(self.schedules[str(r['part'])]).strftime(
                      '%m/%d/%Y - %I:%M %p').lower()} for r in self.items]
        with patch.object(driver, 'verify_account'), patch.object(driver, 'js', side_effect=js), \
                patch.object(driver, 'inventory', side_effect=[
                    dict(complete=True, account='DonutDispatch', videos=[])] + [{'videos': saved}] * 7), \
                patch('rumble_cli_driver.time.sleep'):
            driver.studio = 1
            self.assertEqual(len(self.run_batch(driver)['results']), 7)
        self.assertEqual(sum(e[0]=='upload_file' for e in events), 14)
        self.assertEqual(events.count(('simulated_finish',)), 7)

    def test_existing_receipt_holds_all(self):
        d = submit.SimulatedStudio()
        receipt = {'account': 'DonutDispatch', 'videos': [
            {'title': row['metadata']['title']} for row in self.items]}
        self.assertEqual([r['status'] for r in self.run_batch(d, receipt)['results']], ['held_existing'] * 7)
        self.assertFalse(self.ledger.exists())

    def test_uncertain_submission_never_retries(self):
        for stage in ('prepare', 'finish', 'verify'):
            self.ledger.unlink(missing_ok=True)
            with self.assertRaises(RuntimeError):
                self.run_batch(submit.SimulatedStudio(stage))
            self.assertIn(submit.read(self.ledger)['items'][submit.identity(self.items[0])]['status'],
                          ('transfer_uncertain', 'submission_uncertain'))
            d = submit.SimulatedStudio()
            self.assertEqual(self.run_batch(d)['results'][0]['status'], 'held_existing')
            self.assertNotIn(('prepare', 0), d.events)

    def test_invalid_authorization_or_incomplete_inventory_never_transfers(self):
        for field, value in [('account', 'other'), ('license', 'exclusive'), ('visibility', 'public'),
                             ('batch_sha256', 'changed'), ('no_exclusive_agreements', False)]:
            driver = submit.SimulatedStudio()
            with self.assertRaises(ValueError):
                self.run_batch(driver, approval={**self.approval, field: value})
            self.assertEqual(driver.events, [])
        with self.assertRaises(ValueError):
            self.run_batch(submit.SimulatedStudio(), approval={**self.approval, 'authorize_terms': False})
        d = submit.SimulatedStudio()
        d.inventory = lambda: {'complete': False, 'account': 'DonutDispatch', 'videos': []}
        with self.assertRaises(ValueError):
            self.run_batch(d)
        self.assertFalse(self.ledger.exists())

    def test_expired_time_or_changed_media_never_reaches_browser(self):
        driver = submit.SimulatedStudio()
        with self.assertRaises(ValueError):
            self.run_batch(driver, approval={**self.approval, 'schedule_by_part':
                {**self.schedules, '0': '2020-12-10T19:00:00-06:00'}})
        Path(self.items[-1]['video']['path']).write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.run_batch(driver)
        self.assertFalse(driver.events)

    def test_simulation_is_independent_and_does_not_upload(self):
        self.assertEqual(submit.simulate(), {'mode': 'simulation', 'uploads': 0,
                         'submissions_simulated': 7, 'verified': 7, 'finish_calls_simulated': 7})


if __name__ == '__main__':
    unittest.main()
