import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import production_plan


class StandardsCoverage(unittest.TestCase):
    def test_coverage(self):
        docs = ROOT / "docs"
        rows = (docs / "standards-crosswalk.md").read_text(encoding="utf8").splitlines()
        rows = [line.split("|") for line in rows if re.match(r"^\| R\d", line)]
        self.assertEqual([r[1].strip() for r in rows], [f"R{i:02}" for i in range(1, 82)])
        original = (docs / "production-changes.md").read_text(encoding="utf8")
        ids = [int(n) for n in re.findall(r"^\| (\d+) \|", original, re.M)]
        self.assertEqual(sorted(ids), list(range(1, 82)))
        self.assertEqual({int(n) for r in rows for n in r[2].split(",")}, set(ids))
        for row in rows:
            self.assertIn(row[3].strip(), ("Keep", "New", "Enforce"))
            self.assertTrue(row[4].strip() and row[5].strip())

    def test_assignments(self):
        roles = production_plan.roster()
        self.assertGreaterEqual(len(roles), 24)
        self.assertIn("Publishing Coordinator", roles["packaging"]["brief"])
        self.assertIn("0.8 seconds", roles["sound"]["brief"])
