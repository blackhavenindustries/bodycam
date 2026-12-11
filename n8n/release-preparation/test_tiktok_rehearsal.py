import unittest

from tiktok_rehearsal import rehearse, studio_time


class TikTokRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.row = {'destination': 'tiktok', 'part': 1, 'scheduled_at': '2026-12-11T13:00:00-06:00',
                    'caption': 'Part 1 #Bodycam', 'video': {'path': 'video.mp4'}, 'cover': {'path': 'cover.jpg'}}
        self.schedule = {'destinations': [self.row]}
        self.receipt = {'account': '@donut_dispatch', 'results': [
            {'part': 1, 'time': 'Dec 11, 1:00 PM (GMT-6) Chicago', 'match': True, 'count': 1}]}

    def test_existing_receipt_holds_duplicate(self):
        result = rehearse(self.schedule, self.receipt)
        self.assertEqual(result['uploads'], 0)
        self.assertEqual(result['results'][0]['status'], 'hold_existing_receipt')
        self.assertTrue(result['results'][0]['receipt_matches_time'])

    def test_missing_or_conflicting_receipt_never_clears_for_upload(self):
        self.assertEqual(rehearse(self.schedule)['results'][0]['status'], 'hold_live_inventory_required')
        self.receipt['results'][0]['time'] = 'different'
        row = rehearse(self.schedule, self.receipt)['results'][0]
        self.assertEqual(row['status'], 'hold_existing_receipt')
        self.assertFalse(row['receipt_matches_time'])

    def test_timezone_and_bad_schedule(self):
        self.assertEqual(studio_time('2026-07-11T13:00:00-05:00'), 'Jul 11, 1:00 PM (GMT-5) Chicago')
        self.row['scheduled_at'] = '2026-12-11T13:00:00-05:00'
        with self.assertRaises(ValueError):
            rehearse(self.schedule)

    def test_other_account_receipt_is_rejected(self):
        self.receipt['account'] = '@someone_else'
        with self.assertRaises(ValueError):
            rehearse(self.schedule, self.receipt)

    def test_duplicate_part_and_missing_cover_are_rejected(self):
        self.schedule['destinations'].append(dict(self.row))
        with self.assertRaises(ValueError):
            rehearse(self.schedule)
        self.schedule['destinations'].pop()
        self.row['cover'] = {}
        with self.assertRaises(ValueError):
            rehearse(self.schedule)


if __name__ == '__main__':
    unittest.main()
