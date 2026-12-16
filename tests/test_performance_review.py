import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from performance_review import reviews, timestamp


def publication(identifier, platform="YouTube"):
    return {
        "id": identifier,
        "platform": platform,
        "format": "short-form",
        "asset_revision": "cut-2",
        "package_revision": "package-1",
        "cohort": "organic",
        "published_at": "2026-11-01T00:00:00-05:00",
    }


def snapshot(identifier, hours=24, definition="Provider views", checkpoint="24h"):
    from datetime import timedelta

    start = timestamp("2026-11-01T05:00:00Z")
    end = start + timedelta(hours=hours)
    return {
        "id": f"{identifier}-{checkpoint}",
        "publication_id": identifier,
        "checkpoint": checkpoint,
        "coverage_start": start.isoformat(),
        "coverage_end": end.isoformat(),
        "observed_at": (end + timedelta(hours=1)).isoformat(),
        "source": "private-export.csv",
        "metrics": [{"name": "views", "unit": "count", "definition": definition, "value": 0}],
    }


class PerformanceReviewTests(unittest.TestCase):
    def test_actual_publication_elapsed_time_and_late_capture(self):
        document = {"publications": [publication("a")], "snapshots": [snapshot("a", hours=25)]}
        report = reviews(document, timestamp("2026-11-02T12:00:00Z"))
        self.assertEqual(
            [(row["checkpoint"], row["due_at"], row["status"]) for row in report["schedule"]],
            [
                ("24h", "2026-11-02T05:00:00+00:00", "captured_with_extended_window"),
                ("72h", "2026-11-04T05:00:00+00:00", "upcoming"),
                ("7d", "2026-11-08T05:00:00+00:00", "upcoming"),
                ("28d", "2026-11-29T05:00:00+00:00", "upcoming"),
            ],
        )

    def test_comparison_requires_matching_platform_format_cohort_definition_and_coverage(self):
        publications = [
            publication("a"), publication("b"), publication("c", "TikTok"),
            publication("d", "Instagram"), publication("e", "Rumble"),
            publication("f"), publication("g"), publication("h"), publication("i"),
        ]
        publications[-2]["format"] = "long-form"
        publications[-1]["cohort"] = "paid"
        snapshots = [snapshot(item["id"]) for item in publications[:5]]
        snapshots.extend([
            snapshot("f", hours=25), snapshot("g", definition="Different provider definition"),
            snapshot("h"), snapshot("i"),
        ])
        report = reviews({"publications": publications, "snapshots": snapshots},
                         timestamp("2026-11-10T00:00:00Z"))
        self.assertEqual(len(report["comparisons"]), 1)
        self.assertEqual(report["comparisons"][0]["platform"], "YouTube")
        self.assertEqual(report["comparisons"][0]["values"], [
            {"publication_id": "a", "snapshot_id": "a-24h", "value": 0},
            {"publication_id": "b", "snapshot_id": "b-24h", "value": 0},
        ])

    def test_only_available_evidence_supports_recommendations(self):
        recommendation = {
            "id": "test-intro",
            "classification": "Experiment",
            "finding": "Sampled comments asked about time jumps",
            "action": "Test a time overlay",
            "playbook_target": "docs/long-form-production-playbook.md#shape-the-edit",
            "limitations": "One case",
            "snapshot_ids": ["a-24h"],
        }
        document = {"publications": [publication("a")], "snapshots": [snapshot("a")],
                    "recommendations": [recommendation]}
        earlier = reviews(document, timestamp("2026-11-02T05:30:00Z"))
        later = reviews(document, timestamp("2026-11-02T06:30:00Z"))
        self.assertEqual(earlier["schedule"][0]["status"], "due")
        self.assertEqual(earlier["playbook_recommendations"], [])
        self.assertEqual(later["playbook_recommendations"], [recommendation])
        recommendation["snapshot_ids"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "existing snapshot"):
            reviews(document, timestamp("2026-11-10T00:00:00Z"))

    def test_rejects_incomplete_windows_and_duplicate_snapshots(self):
        document = {"publications": [publication("a")], "snapshots": [snapshot("a", hours=23)]}
        as_of = timestamp("2026-11-10T00:00:00Z")
        with self.assertRaisesRegex(ValueError, "incomplete checkpoint coverage"):
            reviews(document, as_of)
        document["snapshots"] = [snapshot("a"), dict(snapshot("a"), id="second-a-24h")]
        with self.assertRaisesRegex(ValueError, "duplicate identifier"):
            reviews(document, as_of)

    def test_example_covers_platforms_and_evidence(self):
        document = json.loads(
            (ROOT / "templates" / "review" / "performance-review.example.json").read_text(encoding="utf-8")
        )
        report = reviews(document, timestamp("2026-12-05T12:00:00Z"))
        self.assertEqual(len(report["schedule"]), 16)
        self.assertEqual(
            {row["platform"] for row in report["publications"]},
            {"YouTube", "TikTok", "Instagram", "Rumble"},
        )
        self.assertEqual({note["kind"] for note in report["snapshots"][0]["observations"]},
                         {"comment_theme", "retention", "packaging_test"})
        self.assertEqual(report["playbook_recommendations"][0]["snapshot_ids"], ["demo-yt-24h"])

    def test_review_disposition_uses_available_evidence(self):
        document = json.loads(
            (ROOT / "templates" / "review" / "performance-review.example.json").read_text(encoding="utf-8")
        )
        suggestion = document["recommendations"][0]
        suggestion["review"] = {
            "decision": "deferred",
            "reviewer": "Editorial lead",
            "reviewed_at": "2026-12-05T15:00:00Z",
            "rationale": "Wait for a comparable second cut.",
        }
        earlier = reviews(document, timestamp("2026-12-05T12:00:00Z"))
        later = reviews(document, timestamp("2026-12-05T16:00:00Z"))
        self.assertNotIn("review", earlier["playbook_recommendations"][0])
        self.assertEqual(later["playbook_recommendations"][0]["review"], suggestion["review"])
        suggestion["review"]["reviewed_at"] = "2026-12-02T15:00:00Z"
        with self.assertRaisesRegex(ValueError, "before its evidence"):
            reviews(document, timestamp("2026-12-05T16:00:00Z"))

    def test_retention_can_show_replays_above_100_percent(self):
        capture = snapshot("a")
        capture["metrics"] = [{
            "name": "retention", "unit": "percent", "value": 107,
            "definition": "Playback at editorial 00:08 including replays",
        }]
        document = {"publications": [publication("a")], "snapshots": [capture]}
        as_of = timestamp("2026-11-10T00:00:00Z")
        self.assertEqual(reviews(document, as_of)["snapshots"][0]["metrics"][0]["value"], 107)
        capture["metrics"][0]["name"] = "ctr"
        with self.assertRaisesRegex(ValueError, "percent cannot exceed 100"):
            reviews(document, as_of)

    def test_cli_reads_private_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "manifest.json"
            source.write_text(json.dumps({"publications": [publication("a")]}), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "performance_review.py"), str(source),
                 "--as-of", "2026-11-02T05:00:00Z"],
                capture_output=True, text=True, check=True,
            )
        self.assertEqual(json.loads(completed.stdout)["schedule"][0]["status"], "due")


if __name__ == "__main__":
    unittest.main()
