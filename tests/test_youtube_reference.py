import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reference", ROOT / "scripts/prepare-youtube-reference.py")
ref = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)


class ReferenceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.out = self.base / "analysis" / "test" / "ref"
        self.url = "https://www.youtube.com/watch?v=TestVideo01"

    def run_helper(self, *args):
        with patch.object(ref, "ROOT", self.base), patch.object(sys, "argv", [
                "helper", self.url, str(self.out), *map(str, args)]):
            ref.main()

    def test_reject_unknown_permissions_and_invalid_urls(self):
        with self.assertRaises(SystemExit):
            self.run_helper("--download", "--permission", "pending")
        self.url += "&list=unexpected"
        with self.assertRaises(SystemExit):
            self.run_helper("--download", "--permission", "test only")
        self.assertFalse(self.out.exists())

    def test_local_and_simulated_download(self):
        source = self.base / "fixture.mp4"
        ffmpeg = ref.tool("ffmpeg")
        ffprobe = ref.tool("ffprobe")
        if not all(shutil.which(x) for x in (ffmpeg, ffprobe)):
            self.skipTest("Requires FFmpeg and FFprobe")
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=blue:s=128x72:r=5",
                        "-f", "lavfi", "-i", "sine=frequency=500", "-t", "12", source], check=True)
        real_run = subprocess.run
        def simulate(cmd, **kw):
            if cmd[0] == "yt-dlp":
                self.assertIn("--ignore-config", cmd)
                self.assertIn("--no-playlist", cmd)
                self.assertEqual(cmd[-1], self.url)
                shutil.copyfile(source, kw["cwd"] / "reference-video.mp4")
                return subprocess.CompletedProcess(cmd, 0)
            return real_run(cmd, **kw)
        with patch.object(ref, "tool", side_effect={"ffmpeg": ffmpeg, "ffprobe": ffprobe,
                                                    "yt-dlp": "yt-dlp"}.__getitem__), patch.object(subprocess, "run", simulate):
            for mode in [("--local", source), ("--download",)]:
                self.out = self.out.parent / mode[0][2:]
                self.run_helper(*mode, "--permission", "synthetic fixture")
                data = json.loads((self.out / "reference.json").read_text())
                self.assertEqual(list(data["samples"].values()), [0, 10])
                self.assertTrue((self.out / "audio.wav").stat().st_size > 1000)
                self.assertIn("pending", data["status"])
                with self.assertRaises(SystemExit):
                    self.run_helper(*mode, "--permission", "synthetic fixture")
