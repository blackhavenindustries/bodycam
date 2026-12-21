import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import workflow_tracker as w
import csv
import validate_style
import style_cards


class WorkflowTrackerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.db = w.connect(self.home)
        self.addCleanup(self.db.close)
        self.cut = dict(id="test-short-01", project="demo", revision="v1", sha256="a"*64)

    def post(self,n,**overrides):
        data = dict(item=n, actor="Verifier", state="verified", note="Test evidence", last=0)
        data.update({k:"Fixture" for k in w.FIELDS.get(n,())})
        data["assignment"] = w.events(self.db,self.cut).get(1,[{}])[0].get("id")
        data.update(overrides)
        with self.db:
            w.save(self.db,self.cut,data)

    def test_register(self):
        rows=w.snapshot(self.db,self.home,self.cut)["rows"]
        self.assertEqual(len(rows),81)
        self.assertEqual(sum(row["state"]=="pending" for row in rows),46)
        self.assertEqual(len(w.TITLES),81)
        self.assertEqual(len(set(w.OWNER)),81)

    def test_assignment_is_project_wide_and_handoff_requires_separate_checks(self):
        self.post(1,worker="Editor")
        with self.assertRaises(ValueError): self.post(3,actor="editor")
        with self.assertRaises(ValueError): self.post(2)
        self.post(3)
        self.post(21)
        self.cut.update(duration=31, issues=[])
        with self.assertRaisesRegex(ValueError, "style worksheet"):
            self.post(2)
        path = self.home / "completed.csv"
        cards = style_cards.requirements(self.cut)
        def submit(status="Verified", actor="Verifier", skip=0):
            with path.open("w", newline="", encoding="utf8") as f:
                out = csv.writer(f)
                out.writerow(style_cards.fields)
                for card in cards[skip:]:
                    out.writerow(style_cards.identity(self.cut,card)+[status,"audible speech",
                        "original 1s","retain","edges checked",actor+" | 2026-01-01"])
            validate_style.validate(self.db,self.cut,path)
        for args in (("Fix",),("Unverified",),("Verified","Editor"),("Verified","Verifier",1)):
            with self.assertRaises(ValueError):
                submit(*args)
        submit()
        self.post(2)
        with self.assertRaises(ValueError): self.post(2)
        self.assertEqual(set(w.events(self.db,dict(self.cut,revision="v2"))),{1})
        self.assertEqual(w.events(self.db,dict(self.cut,id="other",project="other")),{})
        self.post(3,state="pending",last=w.events(self.db,self.cut)[3][0]["id"])
        self.assertEqual(w.snapshot(self.db,self.home,self.cut)["rows"][1]["state"],"pending")

    def test_style_cards_cover_full_documentary_and_short(self):
        for suffix in ("long-form","short-01"):
            cut = dict(self.cut,id="demo-"+suffix,duration=127.5,
                       issues=[dict(id="cue",time=4,end=9,topic="Title")])
            cards = style_cards.requirements(cut)
            intervals = [(r["start"],r["end"]) for r in cards if r["origin"]=="Continuous review"]
            self.assertEqual(intervals[0][0],0)
            self.assertEqual(intervals[-1][1],127.5)
            self.assertTrue(all(a[1]==b[0] for a,b in zip(intervals,intervals[1:])))
            self.assertIn("Catalog issue cue",[r["origin"] for r in cards])
            style_cards.queue_review(self.home,cut)
            self.assertTrue((self.home/"style-review"/cut["sha256"]/(cut["id"]+".csv")).exists())

    def test_advisory_findings_and_stale_media(self):
        folder=self.home/"workflow-media"
        folder.mkdir()
        value=dict(cut=self.cut["id"],revision="v1",sha256=self.cut["sha256"],
                   findings={"15":{"status":"verified","summary":"No gaps"}})
        (folder/"test-short-01.json").write_text(json.dumps(value))
        row=w.snapshot(self.db,self.home,self.cut)["rows"][14]
        self.assertEqual(row["state"],"pending")
        self.assertEqual(row["finding"]["summary"],"No gaps")
        changed = dict(self.cut, sha256="b"*64)
        self.assertFalse(w.reports(self.home, changed))
        self.assertEqual(w.snapshot(self.db, self.home, changed)["staleEvidence"], ["media"])

    def test_decisions_and_case_blocker_counts(self):
        self.post(77, state="blocked", decision="Choose the comparison cut")
        sibling = dict(self.cut, id="test-short-02")
        with self.db:
            w.save(self.db, sibling, dict(item=77, actor="Reviewer", note="No comparison available",
                                         state="blocked", last=0))
        snap = w.snapshot(self.db, self.home, self.cut, [sibling])
        self.assertEqual(snap["caseBlockers"], dict(standards=1, instances=2, cutsWithBlockers=2))
        self.assertEqual(snap["rows"][76]["decision"], "Choose the comparison cut")
        self.assertIsNone(w.snapshot(self.db, self.home, sibling)["rows"][76]["decision"])
        self.post(77, last=snap["rows"][76]["log"][0]["id"])
        self.assertIsNone(w.snapshot(self.db, self.home, self.cut)["rows"][76]["decision"])

    def test_artwork_invalidates_review(self):
        sig=json.loads(w.scope(self.cut,59))[-1]
        self.post(59,artworkSignature=sig)
        self.post(34,artworkSignature=sig)
        self.cut["thumbnailOptions"]=[{"url":"changed"}]
        self.assertFalse(w.events(self.db,self.cut))
        with self.assertRaises(ValueError): self.post(59,artworkSignature=sig)

    def test_new_blocker_overrides_prior_review(self):
        self.post(77)
        folder=self.home/"workflow-media"
        folder.mkdir()
        value=dict(cut=self.cut["id"],revision="v1",sha256=self.cut["sha256"],
                   findings={"77":{"status":"blocked","summary":"Missing prior"}})
        (folder/"test-short-01.json").write_text(json.dumps(value))
        self.assertEqual(w.snapshot(self.db,self.home,self.cut)["rows"][76]["state"],"blocked")

    def test_new_ai_repairs_need_evidence_and_distinct_reviewer(self):
        from unittest.mock import patch
        import studio_resolve_ai as ai
        video=self.home/"cut.mp4"
        video.write_bytes(b"fixture")
        cut=dict(self.cut,video="url",sha256=ai.digest(video),issues=[{"id":"a"}],duration=20)
        args=(cut["id"],cut["revision"],cut["sha256"],{"a":"New audio"},{"a":"Listen again"})
        with patch.object(ai.review,"HOME",self.home), patch.object(ai.review,"catalog",return_value=({cut["id"]:cut},{"url":video})), patch.object(ai.review,"with_agent_queues",side_effect=lambda c:c), patch.object(ai.review,"records",return_value=[]):
            with self.assertRaises(ValueError):
                ai.record(*args)
            fix=dict(editor="A",verifier="a",verification="Listened",correctionTime=0)
            with self.assertRaises(ValueError):
                ai.record(*args,{"a":fix})
            ai.record(*args,{"a":dict(fix,verifier="B")})
            self.assertEqual(json.loads((self.home/"ai-resolutions.json").read_text())[0]["verifier"],"B")
