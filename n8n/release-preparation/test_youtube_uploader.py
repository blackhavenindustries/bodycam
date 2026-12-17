import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import youtube_uploader as uploader


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.video = root / 'video.mp4'
        self.cover = root / 'cover.jpg'
        self.video.write_bytes(b'video')
        self.cover.write_bytes(b'cover')
        self.row = {'destination': 'youtube_full', 'video': {'path': str(self.video)},
                    'cover': {'path': str(self.cover)}, 'scheduled_at': '2099-01-01T12:00:00-06:00',
                    'title': 'Title', 'description': 'Description #One',
                    'hashtags': ['#One', '#Two'], 'youtube_tags': ['tag']}

    def tearDown(self):
        self.tmp.cleanup()

    def test_private_future_plan(self):
        result = uploader.plan(self.row)
        self.assertEqual(result['metadata']['status'], {'privacyStatus': 'private', 'publishAt': self.row['scheduled_at']})
        self.assertEqual(result['metadata']['snippet']['description'], 'Description #One\n\n#Two')
        self.assertEqual(result['metadata']['snippet']['tags'], ['tag'])
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_standalone_requires_approved_visible_hashtags_or_explicit_exception(self):
        no_tags = dict(self.row, description='Description', hashtags=[], youtube_tags=['#One'])
        with self.assertRaisesRegex(ValueError, 'approved hashtag_exception'):
            uploader.plan(no_tags)
        no_tags['hashtag_exception'] = 'Approved no hashtags'
        self.assertEqual(uploader.plan(no_tags)['metadata']['snippet']['description'], 'Description')
        del no_tags['hashtags']
        with self.assertRaisesRegex(ValueError, 'must be lists'):
            uploader.plan(no_tags)
        with self.assertRaisesRegex(ValueError, 'unapproved visible hashtags'):
            uploader.plan(dict(self.row, description='Description #Unapproved'))
        with self.assertRaisesRegex(ValueError, 'duplicate visible hashtags'):
            uploader.plan(dict(self.row, description='Description #One #ONE'))

    def test_unused_short_placeholder_and_incomplete_short(self):
        placeholder = {'destination': 'youtube_shorts', 'issues': ['Missing video']}
        data = {'destinations': [self.row, placeholder]}
        self.assertEqual(list(uploader.youtube_rows(data)), [self.row])
        placeholder['title'] = 'A partially prepared clip'
        self.assertEqual(len(list(uploader.youtube_rows(data))), 2)
        with self.assertRaises(ValueError):
            uploader.plan(placeholder)

    def test_past_and_timezone_rejected(self):
        with self.assertRaises(ValueError):
            uploader.plan({**self.row, 'scheduled_at': '2020-01-01T12:00:00Z'})
        with self.assertRaises(ValueError):
            uploader.plan({**self.row, 'scheduled_at': '2099-01-01T12:00:00'})

    def test_shorts_and_missing_cover(self):
        self.cover.unlink()
        with self.assertRaises(ValueError):
            uploader.plan(self.row)
        self.assertIsNone(uploader.plan({**self.row, 'destination': 'youtube_shorts', 'cover': None})['cover'])

    def test_short_settings_and_fields(self):
        subtitle = self.video.with_suffix('.srt')
        subtitle.write_text('1\n00:00:00,000 --> 00:00:01,001\nHi\n', encoding='utf-8')
        row = {**self.row, 'destination': 'youtube_shorts', 'video': {'path': str(self.video), 'duration_seconds': 1},
               'subtitle': {'path': str(subtitle)}, 'first_comment': 'first', 'pinned_comment': 'pin',
               'youtube_settings': {}}
        result = uploader.plan(row)
        self.assertEqual(result['cover'], str(self.cover))
        self.assertEqual(result['pin_comment'], 'pin')
        self.assertEqual(result['caption']['cues'], 1)
        self.assertEqual(result['metadata']['snippet']['categoryId'], '25')
        self.assertEqual(result['metadata']['snippet']['defaultLanguage'], 'en')
        self.assertEqual(result['metadata']['snippet']['defaultAudioLanguage'], 'en')
        self.assertIs(result['metadata']['status']['selfDeclaredMadeForKids'], False)
        self.assertEqual(uploader.plan({**row, 'pinned_comment': ''})['pin_comment'], '')
        for field, value in [('title', 'x' * 101), ('title', 'bad�'), ('youtube_tags', ['x' * 501]), ('youtube_tags', ['bad�'])]:
            with self.subTest(field=field), self.assertRaises(ValueError): uploader.plan({**row, field: value})

    def test_packaged_shorts_manifest(self):
        subtitle = self.video.with_suffix('.srt')
        subtitle.write_text('1\n00:00:00,000 --> 00:00:01,000\nExample\n', encoding='utf-8')
        data = {'destinations': [dict(self.row, destination='youtube_shorts', part=i,
                                    video={'path': str(self.video), 'duration_seconds': 2},
                                    subtitle={'path': str(subtitle)}, pinned_comment=f'Part {i}')
                                 for i in range(1, 7)]}
        rows = list(uploader.youtube_rows(data))
        self.assertEqual(len(rows), 6)
        for row in rows:
            result = uploader.plan(row, now=datetime(2026, 12, 1, tzinfo=timezone.utc), youtube_settings={})
            self.assertTrue(result['caption']['cues'])
            self.assertEqual(result['cover'], row['cover']['path'])
            self.assertEqual(result['pin_comment'], row['pinned_comment'])

    def test_chunk_status_and_invalid_ranges(self):
        self.assertEqual(uploader.next_chunk(20, None)['content_range'], 'bytes 0-19/20')
        self.assertEqual(uploader.next_chunk(20, 'bytes=0-9')['content_range'], 'bytes 10-19/20')
        for invalid in ('bytes=1-3', 'bytes=0-20', 'bad'):
            with self.assertRaises(ValueError):
                uploader.next_chunk(20, invalid)

    def test_identity_bound_to_channel_and_content(self):
        key = uploader.content_key(self.video, 'channel1')
        self.assertNotEqual(key, uploader.content_key(self.video, 'channel2'))
        self.video.write_bytes(b'new content')
        self.assertNotEqual(key, uploader.content_key(self.video, 'channel1'))


if __name__ == '__main__':
    unittest.main()
