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
    def test_plan_and_muted_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with wave.open(str(root / 'voice.wav'), 'wb') as wav:
                wav.setparams((1, 2, 8000, 8000, 'NONE', 'not compressed'))
                wav.writeframes(b'\0\0' * 8000)
            plan = {'chapters': [{'title': 'Example', 'shots': [
                {'card_image': 'templates/disclaimer.png', 'duration': 12},
                {'start': 30, 'duration': 10, 'mute': [[2, 4]], 'label': 'CAMERA A'},
                {'label': 'Context', 'title': 'A claim', 'audio': 'voice.wav'}]}]}
            (root / 'plan.json').write_text(json.dumps(plan))
            subprocess.run([sys.executable, str(SCRIPTS / 'build-timeline.py'), 'plan.json'], cwd=root, check=True)
            (root / 'revision.json').write_text(json.dumps({'narrated': {'2': {'start': 50}}, 'mute_margin': 0.5}))
            subprocess.run([sys.executable, str(SCRIPTS / 'build-v2.py'), 'editorial/documentary.json',
                            'editorial/cutlist.csv', 'revision.json'], cwd=root, check=True)
            result = json.loads((root / 'editorial/documentary-v2.json').read_text())['shots']
            self.assertEqual(result[0]['card_image'], 'templates/disclaimer.png')
            self.assertEqual([(x['start'], x['duration']) for x in result[1:3]], [(30.0, 1.5), (34.5, 5.5)])
            self.assertEqual(result[-1]['start'], 50)
            with (root / 'editorial/cutlist-v2.csv').open(newline='') as f:
                self.assertEqual(len(list(csv.DictReader(f))), 4)

    def test_missing_plan_never_defaults_to_a_case(self):
        for name in ('build-timeline.py', 'build-v2.py', 'thumbnails.py', 'thumbnail-samples.py'):
            result = subprocess.run([sys.executable, str(SCRIPTS / name)], capture_output=True)
            self.assertNotEqual(result.returncode, 0, name)

if __name__ == '__main__':
    unittest.main()
