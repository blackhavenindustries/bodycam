import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workflow_audience import artwork_preview, defect_counts, subtitle_audit


class WorkflowAudienceTests(unittest.TestCase):
    def test_subtitle_audit_handles_vtt_and_srt_boundaries(self):
        text = """WEBVTT

00:00.200 --> 00:02.500 align:start
<v Caller>Did you see that?

2
00:00:02,400 --> 00:00:03,500
Did you see that? The plane.

3
00:00:04,000 --> 00:00:05,050
Yes.

4
broken --> 00:07.000
Unparseable"""
        result = subtitle_audit(text, 5.0)
        self.assertEqual(result["cueCount"], 3)
        self.assertEqual(result["malformed"], 1)
        self.assertEqual(result["overlapStartsAfterCue"], [1])
        self.assertEqual(result["repeatCandidates"], [2])
        self.assertEqual(result["finalCueEnd"], 5.05)
        self.assertEqual(result["secondsAfterFinalCue"], -0.05)

    def test_defects_count_distinct_case_and_cut(self):
        cuts = {"first": {"project": "A"}, "second": {"project": "B"}}
        row = {"action": "fix", "topic": "Audio", "issue": "named", "cut": "first"}
        result = defect_counts(cuts, [row, row, dict(row, cut="second")])
        self.assertEqual(result, {"audio": {"cuts": 2, "cases": 2}})

    def test_artwork_preview_contains_three_crops(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "input.jpg"
            preview = Path(folder) / "preview.jpg"
            Image.new("RGB", (192, 108)).save(image)
            self.assertEqual(artwork_preview([{"url": "art"}], {"art": image}, preview),
                             ["192×108"])
            with Image.open(preview) as result:
                self.assertEqual(result.size, (420, 192))
