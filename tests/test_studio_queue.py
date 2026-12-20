import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import studio_queue as queue
from production_review import SECTIONS, report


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
                         ["Needs human attention", "Blocked", "Human override", "Deferred"])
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

    def test_rollback_restores_matching_findings_with_original_ids(self):
        queue.import_cues(self.db, self.cut, self.payload)
        original = queue.studio_queue(self.db, self.cut)["current"]
        later = dict(self.cut, revision="B")
        queue.import_cues(self.db, later, dict(self.payload, revision="B"))
        restored = queue.studio_queue(self.db, self.cut)
        self.assertEqual(restored["current"], original)
        self.assertEqual([batch["revision"] for batch in restored["history"]], ["B"])

    def test_rejects_stale_hash_and_invalid_timing(self):
        self.payload["issues"][0]["time"] = 31
        with self.assertRaises(ValueError):
            queue.import_cues(self.db, self.cut, self.payload)
        self.payload["issues"][0]["time"] = 0
        Path(self.cut["video"]).write_bytes(b"other export")
        with self.assertRaises(ValueError):
            queue.import_cues(self.db, self.cut, self.payload)
        self.assertFalse(self.db.exists())

    def test_audit_import_keeps_findings_without_seek_targets(self):
        finding = dict(id="late", topic="Dialogue", text="Audit range needs repair",
                       correction="Reconcile the edit map", persona="Evidence reviewer")
        data = {key: [] for key in (*SECTIONS, "incident_timeline", "early_privacy")}
        data.update(cut_id="cut", revision="A", incident_id="test", incident_sha256="b" * 64,
                    kind="short", issues=[dict(finding, edit=[31, 35]),
                                         dict(finding, id="in-cut", edit=[5, 8])])
        payload = report(data, self.cut["sha256"], {}, duration=30)
        self.assertIn("finding/late", {row["id"] for row in payload["untimed_issues"]})
        self.assertTrue(queue.import_cues(self.db, self.cut, payload))
        result = queue.studio_queue(self.db, self.cut)
        current = {row["findingId"]: row for row in result["current"]}
        self.assertEqual(len(current), len(payload["untimed_issues"]) + len(payload["issues"]))
        self.assertEqual(current["finding/in-cut"]["time"], 5)
        for issue_id in ("finding/late", "missing/artwork"):
            self.assertEqual((current[issue_id]["time"], current[issue_id]["end"]), (None, None))
            self.assertTrue(current[issue_id]["actionable"])
        self.assertIn("31–35 s", current["finding/late"]["text"])
        output = self.root / "report.html"
        queue.render_report(self.cut, result, output)
        self.assertEqual(output.read_text(encoding="utf-8").count("data-seek="), 1)
