import json
from pathlib import Path
import tempfile
import unittest

import instagram_suite as suite


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.manifest = {'producer': 'Bodycam local release preparation', 'version': 1, 'destinations': []}
        self.preview = {'reels': []}
        for part in range(1, 7):
            video, cover = self.folder / f'{part}.mp4', self.folder / f'{part}.jpg'
            video.write_bytes(b'video')
            cover.write_bytes(b'image')
            title = f'Title {part}'
            self.manifest['destinations'].append({
                'destination': 'youtube_shorts', 'part': part, 'issues': [], 'title': title,
                'description': 'Description', 'hashtags': ['#One'], 'cover_time': '00:01.50', 'video': {
                    'path': str(video), 'bytes': 5, 'width': 720, 'height': 1280, 'duration_seconds': 5.0},
                'cover': {'path': str(cover), 'bytes': 5}})
            self.preview['reels'].append({
                'part': part, 'title': title, 'test_time_only': 'ignored',
                'instagram_preview': {'account': 'donut_dispatch', 'enabled': False, 'status': 'local_only',
                    'caption': title + '\n\nDescription\n\n#One', 'thumb_offset_ms': 1500}})
        self.write()

    def write(self):
        (self.folder / 'release-manifest.json').write_text(json.dumps(self.manifest))
        (self.folder / 'instagram-offline-preview.json').write_text(json.dumps(self.preview))

    def build(self):
        return suite.build(self.folder, 'ffprobe', lambda *_: {'width': 720, 'height': 1280, 'duration_seconds': 5.0})

    def test_six_previews_are_bound_to_assets_and_test_dates_are_excluded(self):
        result = self.build()
        self.assertEqual(len(result['reels']), 6)
        self.assertEqual(result['uploads'], 0)
        self.assertEqual(len(result['reels'][0]['video']['sha256']), 64)
        self.assertNotIn('test_time_only', str(result))

    def test_all_six_composer_checks_do_not_select_files(self):
        from unittest.mock import MagicMock
        from instagram_suite import prepare_composer
        page = MagicMock(url='https://business.facebook.com/latest/reels_composer/')
        context = MagicMock(pages=[page])
        page.get_by_role.return_value.inner_text.return_value = 'donut_dispatch'
        for row in self.build()['reels']:
            self.assertEqual(prepare_composer(context, row), 'preflight_only')
        page.expect_file_chooser.assert_not_called()
        page.get_by_role.return_value.click.assert_not_called()
        page.get_by_role.return_value.inner_text.return_value = 'other'
        with self.assertRaisesRegex(ValueError, 'Instagram-only'):
            prepare_composer(context, row, transfer=True)
        page.expect_file_chooser.assert_not_called()

    def test_wrong_caption_and_duplicate_parts_fail(self):
        self.preview['reels'][0]['instagram_preview']['caption'] = 'changed'
        self.write()
        with self.assertRaisesRegex(ValueError, 'caption'):
            self.build()
        self.preview['reels'][0] = self.preview['reels'][1]
        self.write()
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.build()

    def test_changed_file_and_cover_offset_fail(self):
        (self.folder / '1.mp4').write_bytes(b'new bytes')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.build()
        (self.folder / '1.mp4').write_bytes(b'video')
        self.preview['reels'][0]['instagram_preview']['thumb_offset_ms'] = 5000
        self.write()
        with self.assertRaisesRegex(ValueError, 'offset'):
            self.build()

    def test_reused_video_and_wrong_source_offset_fail(self):
        self.manifest['destinations'][1]['video'] = dict(self.manifest['destinations'][0]['video'])
        self.write()
        with self.assertRaisesRegex(ValueError, 'repeats'):
            self.build()
        self.manifest['destinations'][1]['video']['path'] = str(self.folder / '2.mp4')
        self.manifest['destinations'][0]['video']['path'] = str(self.folder / '1.mp4')
        self.preview['reels'][0]['instagram_preview']['thumb_offset_ms'] = 1600
        self.write()
        with self.assertRaisesRegex(ValueError, 'differs'):
            self.build()

    def test_receipt_holds_all_six_and_missing_evidence_never_clears(self):
        batch = self.build()
        receipt = {'account': 'donut_dispatch', 'reels': [
            {'part': row['part'], 'caption': row['caption'],
             'video_sha256': row['video']['sha256'], 'cover_sha256': row['cover']['sha256']}
            for row in batch['reels']]}
        # Fixtures share bytes, so each hash matches several rows. All remain held.
        result = suite.rehearsal(batch, receipt)
        self.assertEqual([r['status'] for r in result['results']], ['hold_existing_receipt'] * 6)
        self.assertEqual([r['status'] for r in suite.rehearsal(batch)['results']],
                         ['hold_live_inventory_required'] * 6)
        with self.assertRaisesRegex(ValueError, 'account'):
            suite.rehearsal(batch, {'account': 'someone_else', 'reels': []})

    def test_visible_meta_list_checks_time_caption_visibility_and_delayed_rows(self):
        from unittest.mock import MagicMock
        rows = [dict(row, scheduled_at=f'2026-12-{10 + row["part"]:02d}T19:00:00-06:00')
                for row in self.build()['reels']]
        rendered = '\n'.join(row['caption'] + '\nReel ·\ndonut_dispatch\nOpen Dropdown\n' +
                             suite.scheduled_display(row['scheduled_at']) + '\nPublic' for row in rows)
        self.assertTrue(all(x['status'] == 'verified' for x in suite.verify_schedule_text(
            rendered, rows, account='donut_dispatch', timezone='America/Chicago')))
        self.assertEqual(suite.verify_schedule_text(rendered + rows[0]['caption'], rows,
                         account='donut_dispatch', timezone='America/Chicago')[0]['status'], 'hold_for_review')
        with self.assertRaisesRegex(ValueError, 'time zone'):
            suite.verify_schedule_text(rendered, rows, account='donut_dispatch', timezone='UTC')
        page = MagicMock(url='https://business.facebook.com/latest/posts/scheduled_posts')
        page.evaluate.return_value = 'America/Chicago'
        page.locator.return_value.inner_text.side_effect = ["donut_dispatch's Video", rendered]
        result = suite.verify_scheduled(MagicMock(pages=[page]), rows, account='donut_dispatch')
        self.assertTrue(all(x['status'] == 'verified' for x in result))
        page.reload.assert_called_once()
        page.get_by_role.assert_not_called()

    def test_transfer_requires_reviewed_inventory(self):
        from unittest.mock import MagicMock
        page = MagicMock(url='https://business.facebook.com/latest/reels_composer/')
        page.get_by_role.return_value.inner_text.return_value = 'donut_dispatch'
        with self.assertRaisesRegex(ValueError, 'inventory'):
            suite.prepare_composer(MagicMock(pages=[page]), self.build()['reels'][0], transfer=True)
        page.expect_file_chooser.assert_not_called()


if __name__ == '__main__':
    unittest.main()
