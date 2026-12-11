import hashlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import youtube_captions as captions

class CaptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'video.srt'
        self.row = {'destination': 'youtube_full', 'video': {'path': str(self.path.with_suffix('.mp4')), 'duration_seconds': 3}}
        self.valid = b'1\n00:00:00,000 --> 00:00:01,000\nHello\n\n2\n00:00:01,000 --> 00:00:02,000\nWorld\n'
        self.path.write_bytes(self.valid)
    def tearDown(self):
        self.tmp.cleanup()
    def test_optional_and_explicit(self):
        self.assertIsNone(captions.prepare({'destination': 'youtube_shorts'}))
        self.assertIsNone(captions.prepare({**self.row, 'destination': 'youtube_shorts'}))
        self.assertEqual(captions.prepare(self.row), {'path': str(self.path), 'language': 'en', 'cues': 2, 'sha256': hashlib.sha256(self.valid).hexdigest()})
        self.path.unlink()
        self.assertIsNone(captions.prepare(self.row))
        with self.assertRaises(ValueError):
            captions.prepare({**self.row, 'subtitle': {'path': str(self.path)}})
    def test_invalid(self):
        for data in (b'', b'\xff', self.valid.replace(b'2\n00:', b'3\n00:'), self.valid.replace(b'00:00:01,000 --> 00:00:02,000', b'00:00:00,900 --> 00:00:02,000'), self.valid.replace(b'00:00:02,000', b'00:00:03,002'), self.valid.replace(b'Hello', b' ')):
            self.path.write_bytes(data)
            with self.subTest(data=data), self.assertRaises(ValueError): captions.prepare(self.row)
        self.path.write_bytes(self.valid)
        for duration in (None, 0, float('nan'), True):
            self.row['video']['duration_seconds'] = duration
            with self.assertRaises(ValueError): captions.prepare(self.row)
    def test_rounding_tolerance_and_replacement_character(self):
        self.path.write_text('1\n00:00:00,000 --> 00:00:03,001\nText �\n', encoding='utf-8')
        self.assertEqual(captions.prepare(self.row)['cues'], 1)
        self.path.write_text('1\n00:00:00,000 --> 00:00:03,002\nText\n', encoding='utf-8')
        with self.assertRaises(ValueError): captions.prepare(self.row)

    def test_long_caption_track(self):
        def stamp(t):
            return f'00:{t // 60:02d}:{t % 60:02d},000'
        self.path.write_text(''.join(f'{i+1}\n{stamp(i)} --> {stamp(i+1)}\nCue {i}\n\n'
                                    for i in range(498)), encoding='utf-8')
        self.row['video']['duration_seconds'] = 500
        self.assertEqual(captions.prepare(self.row)['cues'], 498)
    def test_mock_insert_closes_stream(self):
        api = Mock()
        api.captions.return_value.insert.return_value.execute.return_value = {'id': 'track'}
        modules = {'googleapiclient': types.ModuleType('googleapiclient'), 'googleapiclient.http': types.ModuleType('googleapiclient.http')}
        modules['googleapiclient.http'].MediaIoBaseUpload = lambda stream, **kwargs: stream
        with patch.dict(sys.modules, modules):
            self.assertEqual(captions.insert(api, 'video-id', captions.prepare(self.row)), 'track')
        kwargs = api.captions.return_value.insert.call_args.kwargs
        self.assertEqual(kwargs['body']['snippet'], {'videoId': 'video-id', 'language': 'en', 'name': 'English', 'isDraft': False})
        self.assertTrue(kwargs['media_body'].closed)

    def test_changed_caption_rejected_before_request(self):
        api = Mock()
        caption = captions.prepare(self.row)
        self.path.write_bytes(self.valid.replace(b'Hello', b'Other'))
        with self.assertRaises(ValueError):
            captions.insert(api, 'video-id', caption)
        api.captions.assert_not_called()

if __name__ == '__main__': unittest.main()
