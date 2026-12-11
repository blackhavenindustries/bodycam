import json
import unittest
from datetime import datetime, timezone

import rumble_live


def encoded(value):
    return json.dumps({'message': 'Result:\n```json\n' + json.dumps(value) + '\n```'})


class LiveCollectorTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {'account': 'DonutDispatch', 'videos': [
            {'title': 'Clip', 'link': 'https://rumble.com/shorts/v1'}]}
        self.snapshot = {'observed_at': datetime.now(timezone.utc).isoformat(), 'zone': 'America/Chicago',
                         'videos': [{'title': 'Clip', 'link': 'https://rumble.com/shorts/v1'}]}
        self.identity = [['/user/DonutDispatch', '@DonutDispatch']]
        self.account = rumble_live.STUDIO_ACCOUNT
        self.actions = []

    def command(self, *args):
        self.actions.append(args)
        if args[0] == 'status':
            return 'daemon is running.\nargs=["--auto-connect"]'
        if args[0] == 'list_pages':
            return json.dumps({'pages': [
                {'id': 13, 'url': 'https://studio.rumble.com/content'},
                {'id': 14, 'url': 'https://rumble.com/account/content'}]})
        if args[0] == 'navigate_page':
            return '{}'
        if args[0] == 'evaluate_script':
            if 'signed in as' in args[1]:
                return encoded(self.account)
            if 'header a[href]' in args[1]:
                return encoded(self.identity)
            return encoded(self.snapshot)
        raise AssertionError(args)

    def collect(self):
        return rumble_live.collect(self.receipt, command=self.command, verify_profile=lambda: None)

    def test_reads_once_and_refreshes_only_listing(self):
        self.assertEqual(self.collect(), self.snapshot)
        actions = [a[0] for a in self.actions]
        self.assertEqual(actions.count('navigate_page'), 1)
        self.assertNotIn('click', actions)
        self.assertNotIn('upload_file', actions)

    def test_wrong_account_stops_before_refresh(self):
        self.account = 'Other'
        with self.assertRaisesRegex(ValueError, 'account'):
            self.collect()
        self.assertNotIn('navigate_page', [a[0] for a in self.actions])

    def test_duplicate_or_missing_rows_and_stale_snapshot_fail(self):
        for videos in ([], self.snapshot['videos'] * 2, [{'title': 'Clip', 'link': 'other'}]):
            self.snapshot['videos'] = videos
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                self.collect()
        self.snapshot['observed_at'] = '2000-01-01T00:00:00Z'
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.collect()

    def test_account_switch_during_refresh_is_rejected(self):
        seen = []
        original = self.command
        def switching(*args):
            if args[0] == 'navigate_page':
                seen.append(True)
            if args[0] == 'evaluate_script' and 'header a[href]' in args[1] and seen:
                return encoded([['/user/Other', '@Other']])
            return original(*args)
        with self.assertRaisesRegex(ValueError, 'changed'):
            rumble_live.collect(self.receipt, command=switching, verify_profile=lambda: None)
