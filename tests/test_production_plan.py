import unittest
from scripts.production_plan import plan, roster

class PlanTest(unittest.TestCase):
    def test_handoffs(self):
        result = plan("case", ["long-form:R2", "short-01:R1"])
        tasks = {t["id"]: t for t in result["tasks"]}
        self.assertEqual(result["status"], "plan only")
        for prefix in ("case-long-form/R2/", "case-short-01/R1/"):
            def get(key):
                return tasks[prefix + key]
            self.assertEqual(get("storyboard")["requires"], ["story"])
            self.assertEqual(get("4.5")["requires_any"], [prefix+"privacy-2", prefix+"override"])
            for key, prior in [("privacy-1","studio-preview"), ("privacy-2","privacy-1"),
                               ("5-legal","4.5"), ("6-facts","5-legal"), ("7-editorial","6-facts")]:
                self.assertTrue(get(key)["independent_context"])
                self.assertIn(prefix+prior, get(key)["requires"])
            self.assertEqual(get("edit-approval")["persona"], "Human reviewer")
            self.assertEqual(get("edit-approval")["requires"], [prefix+"style-validation"])
            self.assertEqual(get("style-validation")["requires"], [prefix+"studio-preview"])
            self.assertEqual(get("style-validation")["persona"], roster()["producer"]["persona"])
            self.assertTrue(get("style-validation")["independent_context"])
            self.assertEqual(get("covers")["requires"], [prefix+"edit-approval"])
            self.assertIn(prefix+"covers", get("artwork-refs")["requires"])
            self.assertEqual(get("gemini")["requires"], [prefix+"artwork-refs"])
            self.assertNotIn(prefix+"gemini", get("studio-preview")["requires"])
            for stage in ("privacy-1", "override"):
                self.assertIn(prefix+"gallery", get(stage)["requires"])
            self.assertEqual(get("signoff")["persona"], "Human reviewer")
            self.assertEqual(get("deliver")["requires"], [prefix+"signoff"])
        self.assertEqual(get("edit")["persona"], "Shorts Editor")

    def test_coordinator_review_for_every_cut(self):
        tasks = plan("case", ["long-form:R2", "short-01:R1", "short-02:R3"])["tasks"]
        previews = [task for task in tasks if task["id"].endswith("/studio-preview")]
        self.assertEqual(len(previews), 3)
        for preview in previews:
            with self.subTest(cut=preview["id"]):
                prefix = preview["id"].removesuffix("studio-preview")
                self.assertEqual(preview["persona"], roster()["producer"]["persona"])
                self.assertEqual(preview["requires"], [prefix + "qa", prefix + "retention-after"])
                for check in (
                    "docs/editing-playbook.md#coordinator-review",
                    "in full with sound before reading other reviewers' notes",
                    "opening and interior silence against the verified source audio",
                    "burned-in captions",
                    "verify speaker labels against the source",
                    "pacing, playback speed",
                    "broken continuity",
                    "missing narration bridges",
                    "excessive masking",
                    "unexplained earlier-event labels",
                    "timed evidence and any playback gaps",
                ):
                    self.assertIn(check, preview["instruction"])

    def test_scope(self):
        for cuts in ([], ["short-01:R1","short-01:R2"], ["other:R1"]):
            with self.assertRaises(ValueError):
                plan("case", cuts)
        self.assertTrue(all(role["brief"] and role["model"] for role in roster().values()))
        tasks = plan("case", [], True)["tasks"]
        self.assertEqual({t["id"].split("/")[0] for t in tasks}, {"24h","72h","168h","672h"})
        self.assertFalse(any("deliver" in t["id"] for t in tasks))

    def test_ranked_intake(self):
        sheet = {"Priority": [["Case ID", "Priority", "Incident", "Why here", "Status",
                                "Format eligibility", "Observed", "Confidence"],
                               ["case", 1, "Example", "Test", "Hold. Check", "Full video", "today", "Low"]],
                 "Footage": [["Case ID"], ["case"]]}
        def run():
            return plan("case", ["long-form:R1"], inventory=sheet, ignore_editorial=True)
        self.assertEqual(run()["status"], "intake only")
        self.assertEqual(len(run()["tasks"]), 1)
        sheet["Priority"][1][4] = "Footage received"
        self.assertEqual(run()["status"], "plan only")
        self.assertNotIn("advisory_editorial", run()["inventory"]["cases"][0])
        sheet["Priority"][1][5] = "Shorts only"
        self.assertEqual(run()["status"], "intake only")
        sheet["Priority"][1][5] = "Full video"
        sheet["Footage"].pop()
        self.assertEqual(run()["status"], "intake only")
