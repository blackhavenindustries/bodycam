import unittest
from rumble_status import compare


class StatusTests(unittest.TestCase):
    def setUp(self):
        row = dict(part=1, title='Clip', link='https://rumble.com/shorts/v1')
        self.receipt = dict(account='DonutDispatch', videos=[
            dict(row, scheduled='Friday, December 11, 2026 7:00PM')])
        self.snapshot = dict(zone='America/Chicago', observed_at='2026-12-11T06:21:34Z',
                             videos=[dict(row, scheduled='12/11/2026 - 07:00 pm',
                                          label='Ready to share. Monetization pending')])

    def result_row(self):
        return compare(self.receipt, self.snapshot)['results'][0]

    def test_pending_and_approved_are_independent_of_schedule(self):
        self.assertTrue(self.result_row()['schedule_matches'])
        self.assertEqual(self.result_row()['monetization'], 'pending')
        self.snapshot['videos'][0].update(label='Monetized', scheduled=None)
        self.assertFalse(self.result_row()['schedule_matches'])
        self.assertEqual(self.result_row()['monetization'], 'monetized')

    def test_duplicates_missing_and_wrong_links_require_review(self):
        row = self.snapshot['videos'][0]
        for records in ([], [row, row], [dict(row, link='other')]):
            self.snapshot['videos'] = records
            self.assertEqual(self.result_row()['monetization'], 'review')
            self.assertFalse(self.result_row()['schedule_matches'])
