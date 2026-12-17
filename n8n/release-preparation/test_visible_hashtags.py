from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from prepare import prepare
from rumble_adapter import visible_description
from visible_hashtags import append_missing_hashtags, validate_visible_hashtags


class VisibleHashtagTest(unittest.TestCase):
    def test_token_boundaries_case_and_deduplication(self):
        validate_visible_hashtags('See (#bodycam), then #Traffic_Stop.', ['#Bodycam', '#Traffic_Stop'])
        self.assertEqual(
            append_missing_hashtags('See (#bodycam).', ['#Bodycam', '#Stop', '#STOP']),
            'See (#bodycam).\n\n#Stop',
        )
        with self.assertRaisesRegex(ValueError, 'missing visible hashtags'):
            validate_visible_hashtags('https://example.org/#Bodycam #BodycamArchive', ['#Bodycam'])
        with self.assertRaisesRegex(ValueError, 'duplicate visible hashtags'):
            validate_visible_hashtags('#Bodycam #BODYCAM', ['#Bodycam'])
        with self.assertRaisesRegex(ValueError, 'unapproved visible hashtags'):
            validate_visible_hashtags('#Bodycam #Other', ['#Bodycam'])

    def test_empty_list_requires_explicit_approved_reason(self):
        with self.assertRaisesRegex(ValueError, 'approved hashtag_exception'):
            validate_visible_hashtags('Caption', [])
        with self.assertRaisesRegex(ValueError, 'must be a list'):
            validate_visible_hashtags('Caption', None, 'Approved no tags')
        validate_visible_hashtags('Caption', [], 'Approved no tags')
        with self.assertRaisesRegex(ValueError, 'requires a reason'):
            validate_visible_hashtags('Caption', [], ' ')

    def test_rumble_validates_the_final_description(self):
        self.assertEqual(visible_description('Caption (#One).', ['#One', '#Two']),
                         'Caption (#One).\n\n#Two')
        self.assertEqual(visible_description('Caption', [], 'Approved no tags'), 'Caption')
        with self.assertRaisesRegex(ValueError, 'explicit list'):
            visible_description('Caption #One', None)
        with self.assertRaisesRegex(ValueError, 'unapproved visible hashtags'):
            visible_description('Caption #Other', ['#One'])
        with self.assertRaisesRegex(ValueError, 'duplicate visible hashtags'):
            visible_description('#One #ONE', ['#One'])
        with self.assertRaisesRegex(ValueError, 'including visible hashtags'):
            visible_description('X' * 5000, ['#One'])

    def test_release_preflight_blocks_backend_only_and_missing_visible_tags(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'config.json'
            manifest = config.with_name('manifest.json')
            config.write_text(json.dumps({
                'output_manifest': str(manifest),
                'defaults': {
                    'long': {'title': 'Title', 'description': 'Caption', 'hashtags': ['#Bodycam'],
                             'youtube_tags': ['Bodycam']},
                    'short': {'title': 'Title', 'description': 'Caption', 'hashtags': [],
                              'hashtag_exception': 'Approved no tags'},
                },
                'destinations': {'tiktok': {'description': 'Caption #Bodycam', 'hashtags': ['#Bodycam'],
                                            'hashtag_exception': None}},
            }), encoding='utf-8')
            with patch('prepare.timestamp', return_value='2099-01-01T00:00:00Z'), \
                    patch('prepare.local_file', return_value=None):
                prepare(config)
            rows = {row['destination']: row for row in json.loads(manifest.read_text())['destinations']}
            self.assertEqual(rows['youtube_full']['status'], 'needs_review')
            self.assertIn('missing visible hashtags', rows['youtube_full']['issues'][0])
            self.assertEqual(rows['tiktok']['status'], 'ready_for_manual_review')
            self.assertEqual(rows['instagram_reels']['status'], 'ready_for_manual_review')


if __name__ == '__main__':
    unittest.main()
