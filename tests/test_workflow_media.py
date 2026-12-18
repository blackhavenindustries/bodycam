import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workflow_media import bed_seconds, caption_cues, changed_runs, intervals, story_register


class WorkflowMediaTests(unittest.TestCase):
    def test_changes_group_and_include_removed_tail(self):
        self.assertEqual(changed_runs(["a", "b", "c", "d"], ["z", "b", "m", "n", "x"]),
                         [[0, 1], [2, 5]])

    def test_parse_closed_silence(self):
        self.assertEqual(intervals("[silencedetect] silence_end: 3.15 | silence_duration: 0.91"),
                         [(2.24, 3.15)])


    def test_bed_uses_edit_frames_or_speed_adjusted_source_duration(self):
        self.assertEqual(bed_seconds({"output_frame_in": 10, "output_frame_out": 100,
                                      "duration": 9, "speed": 2}, 30), 3)
        self.assertEqual(bed_seconds({"duration": 6, "speed": 2}, None), 3)


    def test_review_register_tracks_source_jump_cues_and_exchange(self):
        captions = caption_cues("WEBVTT\n\n00:01.000 --> 00:02.100\nReady?\n\n"
                               "1\n00:00:03,000 --> 00:00:04,000\nYes.\n")
        source = {"source": "footage.mp4", "speed": 2}
        cut = {"duration": 65, "spans": [dict(source, start=0, end=3, offset=21),
                                       dict(source, start=3, end=65, offset=34)]}
        report = story_register(cut, captions)
        transition = report["transitions"][0]
        self.assertEqual(transition["source_jump_seconds"], 7)
        self.assertEqual(transition["preceding_cues"][0]["text"], "Ready?")
        self.assertEqual(transition["following_cues"][0]["text"], "Yes.")
        self.assertEqual(report["exchange_candidates"][0]["edit_time"], 1)
        self.assertEqual(report["closing_coverage"]["source_spans"][0]["source_from"]["time"], 38)
