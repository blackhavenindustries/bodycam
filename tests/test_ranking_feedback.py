"""Synthetic, offline integration checks for the incident ranking workflow."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ranking_feedback as feedback


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "outcomes.jsonl"
        self.base = dict(case_id="test", video_id="example0001", format="short",
                         version="2.0", forecast_at="2026-01-01T00:00:00Z",
                         published="2026-01-02T00:00:00Z", window="24h",
                         observed="2026-01-03T00:00:00Z", audience=82,
                         expected_views=1000, views=850, average_viewed_pct=112)

    def export(self, *updates):
        self.path.write_text("\n".join(json.dumps({**self.base, **entry}) for entry in updates))
        return feedback.attach({}, self.path)

    def test_empty_and_missing(self):
        self.assertEqual(len(feedback.attach({}, self.path)["Channel outcomes"]), 1)
        output = self.export({"views": None})
        self.assertEqual(output["Channel outcomes"][1][8], "")
        self.assertEqual(len(output["Forecast checks"]), 1)

    def test_corrections_and_separate_formats(self):
        output = self.export({}, {"views": 1100, "observed": "2026-01-04T00:00:00Z"},
                             {"video_id": "example0002", "format": "long", "views": 800})
        self.assertEqual(len(output["Channel outcomes"]), 3)
        self.assertEqual({r[0]: r[4] for r in output["Forecast checks"][1:]},
                         {"short": 100, "long": -200})

    def test_immutable_forecast_and_windows(self):
        for change in ({"expected_views": 1200}, {"window": "30d"}, {"ctr_pct": 130},
                       {"forecast_at": self.base["published"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.export({}, change)


if __name__ == "__main__":
    unittest.main()
