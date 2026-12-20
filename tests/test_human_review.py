import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from hub import Hub, ThreadingHTTPServer
import human_review as review
from studio_queue import digest, import_cues


class HumanReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        review.HOME.mkdir(parents=True)
        Path("source").mkdir()
        Path("source/camera.mp4").write_bytes(b"source camera")
        Path("deliverables").mkdir()
        Path("deliverables/edit.mp4").write_bytes(b"edited")
        self.cut = dict(id="test", revision="R1", title="Test", project="Case", sha256="a"*64,
            duration=30, video="deliverables/edit.mp4", issues=[dict(id="item", topic="Dialogue")],
            spans=[dict(start=5, end=10, source="source/camera.mp4", offset=23, camera="C1")])
        self.write_catalog()
        self.start()

    def write_catalog(self):
        (review.HOME / "catalog.json").write_text(json.dumps([self.cut]))
        review.load_catalog.cache_clear()

    def start(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Hub)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def post(self, **changes):
        body = dict(cut="test", issue="item", sha256="a"*64, action="fix", text="Check sound", time=6.25)
        body.update(changes)
        with urlopen(Request(self.url + "/human/notes", json.dumps(body).encode(),
                             {"Content-Type": "application/json"})) as r:
            return json.load(r)

    def comment(self, **changes):
        body = dict(cut="test", issue="item", revision="R1", sha256="a"*64, text="Amended")
        body.update(changes)
        with urlopen(Request(self.url + "/human/comment", json.dumps(body).encode(),
                             {"Content-Type": "application/json"})) as response:
            return json.load(response)

    def test_empty_gallery_keeps_same_cut_prior_images_for_reference(self):
        self.cut.update(id="123-short-04", revision="R3")
        self.write_catalog()

        def gallery(case, revision, key, options=True):
            folder = Path(f"analysis/{case} - Test/review/take-e/{revision}/shorts-gallery")
            folder.mkdir(parents=True, exist_ok=True)
            digest = "a" * 64 if revision == "R3" else "b" * 64
            (folder / "preview.jpg").write_bytes(revision.encode())
            row = dict(cut_id=key, revision=revision, option_id=key + "-01",
                       preview_path="preview.jpg", edit_elapsed_time="15.0", boundHash=digest)
            data = dict(movies={key: dict(movie="edit.mp4", sha256=digest)},
                        options=[row] if options else [])
            (folder / "gallery.json").write_text(json.dumps(data))

        gallery("123", "R1", "short-04")
        gallery("123", "R2", "short-04")
        gallery("123", "R3", "short-04", options=False)
        gallery("123", "R4", "short-04")
        gallery("123", "R2-other", "short-03")
        gallery("456", "R2", "short-04")
        cuts, assets = review.catalog()
        option, = cuts[self.cut["id"]]["thumbnailOptions"]
        self.assertEqual(option["priorRevision"], "R2")
        self.assertEqual(option["id"], "prior-R2-short-04-01")
        self.assertNotIn("editTime", option)
        self.assertEqual(assets[option["url"]].read_bytes(), b"R2")
        with self.assertRaises(HTTPError) as rejected:
            self.post(cut=self.cut["id"], revision="R3", issue=None, action="flag",
                      text="[thumbnail-choice:v3] 123-short-04 R3 " + option["id"])
        self.assertEqual(rejected.exception.code, 400)
        self.assertEqual(review.records(cuts), [])

        gallery("123", "R3", "short-04")
        self.write_catalog()
        cuts, assets = review.catalog()
        option, = cuts[self.cut["id"]]["thumbnailOptions"]
        self.assertNotIn("priorRevision", option)
        self.assertEqual(option["editTime"], "15.0")
        self.assertEqual(assets[option["url"]].read_bytes(), b"R3")

    def test_comment_edits_preserve_decisions_and_flag_history(self):
        flag = self.post(issue=None, action="flag")
        flag_id = f"note:{flag['id']}"
        decision = self.post(action="resolve")
        self.assertEqual(self.comment(issue=flag_id, text=" Update "), {"text": "Update"})
        self.assertEqual(self.comment(), {"text": "Amended"})
        self.start()
        with urlopen(self.url + "/human/catalog") as response:
            self.assertEqual(json.load(response)[0]["commentEdits"], {flag_id: "Update", "item": "Amended"})
        with urlopen(self.url + "/human/notes") as response:
            self.assertEqual(json.load(response), [flag, decision])
        self.cut.update(revision="R2", sha256="b"*64)
        self.write_catalog()
        with urlopen(self.url + "/human/catalog") as response:
            self.assertEqual(json.load(response)[0]["commentEdits"], {})
        with urlopen(self.url + "/human/history") as response:
            amended = json.load(response)[0]
        self.assertEqual((amended["text"], amended["originalText"]), ("Update", flag["text"]))
        for changes in (dict(issue=flag_id, revision="R2", sha256="b"*64), dict(issue="item"),
                        dict(issue="missing", revision="R2", sha256="b"*64)):
            with self.assertRaises(HTTPError):
                self.comment(**changes)

    def test_ai_resolutions_bind_to_exact_cut_and_allow_human_reopen(self):
        flag = self.post(issue=None, action="flag")
        issue = f"note:{flag['id']}"
        self.cut.update(revision="R2", sha256="b"*64)
        self.write_catalog()
        path = review.HOME / "ai-resolutions.json"
        item = dict(cut="test", revision="R2", sha256="b"*64, issue=issue, reason="Updated dialogue",
                    verification="Listened to the current export", correctionTime=0)
        path.write_text(json.dumps([item, dict(item, issue="item", revision="R1"),
                                    dict(item, issue="item", sha256="a"*64), dict(item, issue="note:999")]))
        with urlopen(self.url + "/human/catalog") as response:
            cut = json.load(response)[0]
            self.assertEqual(cut["aiResolutions"], {issue: item["reason"]})
            self.assertEqual(cut["aiCorrectionTimes"], {issue: 0})
            self.assertEqual(cut["aiVerification"], {issue: item["verification"]})
        replacement = {k: v for k, v in item.items() if k not in ("correctionTime", "verification")}
        path.write_text(json.dumps([item, dict(replacement, reason="New fix")]))
        with urlopen(self.url + "/human/catalog") as response:
            cut = json.load(response)[0]
            self.assertEqual(cut["aiResolutions"], {issue: "New fix"})
            self.assertFalse(cut.get("aiCorrectionTimes"))
            self.assertFalse(cut.get("aiVerification"))
        with urlopen(self.url + "/human/notes") as response:
            self.assertEqual(json.load(response), [])
        self.post(issue=issue, action="reopen", revision="R2", sha256="b"*64)
        with urlopen(self.url + "/human/notes") as response:
            self.assertEqual(json.load(response)[0]["action"], "reopen")
        self.cut["revision"] = "R3"
        self.write_catalog()
        with urlopen(self.url + "/human/catalog") as response:
            self.assertEqual(json.load(response)[0]["aiResolutions"], {})

    def test_thumbnail_gallery_matches_exact_revision_and_video(self):
        self.cut.update(id="123-short-04", withheld=True)
        folder = Path("analysis/123 - Test/review/take-e/E02/shorts-gallery")
        folder.mkdir(parents=True)
        (folder / "preview.jpg").write_bytes(b"private image")
        (folder.parent / "other.jpg").write_bytes(b"unlisted")
        row = dict(cut_id="short-04", revision="R1", option_id="short-04-01", preview_path="preview.jpg")
        data = dict(movies={"short-04": dict(movie="edit.mp4", sha256="a"*64)},
                    options=[row, dict(row, revision="R0"), dict(row, preview_path="../other.jpg")])
        (folder / "gallery.json").write_text(json.dumps(data))
        self.write_catalog()
        with urlopen(self.url + "/human/catalog") as response:
            option, = json.load(response)[0]["thumbnailOptions"]
        with urlopen(self.url + option["url"]) as response:
            self.assertEqual(response.read(), b"private image")
        self.cut["sha256"] = "b"*64
        self.write_catalog()
        self.assertEqual(review.catalog()[0][self.cut["id"]]["thumbnailOptions"], [])

    def test_history_targets_and_revision_isolation(self):
        note = self.post(issue=None, action="flag")
        self.post(issue="__cut__", action="approve")
        def history():
            with urlopen(self.url + "/human/history") as response:
                return json.load(response)
        self.assertEqual(history()[0]["currentTime"], 6.25)
        self.cut.update(revision="R2", sha256="b"*64)
        self.cut["spans"][0].update(start=3, speed=2)
        self.write_catalog()
        self.assertEqual(review.records(review.catalog()[0]), [])
        self.assertEqual(history()[0]["currentTime"], 3.625)
        self.cut["spans"].append(dict(self.cut["spans"][0], start=12, end=20))
        self.write_catalog()
        self.assertIsNone(history()[0]["currentTime"])
        self.cut["issues"].append(dict(id="mapped", topic=f"R1 note {note['id']} · updated",
                                       time=14, text="Check sound\n\nFixed"))
        self.write_catalog()
        self.assertEqual(history()[0]["currentTime"], 14)
        self.assertEqual(history()[0]["response"], "Fixed")

    def test_save_mapping_history_and_restart(self):
        self.assertEqual(self.post()["sourceTime"], 24.25)
        self.assertIsNone(self.post(time=10)["sourceTime"])
        self.start()
        with urlopen(self.url + "/human/notes") as r:
            self.assertEqual(len(json.load(r)), 2)
        self.cut["revision"] = "R2"
        self.write_catalog()
        with urlopen(self.url + "/human/notes") as r:
            self.assertEqual(json.load(r), [])
        with urlopen(self.url + "/human/feedback.csv") as r:
            self.assertIn(b"Check sound", r.read())

    def test_agent_findings_and_decisions_are_bound_to_the_cut_and_finding(self):
        sha = digest(Path(self.cut["video"]))
        self.cut["sha256"] = sha
        self.write_catalog()
        finding = dict(id="question", time=6.25, end=8, topic="Dialogue", text="Check words",
                       persona="Evidence reviewer", evidence=["Primary clip"], correction="Mark unclear",
                       status="Needs human attention")
        payload = dict(cut_id="test", revision="R1", sha256=sha, issues=[finding])
        queue_path = review.HOME / "agent-queue.sqlite"
        import_cues(queue_path, self.cut, payload)

        def queue():
            with urlopen(self.url + "/human/catalog") as response:
                return json.load(response)[0]["agentQueue"]

        item, = queue()["current"]
        self.assertEqual(item["evidence"], "Primary clip")
        self.assertTrue(item["actionable"])
        self.comment(issue=item["id"], sha256=sha)
        with urlopen(self.url + "/human/catalog") as response:
            self.assertEqual(json.load(response)[0]["commentEdits"], {item["id"]: "Amended"})
        note = self.post(issue=item["id"], revision="R1", sha256=sha, action="resolve")
        self.start()
        with urlopen(self.url + "/human/notes") as response:
            self.assertEqual(json.load(response), [note])
        finding["text"] = "Check the preceding exchange"
        import_cues(queue_path, self.cut, payload)
        updated = queue()
        self.assertNotEqual(updated["current"][0]["id"], item["id"])
        self.assertEqual(updated["history"][0]["issues"][0]["status"], "Superseded")
        with self.assertRaises(HTTPError):
            self.comment(issue=item["id"], sha256=sha)
        with self.assertRaises(HTTPError):
            self.post(issue=item["id"], revision="R1", sha256=sha, action="resolve")
        self.cut["revision"] = "R2"
        self.write_catalog()
        self.assertEqual(queue()["current"], [])
        with urlopen(self.url + "/human/notes") as response:
            self.assertEqual(json.load(response), [])

    def test_context_and_stale_video(self):
        note = self.post(issue=None, action="flag", contextTime=19.75)
        self.assertEqual((note["time"], note["sourceTime"]), (6.25, 19.75))
        self.cut["videoStamp"] = "0"
        self.write_catalog()
        with self.assertRaises(HTTPError):
            self.post()

    def test_stream_and_constraints(self):
        with urlopen(self.url + "/human/catalog") as r:
            data = json.load(r)[0]
        with urlopen(Request(self.url + data["spans"][0]["source"], headers={"Range":"bytes=0-5"})) as r:
            self.assertEqual(r.read(), b"source")
        for item in (dict(time=-1), dict(time=200), dict(issue="bad"), dict(sha256="x"), dict(revision="old")):
            with self.assertRaises(HTTPError):
                self.post(**item)
        self.cut["withheld"] = True
        self.write_catalog()
        with self.assertRaises(HTTPError):
            self.post(issue="__cut__", action="approve")
        with self.assertRaises(HTTPError):
            urlopen(Request(self.url + "/human/notes", headers={"Origin": "https://example.com"}))
