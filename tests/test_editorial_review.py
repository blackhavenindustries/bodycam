"""Test the editorial export without accessing real cases or recordings."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import editorial_review as editorial


class EditorialReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan_path = self.root / "plans.json"
        self.capacity_path = self.root / "capacity.json"
        self.ids = [f"case-{i}" for i in range(12)]
        self.case = {
            "id": self.ids[1], "name": "Incident 1", "status": "Active", "hold": False,
            "hook": "An officer asks for a timeline.", "beats": {"premise": True},
            "evidence": [{"label": "Report", "url": "https://example.com/report"}],
        }
        self.match = "abcdefghijk"
        self.content = "a" * 64
        self.tabs = {
            "Priority": [["Priority", "Incident", "Why here", "Format eligibility", "Status", "Case ID"],
                         *[[i + 1, f"Incident {i}", "Audience reason", "Needs review",
                            "Active" if i else "Hold. Pending context", key]
                           for i, key in enumerate(self.ids)]],
            "Uploads": [["Case ID", "Video ID", "Views", "Observed"],
                        [self.ids[1], self.match, 1000, "2026-12-10"]],
        }
        cue = {"camera": "Camera A", "at": "00:00:10"}
        clip = dict(cue, end="00:00:19", beat="An account changes.", cut="Hold the wide angle.")
        self.plan = {
            "text": "Open on the officer asking for a timeline.",
            "content": self.content,
            "competitors": [self.match],
            "reviewed": "2026-12-16",
            "inputs_fingerprint": editorial.review_fingerprint(self.case, [self.match]),
            "titles": ["The First Account", "A Question of Timing", "When the Timeline Changes"],
            "openings": [dict(clip, beat=f"Opening {i}") for i in range(3)],
            "runtime": "00:12:00", "runtime_reason": "Distinct exchanges support the runtime.",
            "sequence": [clip],
            "thumbnails": [dict(cue, concept=f"Concept {i}") for i in range(3)],
            "shorts": [], "no_shorts_reason": "Context exceeds a short excerpt.",
            "competitor_weaknesses": "The verified competing cut omits the setup.",
            "failure_risk": "Too many repeated accounts slow the middle.",
            "director": {"reviewer": "director-a", "finding": "Give the first exchange time to breathe."},
            "skeptic": {"reviewer": "skeptic-b", "finding": "The later setup may ground the story better."},
            "challengers": [{"case_id": self.ids[6], "reason": "Stronger source audio."}],
            "resolution": "Retain the current order because the contrast is supported.",
            "timeline": [dict(cue, edit_at="00:00:07", interest=4, reason="The audience learns the premise.")],
        }
        self.capacity = {self.ids[1]: {"content_fingerprint": self.content}}

    def export(self):
        self.plan_path.write_text(json.dumps({self.ids[1]: self.plan}), encoding="utf-8")
        self.capacity_path.write_text(json.dumps({"cases": self.capacity}), encoding="utf-8")
        return editorial.attach(copy.deepcopy(self.tabs), self.plan_path, self.capacity_path,
                                cases={self.ids[1]: self.case})

    def test_active_bounds_and_rectangular_exports(self):
        result = self.export()
        priority = result["Priority"]
        self.assertEqual(priority[0][4], "Editorial review")
        self.assertEqual(priority[1][4], "")
        self.assertTrue(priority[2][4].startswith("Reviewed"))
        self.assertEqual(priority[6][4], "Editorial review pending.")
        self.assertEqual(priority[7][4], "")
        for tab, limit in (("Top 5 Editorial", 5), ("Top 10 Deep Review", 10)):
            self.assertEqual([row[0] for row in result[tab][1:]], self.ids[1:limit + 1])
            self.assertTrue(all(len(row) == len(result[tab][0]) for row in result[tab]))
        self.assertEqual(result["Predicted Interest Timeline"][1][3:7],
                         ["00:00:07", "Camera A", "00:00:10", 4])
        self.assertNotIn("skeptic-b", str(result))

    def test_view_only_and_rank_changes_preserve_reviews(self):
        self.tabs["Uploads"][1][2:] = [10000, "2026-12-16"]
        self.tabs["Priority"][2:4] = reversed(self.tabs["Priority"][2:4])
        self.assertTrue(self.export()["Priority"][3][4].startswith("Reviewed"))

    def test_new_and_retracted_competitor_invalidate_review(self):
        self.tabs["Uploads"].append([self.ids[1], "01234567890", 10, "2026-12-16"])
        self.assertIn("competitor set changed", self.export()["Priority"][2][4])
        self.tabs["Uploads"].pop(1)
        self.assertIn("outside the current matched sample", self.export()["Priority"][2][4])

    def test_material_evidence_and_footage_changes_invalidate_review(self):
        self.case["evidence"][0]["label"] = "Updated report"
        self.assertIn("Case evidence", self.export()["Priority"][2][4])
        self.capacity[self.ids[1]]["content_fingerprint"] = "b" * 64
        self.assertIn("local footage set changed", self.export()["Priority"][2][4])

    def test_local_evidence_fingerprint_tracks_bytes(self):
        with patch.object(editorial, "ROOT", self.root):
            evidence = self.root / "summary.txt"
            evidence.write_text("Initial facts", encoding="utf-8")
            self.case["evidence"][0]["url"] = evidence.name
            self.plan["inputs_fingerprint"] = editorial.review_fingerprint(self.case, [self.match])
            evidence.write_text("Material correction", encoding="utf-8")
            result = self.export()
        self.assertIn("Case evidence", result["Priority"][2][4])
        self.assertNotIn("summary.txt", str(result))

    def test_legacy_and_invalid_schema_are_incomplete(self):
        fingerprint = self.plan.pop("inputs_fingerprint")
        self.assertIn("Incomplete legacy review", self.export()["Priority"][2][4])
        self.plan["inputs_fingerprint"] = fingerprint
        self.plan["skeptic"]["reviewer"] = self.plan["director"]["reviewer"]
        self.plan["openings"][0]["end"] = "00:00:01"
        self.plan["timeline"].append(self.plan["timeline"][0])
        result = self.export()
        self.assertIn("independent skeptic", result["Priority"][2][4])
        self.assertIn("three openings", result["Priority"][2][4])
        self.assertIn("predicted interest", result["Priority"][2][4])
        self.assertEqual(len(result["Predicted Interest Timeline"]), 1)

    def test_deep_queue_can_review_case_without_top_five_package(self):
        deep_case = self.ids[6]
        case = {"id": deep_case, "name": "Incident 6", "status": "Active", "evidence": []}
        self.plan_path.write_text(json.dumps({deep_case: {
            key: self.plan[key] for key in
            ("text", "content", "reviewed", "timeline")
        } | {"inputs_fingerprint": editorial.review_fingerprint(case, []), "competitors": []}}),
            encoding="utf-8")
        self.capacity_path.write_text(json.dumps({"cases": {deep_case: {
            "content_fingerprint": self.content}}}), encoding="utf-8")
        result = editorial.attach(copy.deepcopy(self.tabs), self.plan_path, self.capacity_path)
        self.assertTrue(result["Top 10 Deep Review"][6][4].startswith("Reviewed"))
        self.assertEqual(result["Predicted Interest Timeline"][1][0], deep_case)
        self.assertEqual(result["Priority"][7][4], "")

    def test_top_five_considers_challenger_from_deep_queue(self):
        self.plan["challengers"] = [{"case_id": self.ids[2], "reason": "First five case."}]
        self.plan["timeline"][0]["interest"] = 10
        self.assertIn("challenger assessment", self.export()["Priority"][2][4])
        self.plan["challengers"][0]["case_id"] = self.ids[6]
        self.assertEqual(self.export()["Predicted Interest Timeline"][1][6], 10)


if __name__ == "__main__":
    unittest.main()
