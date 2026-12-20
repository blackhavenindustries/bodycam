import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from import_publishing_receipt import import_receipt
from studio_publishing import FIELDS, publishing, release_evidence


class PublishingReceiptTest(unittest.TestCase):
    def test_verified_and_blocked_receipts_preserve_schedule_and_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "publishing-release-evidence.json"
            cut = dict(id="test-short-01", revision="v1", sha256="a" * 64)
            other = dict(cut, id="test-short-02")
            cuts = {entry["id"]: entry for entry in (cut, other)}
            receipt = dict(cut=cut["id"], revision="v1", sha256=cut["sha256"],
                           platform="YouTube", account="Example", state="Scheduled",
                           checkedAt="2026-12-18T14:00:00Z", postId="post-1",
                           actualTime="2026-12-26T16:00:00-06:00",
                           actualTimezone="America/Chicago", evidence="Live queue")
            import_receipt(path, cuts, receipt)
            import_receipt(path, cuts, receipt)
            with self.assertRaises(ValueError):
                import_receipt(path, cuts, dict(receipt, cut=other["id"]))
            with self.assertRaises(ValueError):
                import_receipt(path, cuts, dict(receipt, sha256="b" * 64))
            with self.assertRaises(ValueError):
                import_receipt(path, cuts, dict(receipt, actualTime="2026-12-26T16:00:00-05:00"))
            import_receipt(path, cuts, dict(receipt, state="Blocked",
                                           checkedAt="2026-12-18T15:00:00Z", exception="Editor unavailable"))
            observed = release_evidence(root, cut)["YouTube"]
            self.assertEqual(observed["actualTime"], receipt["actualTime"])
            self.assertEqual(observed["state"], "Scheduled")
            self.assertEqual(observed["exception"], "Editor unavailable")
            self.assertEqual(len(json.loads(path.read_text())[cut["id"]]["history"]), 2)
            self.assertEqual(release_evidence(root, dict(cut, revision="v2")), {})
            cut["title"] = "Example"
            before = publishing(root, cut, {})
            self.assertFalse(before["platforms"]["YouTube"]["confirmed"])
            fields = {name: {field: info[field] for field in FIELDS}
                      for name, info in before["platforms"].items()}
            fields["YouTube"]["time"] = "2026-12-26T16:00"
            approved = publishing(root, cut, {}, {"revision": "v1", "sha256": cut["sha256"],
                                                   "action": "approve", "platforms": fields})
            self.assertTrue(approved["platforms"]["YouTube"]["confirmed"])
            edited = publishing(root, cut, {}, {"revision": "v1", "sha256": cut["sha256"],
                                                "platform": "YouTube", "fields": {"time": "2026-12-27T16:00"}})
            self.assertFalse(edited["platforms"]["YouTube"]["confirmed"])
            self.assertEqual(edited["releaseEvidence"]["YouTube"]["actualTime"], receipt["actualTime"])


    def test_rollback_recovers_all_destinations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "publishing-release-evidence.json"
            def observe(revision, platform):
                cut = dict(id="example", revision=revision, sha256=revision * 64)
                import_receipt(path, {"example": cut}, dict(
                    cut="example", revision=revision, sha256=cut["sha256"], platform=platform,
                    account="Example", state="Scheduled", checkedAt="2026-12-18T14:00:00Z",
                    postId=revision + platform, actualTime="2026-12-26T16:00:00-06:00",
                    actualTimezone="America/Chicago", evidence="Live calendar"))
                return cut
            first = observe("a", "YouTube")
            observe("a", "Instagram")
            second = observe("b", "YouTube")
            self.assertEqual(release_evidence(root, first)["YouTube"]["postId"], "aYouTube")
            observe("a", "Rumble")
            self.assertEqual(set(release_evidence(root, first)), {"YouTube", "Instagram", "Rumble"})
            self.assertEqual(set(release_evidence(root, second)), {"YouTube"})


if __name__ == "__main__":
    unittest.main()
