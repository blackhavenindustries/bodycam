import csv
import hashlib
import http.client
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "scripts" / "studio_server.py"
QUEUE = ROOT / "scripts" / "studio_queue.py"
MEDIA = b"synthetic mp4 payload"


class StudioServerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        (self.workspace / "deliverables").mkdir()
        (self.workspace / "source").mkdir()
        (self.workspace / "source" / "synthetic.webm").write_bytes(b"synthetic source")

    def write_json(self, name, data):
        path = self.workspace / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def cut(self, ident="demo-long-form", revision="v1"):
        movie = f"deliverables/{ident}-{revision}.mp4"
        (self.workspace / movie).write_bytes(MEDIA)
        return {
            "id": ident, "project": "Synthetic project", "title": "Synthetic cut", "revision": revision,
            "video": movie, "sha256": hashlib.sha256(MEDIA).hexdigest(), "duration": 30,
            "spans": [{"start": 0, "end": 20, "offset": 7, "speed": 2, "camera": "Synthetic camera",
                       "source": "source/synthetic.webm"}],
            "issues": [{"id": "cue-1", "topic": "Test cue", "text": "Synthetic issue", "time": 10}],
        }

    def command(self, *args):
        return [sys.executable, str(STUDIO), "--workspace", str(self.workspace), *map(str, args)]

    def ingest(self, cut, *flags, ok=True):
        manifest = self.write_json("manifest.json", cut)
        result = subprocess.run(self.command("ingest", manifest, *flags), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        return result

    def start(self):
        process = subprocess.Popen(self.command("serve", "--port", "0"), stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, process)
        location = process.stdout.readline().strip()
        self.assertTrue(location, process.stderr.read() if process.poll() is not None else "Missing location")
        return urlsplit(location).port

    def stop(self, process):
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=5)

    def request(self, port, path, method="GET", data=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request(method, path, json.dumps(data) if data is not None else None, headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_catalog_rejects_wrong_hash_and_workspace_escapes(self):
        cut = self.cut()
        self.assertIn("SHA-256 differs", self.ingest(dict(cut, sha256="0" * 64), ok=False).stderr)
        for invalid in ("../outside.mp4", str(self.workspace / cut["video"]), "manifest.json"):
            self.ingest(dict(cut, video=invalid), ok=False)
        self.assertFalse((self.workspace / "analysis").exists())

    def test_publishing_drafts_and_ai_recommendations_are_revision_bound(self):
        cut = self.cut()
        description = self.workspace / "deliverables" / "public-copy.txt"
        description.write_text("Public title\n\nDraft copy\n\n#Bodycam\n", encoding="utf-8")
        cut["description"] = "deliverables/public-copy.txt"
        self.ingest(cut)
        home = self.workspace / "analysis" / "human-review"
        self.write_json(home / "publishing-defaults.json", {cut["id"]: {
            "revision": "v1", "YouTube": {
                "time": "2026-12-18T16:00", "timezone": "America/Chicago", "confirmed": True,
            },
        }})
        self.write_json(home / "ai-resolutions.json", [dict(
            cut=cut["id"], revision="v1", sha256=cut["sha256"], issue="cue-1", suggestion="Review the cue",
        )])
        port = self.start()
        path = "/human/publishing"
        query = f"{path}?cut={cut['id']}"
        status, _, data = self.request(port, query)
        self.assertEqual(status, 200, data)
        result = json.loads(data)
        self.assertEqual(result["platforms"]["YouTube"]["hashtags"], "#Bodycam")
        self.assertTrue(result["platforms"]["YouTube"]["confirmed"])
        self.assertEqual(result["platforms"]["Instagram"]["title"], "Public title")

        body = dict(cut=cut["id"], revision="v1", sha256=cut["sha256"], platform="YouTube",
                    fields=dict(title="Edited title", time="2026-12-19T16:00"))
        headers = {"Content-Type": "application/json"}
        status, _, data = self.request(port, path, "POST", body, headers)
        self.assertEqual(status, 200, data)
        result = json.loads(data)
        youtube = result["platforms"]["YouTube"]
        self.assertEqual(youtube["title"], "Edited title")
        self.assertFalse(youtube["confirmed"])
        self.assertEqual(youtube["confirmedTime"], "2026-12-18T16:00")
        self.assertEqual(json.loads(self.request(port, query)[2]), result)
        self.assertEqual(self.request(port, path, "POST", dict(body, revision="stale"), headers)[0], 400)
        self.assertEqual(self.request(port, path, "POST", dict(body, sha256="0" * 64), headers)[0], 400)
        self.assertEqual(self.request(port, path, "POST", dict(body, fields={"confirmed": "yes"}), headers)[0], 400)
        catalog = json.loads(self.request(port, "/human/catalog")[2])
        self.assertEqual(catalog[0]["aiRecommendations"], {"cue-1": "Review the cue"})
        self.ingest(dict(self.cut(revision="v2"), description=cut["description"]),
                    "--replace-sha256", cut["sha256"])
        current = json.loads(self.request(port, query)[2])
        self.assertEqual(current["revision"], "v2")
        self.assertEqual(current["platforms"]["YouTube"]["title"], "Public title")
        self.assertEqual(current["platforms"]["YouTube"]["confirmedTime"], "")
        catalog = json.loads(self.request(port, "/human/catalog")[2])
        self.assertEqual(catalog[0]["aiRecommendations"], {})

    def test_catalog_registers_distinct_cuts_and_requires_explicit_revision_update(self):
        cut, other = self.cut(), self.cut("demo-short-01")
        self.assertIn("registered", self.ingest(cut).stdout)
        self.assertIn("unchanged", self.ingest(cut).stdout)
        self.ingest(other)
        updated = self.cut(revision="v2")
        self.assertIn("--replace-sha256", self.ingest(updated, ok=False).stderr)
        self.ingest(updated, "--replace-sha256", "0" * 64, ok=False)
        self.ingest(updated, "--replace-sha256", cut["sha256"])
        rows = json.loads((self.workspace / "analysis/human-review/catalog.json").read_text(encoding="utf-8"))
        self.assertEqual([(row["id"], row["revision"]) for row in rows],
                         [(cut["id"], "v2"), (other["id"], "v1")])

    def test_baseline_only_for_linked_replacement(self):
        first = self.cut()
        for field, ext in (("captions", "vtt"), ("narrationTranscript", "txt")):
            first[field] = f"deliverables/first.{ext}"
            (self.workspace / first[field]).write_text("First", encoding="utf-8")
        self.ingest(first)
        second = dict(self.cut(revision="v2"), previous=first["video"],
                      captions=first["captions"], narrationTranscript="deliverables/new.txt")
        (self.workspace / second["narrationTranscript"]).write_text("New", encoding="utf-8")
        self.ingest(second, "--replace-sha256", first["sha256"])
        self.assertIn("unchanged", self.ingest(second).stdout)
        catalog = self.workspace / "analysis/human-review/catalog.json"
        row = json.loads(catalog.read_text(encoding="utf-8"))[0]
        base = row["revisionBaseline"]
        self.assertEqual(base["revision"], "v1")
        self.assertEqual(base["captionsFingerprint"], row["captionsFingerprint"])
        self.assertNotEqual(base["narrationFingerprint"], row["narrationFingerprint"])
        self.assertTrue(base["spans"][0]["source"].startswith("/human/media/"))
        self.ingest(self.cut(revision="v3"), "--replace-sha256", second["sha256"])
        self.assertNotIn("revisionBaseline", json.loads(catalog.read_text(encoding="utf-8"))[0])

    def test_loopback_range_and_saved_feedback_with_agent_queue(self):
        cut = self.cut()
        self.ingest(cut)
        cue = dict(id="agent-cue", topic="Agent cue", text="Synthetic finding", persona="Test reviewer",
                   evidence="Synthetic evidence", correction="Check test range", time=2, end=4,
                   status="Needs human attention")
        payload = dict(cut_id=cut["id"], revision=cut["revision"], sha256=cut["sha256"], issues=[cue])
        subprocess.run([sys.executable, str(QUEUE), "import", str(self.write_json("queue.json", payload))],
                       cwd=self.workspace, check=True, capture_output=True)
        port = self.start()
        self.assertEqual(self.request(port, "/")[0], 200)
        self.assertEqual(self.request(port, "/human.js")[0], 200)
        self.assertEqual(self.request(port, "/human/catalog", headers={"Host": "test.invalid"})[0], 403)
        self.assertEqual(self.request(port, "/human/catalog", headers={"Origin": "http://test.invalid"})[0], 403)
        self.assertEqual(self.request(port, "/analysis/human-review/catalog.json")[0], 404)
        status, _, body = self.request(port, "/human/catalog")
        self.assertEqual(status, 200, body)
        row = json.loads(body)[0]
        queued = row["agentQueue"]["current"][0]
        self.assertEqual(queued["topic"], cue["topic"])
        media = row["video"]
        status, headers, body = self.request(port, media, headers={"Range": "bytes=2-5"})
        self.assertEqual((status, headers["Content-Range"], body),
                         (206, f"bytes 2-5/{len(MEDIA)}", MEDIA[2:6]))
        self.assertEqual(self.request(port, media, headers={"Range": "bytes=-3"})[2], MEDIA[-3:])
        self.assertEqual(self.request(port, media, headers={"Range": "bytes=99-"})[0], 416)

        note = dict(cut=cut["id"], revision=cut["revision"], sha256=cut["sha256"], time=3,
                    action="flag", text="Synthetic feedback")
        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
        self.assertEqual(self.request(port, "/human/notes", "POST", note,
                                      dict(headers, Origin="http://test.invalid"))[0], 403)
        self.assertEqual(self.request(port, "/human/notes", "POST",
                                      dict(note, sha256="0" * 64), headers)[0], 400)
        status, _, body = self.request(port, "/human/notes", "POST", note, headers)
        self.assertEqual(status, 200, body)
        saved = json.loads(body)
        self.assertEqual(saved["sourceTime"], 13)
        self.assertEqual(json.loads(self.request(port, "/human/notes")[2]), [saved])
        csv_notes = list(csv.DictReader(io.StringIO(self.request(port, "/human/feedback.csv")[2].decode("utf-8-sig"))))
        self.assertEqual(csv_notes[0]["text"], note["text"])

        fix = dict(note, action="fix", issue=queued["id"], text="Confirm the correction")
        self.assertEqual(self.request(port, "/human/notes", "POST", fix, headers)[0], 400)
        fix["time"] = queued["time"]
        status, _, body = self.request(port, "/human/notes", "POST", fix, headers)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["topic"], cue["topic"])

        updated = self.cut(revision="v2")
        self.ingest(updated, "--replace-sha256", cut["sha256"])
        self.assertEqual(json.loads(self.request(port, "/human/notes")[2]), [])
        history = json.loads(self.request(port, "/human/history")[2])
        self.assertEqual(history[0]["text"], note["text"])
        self.assertEqual(history[0]["revision"], "v1")
        queue = json.loads(self.request(port, "/human/catalog")[2])[0]["agentQueue"]
        self.assertEqual(queue["current"], [])
        self.assertEqual(queue["history"][0]["issues"][0]["status"], "Superseded")

    def test_suggestion_actions_keep_prior_feedback_and_map_current_flags(self):
        cut = self.cut()
        self.ingest(cut)
        port = self.start()
        headers = {"Content-Type": "application/json"}
        binding = dict(cut=cut["id"], revision=cut["revision"], sha256=cut["sha256"])

        def post(path, body, expected=200):
            status, _, payload = self.request(port, path, "POST", body, headers)
            self.assertEqual(status, expected, payload)
            return json.loads(payload)

        flag = post("/human/notes", dict(binding, time=3, action="flag", text="Original flag"))
        fix = post("/human/notes", dict(binding, time=10, action="fix", issue="cue-1", text="Original fix"))
        unmapped = post("/human/notes", dict(binding, time=24, action="flag", text="No source span"))
        current = post("/human/suggestion", dict(binding, id=flag["id"], action="edit", text="Edited on v1"))
        self.assertEqual(current["noteId"], flag["id"])

        updated = self.cut(revision="v2")
        updated["spans"][0].update(start=2, end=22)
        self.ingest(updated, "--replace-sha256", cut["sha256"])
        post("/human/suggestion", dict(binding, id=flag["id"], action="resolve"), expected=400)
        binding["revision"] = updated["revision"]
        post("/human/suggestion", dict(binding, id=unmapped["id"], action="reopen"), expected=400)
        self.assertEqual(json.loads(self.request(port, "/human/notes")[2]), [])
        active = dict(binding, id=flag["id"])
        first = post("/human/suggestion", dict(active, action="resolve"))
        self.assertEqual(first, post("/human/suggestion", dict(active, action="resolve")))
        self.assertEqual(first["status"], "resolved")
        edited = post("/human/suggestion", dict(active, action="edit", text="Edited on v2"))
        self.assertEqual((edited["status"], edited["noteId"]), ("resolved", first["noteId"]))
        self.assertEqual(post("/human/suggestion", dict(active, action="reopen"))["status"], "open")
        fix_link = post("/human/suggestion", dict(binding, id=fix["id"], action="edit", text="Current fix"))

        history = {row["id"]: row for row in json.loads(self.request(port, "/human/history")[2])}
        self.assertEqual(history[flag["id"]]["text"], "Edited on v1")
        self.assertEqual(history[flag["id"]]["suggestion"]["text"], "Edited on v2")
        self.assertEqual(history[fix["id"]]["text"], "Original fix")
        self.assertEqual(history[fix_link["noteId"]]["currentTime"], 12)
        self.assertEqual(history[first["noteId"]]["currentTime"], 5)
        self.assertEqual(history[first["noteId"]]["suggestionFrom"], flag["id"])
        self.assertFalse(history[unmapped["id"]]["suggestion"]["canAct"])
        current_rows = json.loads(self.request(port, "/human/notes")[2])
        self.assertEqual([row["action"] for row in current_rows], ["flag", "resolve", "reopen", "flag"])


if __name__ == "__main__":
    unittest.main()
