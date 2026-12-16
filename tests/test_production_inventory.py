import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.production_inventory import build_inventory


def sheet(header, *rows):
    return [[], [""], [], [], ["", *header], *[["", *row] for row in rows]]


class ProductionInventoryTest(unittest.TestCase):
    def setUp(self):
        self.snapshot = {
            "Priority": sheet(
                ("Priority", "Incident", "Why here", "Status", "Format eligibility",
                 "Observed", "Confidence", "Case ID"),
                ("10", "Incident", "Reason", "Hold. Context", "Shorts only", "December", "Low", "A"),
                ("2", "Incident", "Reason", "Active", "Documentary candidate", "November", "High", "B"),
                ("TBD", "Incident", "Reason", "Active", "", "", "", "case"),
            ),
            "Footage": sheet(
                ("Case ID", "Prior evidence"), ("B", "One"), ("B", "Two"),
                ("Case", "Different identifier"), ("", "Unassigned")
            ),
            "Top 5 Editorial": sheet(("Case ID", "Opening options"), ("B", "Idea")),
            "Top 10 Deep Review": sheet(("Case ID", "Resolution"), ("B", "Review")),
        }

    def test_priority_and_exact_id_join_preserve_uncertainty(self):
        inventory = build_inventory(self.snapshot)
        first, second, third = inventory["cases"]
        self.assertEqual([first["Priority"], second["Priority"], third["Priority"]], [2, 10, None])
        self.assertEqual(second["Status"], "Hold. Context")
        self.assertEqual(first["Format eligibility"], "Documentary candidate")
        self.assertEqual(first["Observed"], "November")
        self.assertEqual(first["Confidence"], "High")
        self.assertEqual(first["Incident"], "Incident")
        self.assertEqual(first["Why here"], "Reason")
        self.assertEqual([item["Prior evidence"] for item in first["footage"]], ["One", "Two"])
        self.assertEqual(first["advisory_editorial"]["Top 5 Editorial"][0]["Opening options"], "Idea")
        self.assertEqual(first["advisory_editorial"]["Top 10 Deep Review"][0]["Resolution"], "Review")
        self.assertEqual(third["footage"], [])
        self.assertEqual(inventory["production_clearance"], "requires separate verification")
        issues = {(item["code"], item.get("case_id")) for item in inventory["issues"]}
        self.assertEqual(issues, {
            ("duplicate_case_id", "B"), ("missing_footage", "A"), ("missing_footage", "case"),
            ("unmatched_footage", "Case"), ("missing_or_invalid_case_id", None),
            ("invalid_priority", "case"),
        })

    def test_duplicate_priority_rows_remain_visible(self):
        self.snapshot["Priority"].append(self.snapshot["Priority"][5])
        inventory = build_inventory(self.snapshot, "A")
        self.assertEqual([entry["Case ID"] for entry in inventory["cases"]], ["A", "A"])
        duplicate, = [issue for issue in inventory["issues"] if issue["code"] == "duplicate_case_id"]
        self.assertEqual(duplicate["rows"], [6, 9])

    def test_cli_filters_case_and_can_ignore_editorial(self):
        self.snapshot["Top 5 Editorial"] = "ignored"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.json"
            path.write_text(json.dumps(self.snapshot), encoding="utf-8")
            script = Path(__file__).resolve().parents[1] / "scripts" / "production_inventory.py"
            process = subprocess.run(
                [sys.executable, str(script), str(path), "--case", "B", "--ignore-editorial"],
                check=True, capture_output=True, text=True,
            )
        result = json.loads(process.stdout)
        case, = result["cases"]
        self.assertEqual(case["Case ID"], "B")
        self.assertNotIn("advisory_editorial", case)
        self.assertTrue(all(item.get("case_id") in (None, "B") for item in result["issues"]))
