import json
from pathlib import Path
import tempfile
import unittest

import rumble_batch


class RumbleBatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.case = self.root / 'case'
        self.long = self.case / 'Long-form'
        self.shorts = self.case / 'Shorts'
        (self.long / 'upload-pack').mkdir(parents=True)
        (self.shorts / 'covers').mkdir(parents=True)
        (self.long / 'upload-pack' / 'upload-copy.md').write_text(
            '1. lead.jpg — Approved title\n', encoding='utf-8')
        (self.long / 'upload-pack' / 'description.txt').write_text('Long description', encoding='utf-8')
        self.long_hashtags = self.long / 'upload-pack' / 'rumble-hashtags.json'
        self.long_hashtags.write_text(json.dumps({'hashtags': ['#Approved']}), encoding='utf-8')
        (self.long / 'episode.mp4').write_bytes(b'long')
        (self.long / 'upload-pack' / 'lead.jpg').write_bytes(b'long cover')
        rows = []
        for n in range(1, 7):
            video = self.shorts / f'{n:02d}.mp4'
            cover = self.shorts / 'covers' / f'{n:02d}.jpg'
            video.write_bytes(f'video {n}'.encode())
            cover.write_bytes(f'cover {n}'.encode())
            rows.append({'destination': 'rumble', 'part': n, 'title': f'Title {n}',
                         'description': f'Description {n}', 'hashtags': ['#Test'],
                         'video': {'path': str(video)}, 'cover': {'path': str(cover)}})
        self.manifest = self.root / 'series.json'
        self.rows = rows
        self.save()

    def save(self):
        self.manifest.write_text(json.dumps({'destinations': self.rows}), encoding='utf-8')

    def build(self):
        return rumble_batch.build(self.case, self.manifest, 'ffprobe',
            probe_video=lambda path, ffprobe: {'width': 720, 'height': 1280, 'duration_seconds': 20},
            probe_cover=lambda path, ffprobe: {'width': 1080, 'height': 1920, 'codec': 'mjpeg'})

    def test_private_preflight_and_duplicate_guards(self):
        from unittest.mock import MagicMock, patch
        import browser_upload
        page = MagicMock(url='https://studio.rumble.com/content')
        page.get_by_text.return_value.count.return_value = 0
        with patch.object(browser_upload, 'prepare_rumble') as send:
            for item in self.build()['videos']:
                self.assertEqual(browser_upload.prepare_rumble_private(page, item), 'preflight_only')
            with self.assertRaisesRegex(ValueError, 'inventory'):
                browser_upload.prepare_rumble_private(page, item, transfer=True)
            page.get_by_text.return_value.count.return_value = 1
            with self.assertRaisesRegex(ValueError, 'existing'):
                browser_upload.prepare_rumble_private(page, item, transfer=True, inventory_confirmed_clear=True)
            send.assert_not_called()

    def test_all_seven_are_unscheduled_and_roundtrip(self):
        result = self.build()
        self.assertEqual(result['uploads'], 0)
        self.assertEqual([r['part'] for r in result['videos']], list(range(7)))
        self.assertEqual(result['videos'][0]['metadata']['title'], 'Approved title')
        self.assertEqual(result['videos'][0]['metadata']['description'], 'Long description\n\n#Approved')
        self.assertEqual(result['videos'][1]['metadata']['description'], 'Description 1\n\n#Test')
        self.assertTrue(all(r['metadata']['scheduled_date'] is None for r in result['videos']))
        self.assertTrue(all(len(r['video']['sha256']) == 64 for r in result['videos']))

    def test_duplicate_part_and_invalid_title_are_rejected(self):
        self.rows[0]['part'] = 2
        self.save()
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.build()
        self.rows[0]['part'] = 1
        self.rows[0]['title'] = ''
        self.save()
        with self.assertRaisesRegex(ValueError, 'title'):
            self.build()

    def test_requires_approved_long_form_intent(self):
        self.long_hashtags.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing approved long-form hashtag intent'):
            self.build()
        self.long_hashtags.write_text(json.dumps({'hashtags': []}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'approved hashtag_exception'):
            self.build()

    def test_long_form_checks_description_against_separate_intent(self):
        copy = 'Long description (#Approved).'
        (self.long / 'upload-pack' / 'description.txt').write_text(copy, encoding='utf-8')
        self.long_hashtags.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing approved long-form hashtag intent'):
            self.build()
        self.long_hashtags.write_text(
            json.dumps({'hashtags': ['#Approved', '#Another']}), encoding='utf-8')
        metadata = self.build()['videos'][0]['metadata']
        self.assertEqual(metadata['description'], copy + '\n\n#Another')
        self.assertEqual(metadata['tags'], ['#Approved', '#Another'])

    def test_preserves_explicit_exception_and_existing_approved_tag(self):
        self.long_hashtags.write_text(json.dumps({
            'hashtags': [], 'hashtag_exception': 'Approved no tags',
        }), encoding='utf-8')
        self.rows[0]['description'] = 'Description 1 (#test).'
        self.save()
        result = self.build()
        self.assertEqual(result['videos'][0]['metadata']['description'], 'Long description')
        self.assertEqual(result['videos'][1]['metadata']['description'], 'Description 1 (#test).')

    def test_changed_source_asset_is_rejected(self):
        other = self.root / '01.mp4'
        other.write_bytes(b'other')
        self.rows[0]['video']['path'] = str(other)
        self.save()
        with self.assertRaisesRegex(ValueError, 'differs'):
            self.build()


if __name__ == '__main__':
    unittest.main()
