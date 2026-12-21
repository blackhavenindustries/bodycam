import contextlib
import csv
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest

from discovery import discovery_pipeline as pipeline


def case(case_id="test-1", priority="door/window"):
    return dict.fromkeys(pipeline.CASE_FIELDS, "") | {
        "Case ID": case_id, "Agency": "Example Police", "City": "Example City", "State": "MI",
        "Incident date": "2026-12-01", "Lookup identifiers": "Report 2026-100",
        "Custody evidence": "Door kicking", "Case evidence": "Agency release 2026-100",
        "Cruiser priority": priority, "Request destination": "https://records.example.gov/",
    }


def upload(case_id="test-1", video="abcdefghijk", views="0"):
    return {
        "Case ID": case_id, "YouTube URL": f"https://www.youtube.com/watch?v={video}",
        "Channel": "Example", "Upload date": "2026-12-01", "Views": views,
        "Format": "Full video", "Observation UTC": "2026-12-16T10:00:00Z",
        "Focal match evidence": "A matching rear camera scene at 1:14",
    }


def review(number="2026-100"):
    return {
        "official_case_number": number, "incident_verified": True,
        "subject_status": "private",
        "disposition": "eligible", "duplicate_check": "Reviewed four current inventories",
        "destination_evidence": "Public agency records page",
        "behavior_evidence": "Visible at 1:14", "request_scope": "Rear camera during transport.",
        "editorial": {"kicking": {"level": 2, "evidence": "Visible at 1:14"}},
    }


def read_output(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class DiscoveryTest(unittest.TestCase):
    def test_subject_screen_blocks_ranking_and_cruiser_drafts(self):
        with tempfile.TemporaryDirectory() as tmpdir, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmpdir)
            for i, status in enumerate(("celebrity", "public-figure", "uncertain", None)):
                item = review()
                if status is None:
                    del item["subject_status"]
                else:
                    item["subject_status"] = status
                self.assertIsNone(pipeline.request_draft(case(), item)[0])
                out = root / str(i)
                pipeline.run_pipeline([case()], [upload(views="9000000")], {"test-1": item},
                                      out, root / "memory.sqlite", 2)
                row = read_output(out / "proposed-ranking.csv")[0]
                self.assertFalse(row["Rank"] or row["Shortlist"] or row["Viral score"])
                self.assertFalse(read_output(out / "draft-queue.csv"))

    def test_single_zero_count_and_unknown_count(self):
        result = pipeline.score(case(), [upload()], {})
        self.assertEqual((result["Viral score"], result["Median views"]), (0, 0))
        self.assertEqual(result["Sample"], "Single-upload sample")
        result = pipeline.score(case(), [upload(views="")], review())
        self.assertEqual(result["Viral score"], "")
        self.assertEqual(result["Sample"], "No verified views")

    def test_same_video_with_new_observation(self):
        latest = upload(views="200") | {
            "YouTube URL": "https://youtu.be/abcdefghijk",
            "Observation UTC": "2026-12-17T10:00:00Z",
        }
        same_time = latest | {"YouTube URL": "https://www.youtube.com/watch?v=abcdefghijk"}
        result = pipeline.score(case(), [upload(views="100"), latest, same_time], review())
        self.assertEqual(result["Matched uploads"], 1)
        self.assertEqual(result["Mean views"], 200)
        self.assertEqual(result["Points kicking"], 15)
        self.assertIn("resistance", result["Missing score factors"])

    def test_full_score_and_evidence(self):
        uploads = [
            upload(video=f"abcdefghij{index}", views="1500000") | {"Channel": f"Channel {index}"}
            for index in range(5)
        ]
        scoring = {"editorial": dict.fromkeys(
            pipeline.EDITORIAL, {"level": 2, "evidence": "Verified at 1:14"}
        )}
        self.assertEqual(pipeline.score(case(), uploads, scoring)["Viral score"], 100)
        scoring["editorial"]["story"] = {"level": 2}
        with self.assertRaises(ValueError):
            pipeline.score(case(), uploads, scoring)

    def test_draft_requires_verified_incident_destination_and_duplicate_check(self):
        draft, reason = pipeline.request_draft(case(), review())
        self.assertFalse(reason)
        self.assertIn(pipeline.FEE_LANGUAGE, draft["Request draft"])
        self.assertEqual(draft["Request draft"].count(pipeline.REUSE_LANGUAGE), 1)
        self.assertIn("editing, redistribution, publication or commercial monetization", draft["Request draft"])
        self.assertIn("statutory provisions, licensing requirements or release conditions", draft["Request draft"])
        self.assertEqual(draft["Request status"], "Generated draft")
        for field in ("duplicate_check", "incident_verified", "destination_evidence"):
            draft, reason = pipeline.request_draft(case(), review() | {field: ""})
            self.assertIsNone(draft)
            self.assertTrue(reason)

    def test_default_request_scope_and_short_template(self):
        missing_scope = review()
        del missing_scope["request_scope"]
        for item in (missing_scope, missing_scope | {"request_scope": " \t"}):
            with self.subTest(review=item):
                draft, reason = pipeline.request_draft(case(), item)
                self.assertFalse(reason)
                self.assertEqual(draft["Exact scope"], pipeline.DEFAULT_REQUEST_SCOPE)
                body = draft["Request draft"]
                self.assertTrue(body.startswith(
                    "Subject: Public records request — 2026-12-01 — Example City, MI — Case 2026-100\n\nHello,"
                ))
                self.assertTrue(body.endswith("\n\nThank you."))
                self.assertLess(body.index(pipeline.EXISTING_RELEASE_LANGUAGE),
                                body.index(pipeline.DEFAULT_REQUEST_SCOPE))
                self.assertIn("all relevant responding officers, dashcam and in-car recordings", body)
                self.assertIn("applicable incident and arrest reports", body)
                self.assertIn(pipeline.REDACTION_LANGUAGE, body)
                self.assertIn("Electronic delivery only, with a $0 limit", body)
                self.assertIn("free itemized estimate only and wait for my written approval", body)

    def test_request_subject_without_optional_fields(self):
        incident = case()
        for field in ("City", "County", "State"):
            incident.pop(field, None)
        item = review()
        item.pop("official_case_number", None)
        draft, reason = pipeline.request_draft(incident, item)
        self.assertFalse(reason)
        self.assertEqual(draft["Request draft"].splitlines()[0],
                         f"Subject: Public records request — 2026-12-01 — {incident['Agency']}")

    def test_draft_preserves_explicit_gap_scope(self):
        draft, reason = pipeline.request_draft(case(), review() | {"request_scope": "  Rear camera during transport. "})
        self.assertFalse(reason)
        self.assertEqual(draft["Exact scope"], "Rear camera during transport.")
        self.assertIn(draft["Exact scope"], draft["Request draft"])
        self.assertNotIn(pipeline.DEFAULT_REQUEST_SCOPE, draft["Request draft"])

    def test_parallel_batch_and_memory(self):
        cases = [case("top"), case("other", ""), case("reserve")]
        observations = [upload("top"), upload("other", "lmnopqrstuv", "90000")]
        reviews = {"top": review(), "other": review("2026-101"), "reserve": review("2026-102")}
        with tempfile.TemporaryDirectory() as tmpdir, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmpdir)
            db = root / "memory.sqlite"
            pipeline.run_pipeline(cases, observations, reviews, root / "serial", db, 1)
            pipeline.run_pipeline(cases, observations, reviews, root / "parallel", db, 4)
            for filename in ("proposed-ranking.csv", "draft-queue.csv", "draft-holds.csv"):
                self.assertEqual((root / "serial" / filename).read_bytes(), (root / "parallel" / filename).read_bytes())
            queue = read_output(root / "parallel" / "draft-queue.csv")
            self.assertEqual([row["Case ID"] for row in queue], ["other"])
            holds = {row["Case ID"]: row["Draft blocker"] for row in read_output(root / "parallel" / "draft-holds.csv")}
            self.assertIn("below", holds["top"])
            self.assertIn("Unranked", holds["reserve"])
            ranking = read_output(root / "parallel" / "proposed-ranking.csv")
            self.assertEqual([row["Case ID"] for row in ranking], ["other", "top", "reserve"])
            with contextlib.closing(sqlite3.connect(db)) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM research").fetchone()[0], 6)
            pipeline.run_pipeline([case("alias")], [upload("alias")],
                                  {"alias": review()}, root / "alias", db, 4)
            self.assertFalse(read_output(root / "alias" / "draft-queue.csv"))
            self.assertIn("Potential duplicate", read_output(root / "alias" / "draft-holds.csv")[0]["Draft blocker"])

    def test_conflicting_video_assignments(self):
        with tempfile.TemporaryDirectory() as tmpdir, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmpdir)
            pipeline.run_pipeline([case("one"), case("two")], [upload("one"), upload("two")],
                                  {}, root / "run", root / "memory.sqlite", 2)
            ranking = read_output(root / "run" / "proposed-ranking.csv")
            self.assertEqual([row["Sample"] for row in ranking], ["Held before scoring"] * 2)

    def test_acquisition_hold_keeps_rank(self):
        with tempfile.TemporaryDirectory() as tmpdir, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmpdir)
            blocked = review() | {"disposition": "hold", "hold_reason": "Recipient unresolved"}
            pipeline.run_pipeline([case()], [upload(views="500")], {"test-1": blocked},
                                  root / "run", root / "memory.sqlite", 2)
            self.assertEqual(read_output(root / "run" / "proposed-ranking.csv")[0]["Rank"], "1")
            self.assertEqual(read_output(root / "run" / "draft-holds.csv")[0]["Draft blocker"],
                             "Recipient unresolved")


if __name__ == "__main__":
    unittest.main()
