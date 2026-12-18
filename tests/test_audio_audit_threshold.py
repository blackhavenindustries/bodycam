"""Exercise the real Studio audio scanner on a synthetic mono track."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = shutil.which("ffmpeg") or next((ROOT / "tools/ffmpeg").rglob("ffmpeg.exe"), None)


@unittest.skipUnless(FFMPEG, "FFmpeg required")
class AudioAuditThreshold(unittest.TestCase):
    def test_default_flags_eight_tenths_and_preserves_shorter_pause(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "test.wav"
            with wave.open(str(source), "wb") as audio:
                audio.setparams((1, 2, 8000, 0, "NONE", "NONE"))
                tone = bytes.fromhex("002000e0") * 800
                for samples in (6320, 6400, 7200):
                    audio.writeframes(tone + bytes(2 * samples))
                audio.writeframes(tone)
            data = json.loads(subprocess.check_output([
                sys.executable, ROOT / "scripts/audio-audit.py", source, "--ffmpeg", FFMPEG]))
            self.assertEqual(data["minimum_duration"], 0.8)
            self.assertEqual([round(row["end"] - row["start"], 2) for row in data["intervals"]], [0.8, 0.9])
