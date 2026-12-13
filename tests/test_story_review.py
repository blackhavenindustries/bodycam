import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class StoryReviewTest(unittest.TestCase):
    def test_revisions_start_pending_per_export(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/prepare-review.py'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'source').mkdir()
            for name in ['source/original.webm', 'log', 'long.mp4', 'a.mp4', 'b.mp4',
                         'long.srt', 'a.srt', 'b.srt']:
                (root / name).write_text(name)
            hashes = []
            for version in ['one', 'two']:
                (root / 'a.mp4').write_text(version)
                subprocess.run([sys.executable, str(script), '--documentary', 'long.mp4',
                                '--shorts', 'a.mp4', 'b.mp4', '--brief', 'log', '--claims', 'log',
                                '--rights', 'log', '--mutes', 'log', '--redactions', 'log',
                                '--packaging', 'log', '--output', version], cwd=root, check=True)
                data = json.loads((root / version).read_text())
                review = data['youtube_story_review']
                for key in ['instructions', 'worksheet']:
                    self.assertTrue((script.parents[1] / review[key]).is_file())
                self.assertEqual(review['assignments'], [
                    dict(item, status='pending') for item in data['files']['exports']])
                self.assertEqual(len(review['assignments']), 3)
                hashes.append(review['assignments'][1]['sha256'])
            self.assertNotEqual(*hashes)
