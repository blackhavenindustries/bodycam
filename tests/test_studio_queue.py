import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import studio_queue as queue


class StudioQueueTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        video = self.root / "private video.mp4"
        video.write_bytes(b"synthetic bytes")
        self.cut = dict(id="cut", revision="A", video=str(video), duration=30, sha256=queue.digest(video))
        self.payload = dict(cut_id="cut", revision="A", sha256=self.cut["sha256"], issues=[
            dict(id=str(i), topic="<dialogue>", text="Finding", persona="Footage reviewer",
                 evidence=["Source <line>"], correction="Replay the exchange", time=i + 1, end=i + 2,
                 status=status, source="Camera 1", source_time=15, source_end=16)
            for i, status in enumerate(queue.STATUSES.values())
        ])
        self.db = self.root / "queue.sqlite"

    def test_exact_import_history_and_report(self):
        self.assertTrue(queue.import_cues(self.db, self.cut, self.payload))
        self.assertFalse(queue.import_cues(self.db, self.cut, self.payload))
        before = queue.studio_queue(self.db, self.cut)
        self.assertEqual([e["status"] for e in before["current"] if e["actionable"]],
                         ["Needs human attention", "Blocked"])
        report = self.root / "report.html"
        queue.render_report(self.cut, before, report)
        html = report.read_text(encoding="utf-8")
        self.assertIn('data-seek="1.000000000"', html)
        self.assertIn("Source &lt;line&gt;", html)
        self.assertIn("private%20video.mp4", html)
        self.assertNotIn("<dialogue>", html)
        self.payload["issues"][1]["correction"] = "Check earlier words"
        queue.import_cues(self.db, self.cut, self.payload)
        updated = queue.studio_queue(self.db, self.cut)
        self.assertEqual(updated["current"][0]["id"], before["current"][0]["id"])
        self.assertNotEqual(updated["current"][1]["id"], before["current"][1]["id"])
        self.assertEqual({i["status"] for i in updated["history"][0]["issues"]}, {"Superseded"})
        self.assertEqual(queue.read_queue(self.db, dict(self.cut, revision="B"))["current"], [])

    def test_rejects_stale_hash_and_invalid_timing(self):
        self.payload["issues"][0]["time"] = 31
        with self.assertRaises(ValueError):
            queue.import_cues(self.db, self.cut, self.payload)
        self.payload["issues"][0]["time"] = 0
        Path(self.cut["video"]).write_bytes(b"other export")
        with self.assertRaises(ValueError):
            queue.import_cues(self.db, self.cut, self.payload)
        self.assertFalse(self.db.exists())
