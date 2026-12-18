import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from reuse_tracking import HEADERS, main, reconcile


CHECKED = date(2026, 12, 17)


def sent():
    return {
        "kind": "sent", "id": "sent-1", "thread_id": "thread-1", "date": "2026-12-10",
        "case_id": "Case A", "agency": "City Police", "reference": "A-1",
        "destination": "records@example.org", "source": "gmail:sent-1",
    }


def reply(status, **changes):
    return {
        "kind": "reply", "id": "reply-1", "thread_id": "thread-1", "date": "2026-12-15",
        "status": status, "source": "gmail:reply-1",
        "evidence": {
            "reviewed": True, "current_message": True, "agency_verified": True,
            "automatic": status == "Automatic reply",
            "excerpt": "Reviewed text.", "summary": "Reviewed finding.",
        },
        **changes,
    }


class ReuseTrackingTest(unittest.TestCase):
    def test_verified_portal_and_retry(self):
        rows = []
        portal = dict(sent(), thread_id="", portal_verified=True)
        self.assertFalse(reconcile(rows, [portal], CHECKED)["holds"])
        rows = []
        reconcile(rows, [sent(), reply("Delivery failed")], CHECKED)
        retry = dict(sent(), id="new", thread_id="new-thread", date="2026-12-17", replaces_sent_id="sent-1")
        self.assertFalse(reconcile(rows, [retry], CHECKED)["holds"])
        self.assertEqual([r["Status"] for r in rows], ["Delivery failed", "Awaiting response"])
        self.assertTrue(reconcile(rows, [dict(retry, id="again")], CHECKED)["holds"])

    def test_changed_terms_held(self):
        rows = []
        changed = reply("Restricted", id="new", date="2026-12-16")
        changed["evidence"]["summary"] = "Different terms"
        result = reconcile(rows, [sent(), reply("Restricted"), changed], CHECKED)
        self.assertTrue(result["holds"])
        self.assertEqual(rows[0]["Reply ID"], "reply-1")

    def test_due_at_seven_days_even_after_automatic_receipt(self):
        rows = []
        report = reconcile(rows, [sent(), reply("Automatic reply")], CHECKED)
        self.assertEqual(rows[0]["Status"], "Automatic reply")
        self.assertEqual(rows[0]["Follow-up"], "Due")
        self.assertEqual(report["follow_up_due"][0]["date"], "2026-12-17")
        self.assertEqual(report["holds"], [])

    def test_quoted_automated_and_unverified_evidence_never_clear(self):
        for flag, value in (("current_message", False), ("automatic", True), ("agency_verified", False)):
            with self.subTest(flag=flag):
                event = reply("No agency restrictions")
                event["evidence"][flag] = value
                rows = []
                report = reconcile(rows, [sent(), event], CHECKED)
                self.assertEqual(rows[0]["Status"], "Awaiting response")
                self.assertEqual(report["holds"][0]["id"], "reply-1")

    def test_alternate_thread_requires_corroboration(self):
        event = reply(
            "Conditional use", thread_id="new-thread", agency=" CITY Police ", reference="a-1",
        )
        rows = []
        report = reconcile(rows, [sent(), event], CHECKED)
        self.assertEqual(len(report["holds"]), 1)
        report = reconcile(rows, [{**event, "match_verified": True}], CHECKED)
        self.assertEqual(report["holds"], [])
        self.assertEqual(rows[0]["Status"], "Conditional use")
        self.assertEqual(rows[0]["Thread ID"], "thread-1")

    def test_ambiguous_fallback_and_conflicting_exact_thread_are_held(self):
        rows = []
        reconcile(rows, [sent()], CHECKED)
        rows.append({**rows[0], "Case ID": "Case B", "Thread ID": "thread-2", "Sent ID": "sent-2"})
        report = reconcile(rows, [
            reply("Restricted", thread_id="alternate", agency="City Police", reference="A-1", match_verified=True),
            reply("Restricted", id="reply-2", reference="B-1"),
        ], CHECKED)
        self.assertEqual(len(report["holds"]), 2)
        self.assertTrue(all(row["Status"] == "Awaiting response" for row in rows))

    def test_reviewed_terms_persist_through_auto_reply_and_replay(self):
        events = [
            sent(),
            reply("Conditional use"),
            reply("Automatic reply", id="reply-2", date="2026-12-16"),
        ]
        rows = []
        report = reconcile(rows, events, CHECKED)
        expected = dict(rows[0])
        self.assertEqual(expected["Status"], "Conditional use")
        self.assertEqual(expected["Reply ID"], "reply-1")
        self.assertEqual(report["follow_up_due"], [])
        self.assertEqual(reconcile(rows, events, CHECKED), report)
        self.assertEqual(rows, [expected])

    def test_delivery_failure_is_distinct(self):
        rows = []
        report = reconcile(rows, [sent(), reply("Delivery failed")], CHECKED)
        self.assertEqual(rows[0]["Status"], "Delivery failed")
        self.assertEqual(report["follow_up_due"], [])

    def test_later_reply_relaxing_restrictions_is_held(self):
        rows = []
        report = reconcile(rows, [
            sent(), reply("Restricted"),
            reply("No agency restrictions", id="reply-2", date="2026-12-16"),
        ], CHECKED)
        self.assertEqual(rows[0]["Status"], "Restricted")
        self.assertEqual(report["holds"][0]["id"], "reply-2")

    def test_cli_writes_proposals_and_preserves_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            tracker, events, output, report = (Path(folder, name) for name in ("in.csv", "events.json", "out.csv", "report.json"))
            with tracker.open("w", newline="", encoding="utf-8") as handle:
                csv.writer(handle).writerow(HEADERS)
            events.write_text(json.dumps({"events": [sent()]}), encoding="utf-8")
            baseline = tracker.read_bytes()
            self.assertEqual(main([
                "--tracker", str(tracker), "--events", str(events), "--as-of", CHECKED.isoformat(),
                "--output", str(output), "--report", str(report),
            ]), 0)
            self.assertEqual(tracker.read_bytes(), baseline)
            with output.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(next(csv.DictReader(handle))["Sent ID"], "sent-1")
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["holds"], [])


if __name__ == "__main__":
    unittest.main()
