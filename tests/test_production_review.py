import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from production_review import FORMAL, OMISSION_CHECKS, compare, read_pack, report, sha256
from studio_queue import import_cues, read_queue


class ProductionReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.incident = self.root / "incident.json"
        self.pack = self.root / "short"
        self.video = self.root / "cut.mp4"
        self.art = self.root / "cover.png"
        self.video.write_bytes(b"synthetic cut for identity check")
        self.art.write_bytes(b"synthetic cover for identity check")
        self.digest = sha256(self.video)
        self.run_cli("init-incident", self.incident, "--incident-id", "example")
        self.run_cli("init", self.pack, "--incident", self.incident, "--cut-id", "short-1",
                     "--kind", "short", "--revision", "r1")
        self.shared = {
            "schema": 1, "incident_id": "example",
            "evidence": [{"id": "ev", "type": "recording", "reference": "source at 30s",
                          "observation": "Participant asks to repeat an instruction."}],
            "incident_timeline": [{
                "id": "first", "description": "First exchange", "chronology": "Opening as recorded",
                "recordings": {"A": {"source": [30, 35], "camera_source": [12, 17]}},
                "evidence": ["ev"],
            }],
            "early_privacy": [{"id": "plate", "moment": "first", "kind": "visual",
                               "candidate": "Plate", "planned_treatment": "Blur", "evidence": ["ev"]}],
        }
        self.cut = read_pack(self.pack)
        for field in ("incident_id", "incident_path", "incident_sha256", "evidence", "incident_timeline", "early_privacy"):
            self.cut.pop(field)
        self.cut.update(
            editor="Editor",
            timeline=[{"id": "s1", "type": "footage", "asset": "source/original.webm", "moment": "first",
                       "camera": "A", "edit": [0, 5], "source": [30, 35], "camera_source": [12, 17],
                       "use": "primary", "evidence": ["ev"]}],
            claims=[{"id": "c1", "segment": "s1", "wording": "Participant asks for repetition.",
                     "status": "supported", "evidence": ["ev"]}],
            privacy=[
                {"id": "p1", "segment": "s1", "candidate_id": "plate", "candidate": "Plate", "treatment": "Blur checked in motion.",
                 "evidence": ["ev"], "status": "checked", "sha256": self.digest},
                {"id": "p2", "surface": "cover", "candidate": "Plate", "treatment": "Excluded by crop.",
                 "evidence": ["ev"], "status": "checked", "sha256": self.digest, "artwork_sha256": sha256(self.art)},
            ],
            retention=[{"id": "r1", "segment": "s1", "baseline_reference": "Assembly A", "baseline_edit": [2, 8],
                        "after_edit": [0, 5], "before": "Pause then request.", "after": "Open on dialogue.",
                        "viewer_effect": "Orientation from speech.", "context_tradeoff": "Context retained.",
                        "evidence": ["ev"], "sha256": self.digest}],
            independent_review=[
                {"id": check, "check": check, "reviewer": "Reviewer", "fresh_context": True,
                 "finding": "Exchange checked against recording.", "method": "Playback plus adjoining context.",
                 "disposition": "clear", "sha256": self.digest, "evidence": ["ev"]}
                for check in OMISSION_CHECKS
            ],
        )
        self.save()

    def save(self):
        self.incident.write_text(json.dumps(self.shared), encoding="utf-8")
        (self.pack / "review.json").write_text(json.dumps(self.cut), encoding="utf-8")

    def run_cli(self, *args, expect=0):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "production_review.py"),
                                 *map(str, args)], capture_output=True, text=True)
        self.assertEqual(result.returncode, expect, result.stderr)
        return result

    def audit(self):
        return json.loads(self.run_cli("audit", self.pack, "--video", self.video,
                                      "--artwork", self.art, "--duration", "5").stdout)

    def test_case_recording_matches_shared_camera_asset_when_supplied(self):
        asset = "source/agency-case/originals/camera A.mp4"
        self.cut["timeline"][0]["asset"] = asset
        self.shared["incident_timeline"][0]["recordings"]["A"]["asset"] = asset
        self.save()
        self.assertEqual(self.audit()["issues"], [])

        self.cut["timeline"][0]["asset"] = "source/agency-case/originals/camera B.mp4"
        self.save()
        self.assertIn("timeline/s1/source", {issue["id"] for issue in self.audit()["issues"]})

    def test_shared_incident_and_exact_export_studio_payload(self):
        clean = self.audit()
        self.assertEqual(clean["issues"], [])
        self.assertEqual(clean["untimed_issues"], [])
        long = self.root / "documentary"
        self.run_cli("init", long, "--incident", self.incident, "--cut-id", "long-1",
                     "--kind", "documentary", "--revision", "r1")
        self.assertEqual(read_pack(long)["incident_timeline"], read_pack(self.pack)["incident_timeline"])
        self.cut["issues"] = [{"id": "sound", "segment": "s1", "topic": "sound", "text": "Review this exchange.",
                              "correction": "Verify the dialogue against source.", "persona": "Editor",
                              "evidence": ["ev"]}]
        self.save()
        result = self.audit()
        cut = {"id": "short-1", "revision": "r1", "sha256": self.digest, "duration": 5, "video": str(self.video)}
        queue = self.root / "queue.sqlite"
        self.assertTrue(import_cues(queue, cut, result))
        self.assertFalse(import_cues(queue, cut, result))
        cue, = read_queue(queue, cut)["current"]
        self.assertEqual(cue["source_time"], 12)
        self.assertEqual(cue["time"], 0)
        self.assertIn("source at 30s", cue["evidence"])
        self.assertTrue(cue["actionable"])

    def test_invalid_source_stale_reviews_unknown_claim_and_missing_privacy(self):
        self.cut["timeline"][0]["source"] = [25, 28]
        self.cut["claims"][0]["category"] = "court_disposition"
        self.cut["retention"][0]["after_edit"] = [1, 6]
        self.cut["independent_review"][0]["reviewer"] = " editor "
        self.cut["independent_review"][1]["sha256"] = "old"
        del self.cut["privacy"][0]
        self.save()
        result = self.audit()
        flags = {row["id"] for row in result["issues"] + result["untimed_issues"]}
        self.assertTrue({"timeline/s1/source", "claims/c1", "retention/r1", "privacy/s1/plate",
                         "independent_review/missing_context", "independent_review/excluded_material"} <= flags)

    def test_revision_rechecks_different_content_and_preserves_gates(self):
        previous = read_pack(self.pack)
        self.shared["incident_timeline"][0]["chronology"] = "Verified again"
        self.cut["revision"] = "r2"
        self.cut["timeline"][0]["edit"] = [0, 4]
        self.save()
        result = compare(previous, read_pack(self.pack), self.digest, self.digest,
                         {"cover": "old"}, {"cover": "new"}, restored=True,
                         previous_sound="old", sound="new", previous_captions={"srt": "old"}, captions={"srt": "new"})
        self.assertTrue({"incident_timeline", "timeline", "sound", "captions", "artwork"} <= set(result["changed"]))
        self.assertEqual(result["changed"]["identity"], "restored revision")
        self.assertTrue(set(FORMAL) <= set(result["recheck"]))

    def test_assessment_requires_exact_export_for_review_and_protects_shared_input(self):
        check = json.loads(self.run_cli("assess", self.pack).stdout)
        self.assertIsNone(check["sha256"])
        self.assertIn("missing/artwork", {row["id"] for row in check["untimed_issues"]})
        before = self.incident.read_bytes()
        self.run_cli("assess", self.pack, "--output", self.incident, expect=2)
        self.assertEqual(self.incident.read_bytes(), before)

    def test_missing_early_privacy_inventory_is_visible_on_affected_cut(self):
        self.shared["early_privacy"] = []
        self.save()
        results = report(read_pack(self.pack), self.digest, {str(self.art): sha256(self.art)}, 5)
        self.assertIn("timeline/s1/privacy", {row["id"] for row in results["issues"]})


if __name__ == "__main__":
    unittest.main()
