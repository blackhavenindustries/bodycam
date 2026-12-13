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
                written = data['written_story_review']
                self.assertEqual(written['assignments'], review['assignments'])
                self.assertEqual(written['worksheet'], 'templates/review/written-story-comparison.csv')
                worksheet = script.parents[1] / written['worksheet']
                fields = worksheet.read_text().strip().split(',')
                self.assertEqual(len(fields), len(set(fields)))
                self.assertTrue({'article_url', 'article_locator', 'source_independence',
                                 'competitor_url', 'competitor_time', 'our_depiction',
                                 'primary_evidence', 'recheck_result'}.issubset(fields))
                story = data['full_story_review']
                self.assertEqual(story['assignments'], review['assignments'])
                path, section = story['instructions'].split('#')
                headings = [line[3:].lower().replace(' ', '-') for line in
                            (script.parents[1] / path).read_text(encoding='utf-8').splitlines()
                            if line.startswith('## ')]
                self.assertIn(section, headings)
                columns = (script.parents[1] / story['worksheet']).read_text().strip().split(',')
                self.assertTrue({'primary_timeline', 'our_viewer_takeaway', 'reference_story',
                                 'coverage_status', 'gaps', 'verdict', 'rationale'}.issubset(columns))
                hashes.append(review['assignments'][1]['sha256'])
            self.assertNotEqual(*hashes)
