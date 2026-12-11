import copy
import unittest

import rumble_rehearsal as rr


class RumbleRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.batch = {'videos': [{'part': i, 'metadata': {'title': f'Title {i}'},
                                  'video': {'sha256': f'{i:064x}'}} for i in range(7)]}
        self.receipt = {'account': 'DonutDispatch', 'checks': rr.CHECKS,
                        'monetization': 'Rumble Only, pending review', 'videos': [
                            {'part': i, 'title': f'Title {i}', 'status': 'Scheduled',
                             'zone': 'America/Chicago', 'scheduled': 'Friday, December 11, 2026 7:00PM',
                             'checks': [True] * 7, 'edit': f'/video/{i + 1}/edit'}
                            for i in range(7)]}

    def test_seven_verified_and_live_state_unknown(self):
        result = rr.rehearsal(self.batch, self.receipt)
        self.assertEqual(result['uploads'], 0)
        self.assertFalse(result['live_inventory_checked'])
        self.assertEqual(result['current_monetization'], 'unknown')
        self.assertTrue(all(x['receipt_matches'] and x['status'] == 'hold_existing_receipt'
                            and not x['asset_hash_verified_by_receipt'] for x in result['results']))
        self.assertEqual(result['results'][0]['scheduled_at'], '2026-12-11T19:00:00-06:00')

    def test_no_receipt_never_authorizes_upload(self):
        self.assertTrue(all(x['status'] == 'hold_live_inventory_required'
                            for x in rr.rehearsal(self.batch)['results']))

    def test_unsafe_duplicate_and_bad_receipts_are_held(self):
        for change in ('duplicate', 'wrong_title', 'wrong_status', 'wrong_zone', 'bad_check',
                       'bad_date', 'shared_id', 'bad_id'):
            receipt = copy.deepcopy(self.receipt)
            item = receipt['videos'][0]
            if change == 'duplicate':
                receipt['videos'].append(copy.deepcopy(item))
            elif change == 'wrong_title':
                item['title'] = 'Changed'
            elif change == 'wrong_status':
                item['status'] = 'Public'
            elif change == 'wrong_zone':
                item['zone'] = 'UTC'
            elif change == 'bad_check':
                item['checks'][0] = 1
            elif change == 'bad_date':
                item['scheduled'] = 'Saturday, December 11, 2026 7:00PM'
            elif change == 'shared_id':
                receipt['videos'][1]['edit'] = item['edit']
            else:
                item['edit'] = None
            row = rr.rehearsal(self.batch, receipt)['results'][0]
            self.assertEqual(row['status'], 'hold_existing_receipt', change)
            self.assertFalse(row['receipt_matches'], change)

    def test_invalid_account_and_duplicate_batch_rejected(self):
        self.receipt['account'] = 'other'
        with self.assertRaises(ValueError):
            rr.rehearsal(self.batch, self.receipt)
        self.batch['videos'][1]['video']['sha256'] = self.batch['videos'][0]['video']['sha256']
        with self.assertRaises(ValueError):
            rr.rehearsal(self.batch)

    def test_dst_and_weekday(self):
        with self.assertRaises(ValueError):
            rr.chicago_time('Sunday, November 1, 2026 1:30AM')
        with self.assertRaises(ValueError):
            rr.chicago_time('Sunday, March 8, 2026 2:30AM')
        self.assertEqual(rr.chicago_time('Friday, July 10, 2026 1:00PM'),
                         '2026-07-10T13:00:00-05:00')


if __name__ == '__main__':
    unittest.main()
