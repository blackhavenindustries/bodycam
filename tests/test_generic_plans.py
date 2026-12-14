"""Synthetic tests for case-neutral timeline plans."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'

class GenericPlans(unittest.TestCase):
    def test_old_slide_format_is_flagged_without_retiming(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.pop, 0)
        from editing_policy import check_documentary
        notice = {'card_image': 'templates/disclaimer.png', 'duration': 12}
        shot = {'start': 3, 'duration': 4, 'audio': 'voice.wav'}
        self.assertEqual(check_documentary([shot, notice]), [])
        old = [notice, {'title': 'Context', 'duration': 4}, shot]
        self.assertEqual(len(check_documentary(old)), 4)
        self.assertEqual(old[0], notice)

    def test_plan_and_muted_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with wave.open(str(root / 'voice.wav'), 'wb') as wav:
                wav.setparams((1, 2, 8000, 8000, 'NONE', 'not compressed'))
                wav.writeframes(b'\0\0' * 8000)
            plan = {'chapters': [{'title': 'Example', 'shots': [
                {'start': 30, 'duration': 10, 'mute': [[2, 4]], 'label': 'CAMERA A'},
                {'start': 40, 'audio': 'voice.wav'},
                {'card_image': 'templates/disclaimer.png', 'duration': 12}]}]}
            (root / 'plan.json').write_text(json.dumps(plan))
            subprocess.run([sys.executable, str(SCRIPTS / 'build-timeline.py'), 'plan.json'], cwd=root, check=True)
            (root / 'revision.json').write_text(json.dumps({'narrated': {'1': {'start': 50}}, 'mute_margin': 0.5}))
            subprocess.run([sys.executable, str(SCRIPTS / 'build-v2.py'), 'editorial/documentary.json',
                            'editorial/cutlist.csv', 'revision.json'], cwd=root, check=True)
            result = json.loads((root / 'editorial/documentary-v2.json').read_text())['shots']
            self.assertEqual(result[-1], {'card_image': 'templates/disclaimer.png', 'duration': 12})
            self.assertTrue(all('start' in x for x in result[:-1]))
            self.assertEqual([(x['start'], x['duration']) for x in result[:2]], [(30.0, 1.5), (34.5, 5.5)])
            self.assertEqual(result[-2]['start'], 50)
            self.assertEqual(result[-2]['audio'], 'voice.wav')
            with (root / 'editorial/cutlist-v2.csv').open(newline='') as f:
                self.assertEqual(len(list(csv.DictReader(f))), 4)

    def test_missing_plan_never_defaults_to_a_case(self):
        for name in ('build-timeline.py', 'build-v2.py', 'thumbnails.py', 'thumbnail-samples.py'):
            result = subprocess.run([sys.executable, str(SCRIPTS / name)], capture_output=True)
            self.assertNotEqual(result.returncode, 0, name)

if __name__ == '__main__':
    unittest.main()
