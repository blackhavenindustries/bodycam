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


if __name__ == "__main__":
    unittest.main()
