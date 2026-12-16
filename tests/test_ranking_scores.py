import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ranking_scores as scores
from rank_incidents import timestamp


def upload(video_id, channel, views, observed="2026-12-16", format="Long-form", published="2026-12-01"):
    return {
        "video_id": video_id, "channel": channel, "channel_id": channel, "views": views,
        "observed": timestamp(observed), "date": observed, "format": format, "published": published,
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
    }


def tabs(statuses):
    return {
        "Priority": [
            ["Priority", "Incident", "Why here", "Format eligibility", "Status", "Previous priority", "Score", "Case ID"],
            *[[i, name, "Case rationale.", fmt, status, "Baseline" if baseline else 0, 1000, name]
              for i, (name, fmt, status, baseline) in enumerate(statuses, 1)],
        ],
        "History": [["Recorded (UTC)", "Priority", "Incident", "Case ID"]],
    }


def complete(content, effort, ratio=1):
    keys = [key for key, _, _ in scores.CATEGORIES]
    return {
        "content": content, "effort_hours": effort,
        "evidence": {key: f"Verified locator for {key}" for key in keys + ["effort_hours"]},
        **{key: ratio * maximum for key, _, maximum in scores.CATEGORIES},
    }


class ScoringTests(unittest.TestCase):
    def test_scored_priority_and_stale_evidence(self):
        fingerprint = "a" * 64
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            capacity = folder / "capacity.json"
            evidence = folder / "inputs.json"
            choices = [
                ("Held", "Full video • likely", "Hold. Already released", False),
                ("Long", "Full video • likely", "", False),
                ("Short", "Shorts first • review", "", False),
                ("Stale", "Full video • likely", "", False),
                ("Unknown", "Needs review", "", False),
                ("Unscored", "Full video • likely", "", True),
            ]
            capacity.write_text(json.dumps({
                "cases": {name: {"content_fingerprint": fingerprint} for name, *_ in choices},
            }))
            evidence.write_text(json.dumps({
                "cases": {
                    "Held": complete(fingerprint, 0),
                    "Long": complete(fingerprint, 30),
                    "Short": complete(fingerprint, 2, 0.9),
                    "Unknown": complete(fingerprint, 0),
                    "Stale": complete("b" * 64, 2),
                },
            }))
            history = [{"positions": {"Long": 1, "Short": 2, "Held": 4}}]
            input_tabs = tabs(choices)
            original_history = list(input_tabs["History"])
            case_uploads = {name: [upload(f"abcdefgh{i}a1", "a", 10000), upload(f"abcdefgh{i}a2", "b", 1000)]
                            for i, (name, *_) in enumerate(choices)}
            result = scores.apply(input_tabs, case_uploads, history,
                                  upload_paths=[], inputs_path=evidence, capacity_path=capacity)
            header, *rows = result["Priority"]
            index = {name: i for i, name in enumerate(header)}
            self.assertEqual([row[index["Incident"]] for row in rows],
                             ["Short", "Long", "Unknown", "Stale", "Unscored", "Held"])
            self.assertEqual(rows[0][index["Previous priority"]], 2)
            self.assertEqual(rows[4][index["Previous priority"]], "Baseline")
            self.assertTrue(rows[0][index[scores.PRODUCTION]] > rows[1][index[scores.PRODUCTION]])
            self.assertGreater(rows[1][index[scores.AUDIENCE]], rows[0][index[scores.AUDIENCE]])
            self.assertEqual(rows[2][index[scores.PRODUCTION]], "")
            self.assertEqual(rows[3][index[scores.AUDIENCE]], "")
            self.assertIn("stale", rows[3][index["Why here"]])
            self.assertEqual(rows[-1][index[scores.PRODUCTION]], "")
            self.assertEqual(result["History"], original_history)
            self.assertTrue(all(len(row) == len(values[0]) for values in result.values() for row in values))
            self.assertEqual(result["Method"][1], ["Scoring version", scores.VERSION])

    def test_evidence_required_and_true_zero_supported(self):
        fp = "a" * 64
        record = complete(fp, 0, 0)
        del record["evidence"]["quality"]
        points, effort, issue = scores.assessment("case", record, {"content_fingerprint": fp})
        self.assertEqual(points["thumbnail"], 0)
        self.assertNotIn("quality", points)
        self.assertEqual(effort, 0)
        self.assertEqual(issue, "")
        self.assertIsNone(scores.demand([upload("abcdefghijk", "a", 30)]))
        self.assertEqual(scores.demand([upload("abcdefghijk", "a", 0), upload("abcdefghijl", "b", 0)]), 0)
        self.assertEqual(scores.demand([upload("abcdefghijk", "a", 10**8), upload("abcdefghijl", "b", 10**8)]), 20)

    def test_velocity_baseline_format_and_saturation(self):
        current = upload("abcdefghijk", "channel", 900, format="Long-form")
        short = upload("abcdefghijl", "channel", 300, format="Shorts")
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "history.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                out = csv.writer(f)
                out.writerow(["platform", "source_url", "date", "views", "notes"])
                out.writerows([
                    ["YouTube", current["source_url"], "2026-12-06", 100, ""],
                    ["YouTube", current["source_url"], "2026-12-11", 300, ""],
                    ["YouTube", current["source_url"], "2026-12-16", 900, ""],
                ])
            baselines = scores.baseline_index([
                {"channel_id": "channel", "format": "long-form", "median_views": 300, "observed": "2026-12-15",
                 "sample_size": 4, "evidence": "Comparable recent long edits", "min_age_days": 10, "max_age_days": 20},
            ])
            header, long_row, short_row = scores.competitor_rows(
                {"case": [current, short]}, [path], baselines, {"case": "Actual incident"},
            )
            indexed = dict(zip(header, long_row))
            self.assertEqual(indexed["Age (days)"], 15)
            self.assertEqual(indexed["Lifetime views/day"], 60)
            self.assertEqual(indexed["Recent views/day"], 120)
            self.assertEqual(indexed["Momentum (views/day change)"], 80)
            self.assertEqual(indexed["Relative to median (x)"], 3)
            self.assertEqual(indexed["Matched uploads published in prior 30 days"], 2)
            self.assertEqual(indexed["Incident format split"], "Long-form: 1, Shorts: 1")
            self.assertEqual(short_row[header.index("Comparable channel median")], "")

    def test_retraction_and_view_decline_suppress_momentum(self):
        current = upload("abcdefghijk", "x", 300)
        observations = {timestamp("2026-12-11"): None, timestamp("2026-12-06"): 100}
        self.assertEqual(scores.snapshot_metrics(current, observations)[2:], (None, None))
        observations[timestamp("2026-12-11")] = 500
        self.assertEqual(scores.snapshot_metrics(current, observations)[2:], (None, None))


if __name__ == "__main__":
    unittest.main()
