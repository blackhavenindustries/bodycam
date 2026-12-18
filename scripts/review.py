"""Local, per-cut revision store and loopback review player."""
import argparse
import hashlib
import json
import math
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from render import source_path

UI = Path(__file__).with_name("review-ui")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def timestamp(value, duration):
    require(type(value) in (float, int) and 0 <= value <= duration, "Time outside this cut")
    return value


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def running(pid):
    try:
        if os.name == "nt":
            import _winapi
            handle = _winapi.OpenProcess(0x100000, False, pid)
            try:
                return _winapi.WaitForSingleObject(handle, 0) == 258
            finally:
                _winapi.CloseHandle(handle)
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


class Archive:
    def __init__(self, case, cut):
        for name in (case, cut):
            require(name and name not in (".", "..") and not re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                    and name.rstrip(" .") == name, "Invalid case or cut")
        self.case = case
        self.folder = Path("analysis") / case / "review" / cut
        self.objects = self.folder / "objects"
        self.objects.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, data TEXT)")
            db.execute("INSERT OR IGNORE INTO state VALUES (1, ?)", (json.dumps({
                "case": case, "cut": cut, "versions": [], "notes": [], "jobs": []}),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.folder / "review.sqlite", timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def state(self, update=None):
        with self.connect() as db:
            if update:
                db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT data FROM state WHERE id=1").fetchone()[0])
            for job in state["jobs"]:
                if job["status"] == "running" and job.get("pid") and not running(job["pid"]):
                    job["status"] = "interrupted"
                    if job["name"] == "Render":
                        state.pop("progress", None)
            if update:
                update(state)
                db.execute("UPDATE state SET data=? WHERE id=1", (json.dumps(state, allow_nan=False),))
            if state["versions"] and not update:
                latest = state["versions"][-1]
                peak = re.search(r"Peak:\s*([+-]?[\d.]+) dBFS", latest.get("technical", {}).get("loudness", ""))
                if peak:
                    value = float(peak[1])
                    state["jobs"].append(dict(name="True peak", status=f"{value:+.1f} dBTP" +
                        (" · hold for audio review" if value >= 0 else "")))
                state["jobs"].extend([
                    dict(name="Archived revisions", status=str(len(state["versions"]))),
                    dict(name="Open notes", status=str(sum(n["resolved"] is None for n in state["notes"]))),
                    dict(name="Review assignments", status=f"{len(latest.get('assignments', []))} assigned"),
                    dict(name="Caption sidecar", status="present" if any(Path(p).suffix.lower() in (".srt", ".ass", ".vtt") for p in latest["files"]) else "missing"),
                    dict(name="Release review", status="Hold · independent sign-off required")])
                reviews = latest.get("reviews", {})
                if latest["shots"]:
                    passed = sum(r["decision"] == "pass" for r in reviews.values())
                    held = sum(r["decision"] == "hold" for r in reviews.values())
                    state["jobs"].append(dict(name=f"V{latest['id']} scene reviews",
                                              status=f"{passed}/{len(latest['shots'])} passed · {held} held"))
            if state.get("progress") and not update:
                progress = Path(state["progress"])
                if progress.is_file():
                    data = json.loads(progress.read_text(encoding="utf-8"))
                    count = len(data["completed"])
                    state["jobs"].append(dict(name="Scenes",
                                              status=f"{count}/{data['total']} {data['status']}"))
            return state

    def store(self, path):
        path = path.resolve()
        require(path.is_relative_to(Path.cwd()) and path.is_file()
                and path.stat().st_size, f"Invalid input {path}")
        with tempfile.NamedTemporaryFile(dir=self.objects, delete=False) as stream:
            temp = Path(stream.name)
        try:
            shutil.copyfile(path, temp)
            key = digest(temp)
            target = self.objects / key
            if target.exists():
                require(digest(target) == key, "Corrupt stored asset")
            else:
                os.replace(temp, target)
            return key
        finally:
            temp.unlink(missing_ok=True)

    @contextmanager
    def stage(self, name):
        def set_status(status):
            def update(state):
                jobs = state["jobs"]
                jobs[:] = [j for j in jobs if j["name"] != name]
                jobs.append(dict(name=name, status=status, pid=os.getpid()))
                state.setdefault("events", []).append(dict(name=name, status=status,
                    at=datetime.now(timezone.utc).isoformat()))
            self.state(update)
        set_status("running")
        try:
            yield
        except BaseException:
            set_status("failed")
            raise
        set_status("complete")

    def save(self, args):
        video = args.video
        require(video.suffix.lower() == ".mp4", "Expected an MP4")
        paths = [video, *args.include]
        for ext in (".srt", ".vtt", ".ass"):
            if video.with_suffix(ext).exists():
                paths.append(video.with_suffix(ext))
        shots = []
        if args.timeline:
            paths.append(args.timeline)
            shots = json.loads(args.timeline.read_text(encoding="utf-8-sig"))["shots"]
            for shot in shots:
                for field in ("audio", "card_image", "css_overlay"):
                    if shot.get(field):
                        paths.append(Path(shot[field]))
                motion = shot.get("motion") or {}
                for field in ("image", "asset", "map", "document"):
                    if isinstance(motion.get(field), str):
                        paths.append(Path(motion[field]))
        assets = {p.resolve().relative_to(Path.cwd()).as_posix(): self.store(p) for p in set(paths)}
        movie = video.resolve().relative_to(Path.cwd()).as_posix()
        probe = min((Path(__file__).resolve().parents[1] / "tools/ffmpeg").rglob("ffprobe.exe"), key=lambda path: ("master" in str(path).lower(), str(path)), default="ffprobe")
        info = json.loads(subprocess.check_output([probe, "-v", "error", "-select_streams", "v:0",
                                                   "-show_entries", "stream=width:format=duration", "-of", "json", self.objects / assets[movie]]))
        duration = float(info["format"]["duration"])
        require(info["streams"] and math.isfinite(duration) and duration > 0, "Invalid video")
        changes = []
        for line in args.change:
            value, description = line.split(" ", 1)
            changes.append({"time": timestamp(float(value), duration), "text": description})
        sources = {source_path(shot).resolve() for shot in shots if "start" in shot}
        require(args.editor.strip() and args.label.strip(), "Supply an editor and label")
        revision = dict(label=args.label, files=sorted(assets), assets=assets, movie=movie,
                        source=None, sources={p.relative_to(Path.cwd()).as_posix(): digest(p) for p in sources},
                        duration=duration, changes=changes, shots=shots, editor=args.editor.strip())

        base = self.state()["versions"]
        latest = base[-1] if base else None
        if latest and all(latest.get(k) == v for k, v in revision.items() if k != "changes") and latest.get("requested") == changes:
            return self.state()
        if latest:
            from proof import generate
            with self.stage("Correction evidence"):
                revision["proofFolder"] = uuid4().hex
                revision["proof"] = generate(latest, revision, self.objects,
                    self.folder / "proof" / revision["proofFolder"])
                revision["proofBase"] = latest["id"]
        def append(state):
            require(len(state["versions"]) == len(base), "Another revision was saved. Retry against it.")
            if getattr(args, "reviewers", None):
                state["reviewers"] = args.reviewers
            latest = state["versions"][-1] if state["versions"] else None
            if latest and all(latest.get(k) == v for k, v in revision.items() if k !=
                              "changes") and latest.get("requested") == changes:
                return
            revision["requested"] = list(changes)
            if latest:
                offset = 0
                for index, shot in enumerate(shots):
                    if index >= len(latest["shots"]) or shot != latest["shots"][index]:
                        if offset < duration:
                            changes.append(dict(time=offset, text=f"Scene {index + 1} changed"))
                    offset += float(shot["duration"])
                if len(shots) < len(latest["shots"]):
                    changes.append(dict(time=min(offset, duration), text="Shorter shot list"))
            add_version(state, revision)
        return self.state(append)

    def restore(self, state, number):
        original = version(state, number)
        for key in set(original["assets"].values()):
            require(digest(self.objects / key) == key, "Stored asset failed verification")
        if original["source"]:
            require(digest(Path("source/original.webm")) == original["source"], "Original source differs")
        for path, key in original.get("sources", {}).items():
            require(digest(Path(path)) == key, "Camera original differs")
        add_version(state, dict(original, label=f"Restored V{number}", restoredFrom=number,
                                proof=[], proofBase=None, proofFolder=None,
                                changes=[{"time": 0, "text": f"Restore V{number}"}]))

    def export(self, number, destination):
        item = version(self.state(), number)
        require(not destination.exists(), "Choose a new recovery folder")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as work:
            root = Path(work) / "files"
            for name, key in item["assets"].items():
                target = root / name
                require(target.resolve().is_relative_to(root.resolve()), "Invalid recovery path")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.objects / key, target)
                require(digest(target) == key, "Recovery failed verification")
            root.rename(destination)

    def apply(self, route, body):
        evidence = None
        if route == "/resolve":
            from proof import make_image
            snapshot = self.state()
            note = next(n for n in snapshot["notes"] if n["id"] == body["id"])
            old = version(snapshot, note["version"])
            new = version(snapshot, body["version"])
            require(not note["resolved"] and new["id"] > old["id"], "Choose a later revision")
            after = timestamp(body["after"], new["duration"])
            first, second = old["assets"][old["movie"]], new["assets"][new["movie"]]
            directory = self.folder / "corrections"
            directory.mkdir(exist_ok=True)
            image = directory / (uuid4().hex + ".jpg")
            make_image(self.objects / first, self.objects / second, note["time"], after, image)
            evidence = dict(image=image.name, sha256=digest(image), beforeHash=first, afterHash=second)
        def update(state):
            notes = state["notes"]
            if route == "/scene":
                record_review(state, SimpleNamespace(**body))
            elif route == "/restore":
                self.restore(state, body["version"])
            elif route == "/notes":
                require(isinstance(body["notes"], list) and body["notes"], "Empty batch")
                for note in body["notes"]:
                    item = version(state, note["version"])
                    point = timestamp(note["time"], item["duration"])
                    text = note["text"].strip()
                    require(0 < len(text) <= 4000, "Write a note of up to 4000 characters")
                    circle = note.get("circle")
                    if circle is not None:
                        require(isinstance(circle, list) and len(circle) == 3 and
                                all(type(n) in (int, float) and 0 <= n <= 1 for n in circle), "Invalid circle")
                    notes.append(dict(id=len(notes) + 1, version=item["id"], time=point, text=text,
                                      circle=circle, resolved=None, after=None))
            elif route == "/resolve":
                note = next(n for n in notes if n["id"] == body["id"])
                item = version(state, body["version"])
                require(
                    not note["resolved"] and item["id"] > note["version"],
                    "Choose a later revision for an open note")
                note.update(resolved=item["id"], after=timestamp(body["after"], item["duration"]), evidence=evidence)
            else:
                raise ValueError("Unknown action")
        return self.state(update)


def version(state, number):
    require(type(number) is int and 1 <= number <= len(state["versions"]), "Unknown revision")
    return state["versions"][number - 1]


def add_version(state, item):
    reviewers = list(dict.fromkeys(r.strip() for r in state.get("reviewers", [])
        if r.strip() and r.strip().casefold() != item["editor"].casefold()))
    require(not state.get("reviewers") or reviewers, "Provide a reviewer independent of the editor")
    assignments = []
    loads = dict.fromkeys(reviewers, 0.0)
    offset = 0.0
    for index, shot in enumerate(item["shots"], 1):
        if reviewers:
            owner = min(loads, key=loads.get)
            assignments.append(dict(scene=index, reviewer=owner, status="pending", finding="", time=offset))
            loads[owner] += float(shot["duration"])
        offset += float(shot["duration"])
    state["versions"].append(dict(item, id=len(state["versions"]) + 1, reviews={}, reviewHistory=[], assignments=assignments,
                                  created=datetime.now(timezone.utc).isoformat()))


def record_review(state, args):
    item = version(state, args.version)
    require(1 <= args.scene <= len(item["shots"]), "Unknown scene")
    reviewer = args.reviewer.strip()
    require(reviewer and reviewer.casefold() != item["editor"].casefold(), "Use an independent reviewer")
    require(args.finding.strip(), "Record the observed evidence")
    require(args.decision in ("pass", "hold"), "Invalid review decision")
    if item.get("assignments"):
        task = item["assignments"][args.scene-1]
        require(task["reviewer"] == reviewer, "Only the assigned reviewer may record this finding")
        task.update(status=args.decision, finding=args.finding)
    record = dict(reviewer=reviewer, decision=args.decision, finding=args.finding,
                  created=datetime.now(timezone.utc).isoformat())
    item.setdefault("reviewHistory", []).append(dict(record, scene=args.scene))
    item["reviews"][str(args.scene)] = record


class Review(BaseHTTPRequestHandler):
    @property
    def archive(self):
        return self.server.archive


    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get(
            "Origin", "http://" + host) == "http://" + host

    def send_data(self, data, kind="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            require(0 < size <= 1000000, "Invalid request size")
            body = json.loads(self.rfile.read(size))
            self.send_data(self.archive.apply(self.path, body))
        except (ValueError, TypeError, AttributeError, KeyError, StopIteration, OSError) as exc:
            self.send_data({"error": str(exc) or "Invalid note"}, status=400)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path = self.path.split("?")[0]
        if path in ("/", "/index.html", "/style.css", "/app.js"):
            file = UI / (path[1:] or "index.html")
            return self.send_data(file.read_bytes(), mimetypes.guess_type(file)[0])
        archive = self.archive
        state = archive.state()
        if path == "/state":
            return self.send_data(state)
        captions = re.fullmatch(r"/captions/(\d+)", path)
        if captions and 1 <= int(captions[1]) <= len(state["versions"]):
            from render import FFMPEG
            item = version(state, int(captions[1]))
            for ext in (".vtt", ".srt", ".ass"):
                key = item["assets"].get(str(Path(item["movie"]).with_suffix(ext).as_posix()))
                if key:
                    result = subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-i",
                        archive.objects / key, "-f", "webvtt", "-"], capture_output=True)
                    if not result.returncode:
                        return self.send_data(result.stdout, "text/vtt; charset=utf-8")
            return self.send_error(404)
        correction = re.fullmatch(r"/correction/(\d+)", path)
        if correction:
            note = next((n for n in state["notes"] if n["id"] == int(correction[1])), None)
            if note and note.get("evidence"):
                image = archive.folder / "corrections" / note["evidence"]["image"]
                if image.is_file() and digest(image) == note["evidence"]["sha256"]:
                    return self.send_data(image.read_bytes(), "image/jpeg")
            return self.send_error(404)
        proof = re.fullmatch(r"/proof/(\d+)/([\w.-]+\.jpg)", path)
        if proof and 1 <= int(proof[1]) <= len(state["versions"]):
            revision = version(state, int(proof[1]))
            if any(entry.get("image") == proof[2] for entry in revision.get("proof", [])):
                image = archive.folder / "proof" / revision["proofFolder"] / proof[2]
                if image.is_file():
                    return self.send_data(image.read_bytes(), "image/jpeg")
            return self.send_error(404)
        match = re.fullmatch(r"/video/(\d+)", path)
        if not match or not 1 <= int(match[1]) <= len(state["versions"]):
            return self.send_error(404)
        item = version(state, int(match[1]))
        file = archive.objects / item["assets"][item["movie"]]
        return self.stream_movie(file)

    def stream_movie(self, file, media_type="video/mp4"):
        if not file.is_file():
            return self.send_error(404)
        size = file.stat().st_size
        start, end = 0, size - 1
        partial = self.headers.get("Range")
        if partial:
            span = re.fullmatch(r"bytes=(\d*)-(\d*)", partial)
            if not span or not any(span.groups()):
                return self.send_error(416)
            start = int(span[1]) if span[1] else max(0, size - int(span[2]))
            if span[1] and span[2]:
                end = min(end, int(span[2]))
            if start > end:
                return self.send_error(416)
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", media_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        remaining = end - start + 1
        self.send_header("Content-Length", str(remaining))
        self.end_headers()
        try:
            with file.open("rb") as stream:
                stream.seek(start)
                while remaining:
                    block = stream.read(min(remaining, 262144))
                    if not block:
                        break
                    self.wfile.write(block)
                    remaining -= len(block)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def render_revision(archive, args):
    # SQLite drops the lease even if the coordinator exits unexpectedly.
    with sqlite3.connect(archive.folder / "render-lock.sqlite", timeout=0) as lease:
        lease.execute("BEGIN EXCLUSIVE")
        run_render(archive, args)


def run_render(archive, args):
    from storyboard import fingerprint
    with archive.stage("Protected audio"):
        subprocess.run([sys.executable, str(Path(__file__).with_name("check-protected-audio.py")),
                        args.mutes, args.timeline], check=True)
    baseline = fingerprint(args.timeline)
    if args.approval:
        approval = json.loads(args.approval.read_text(encoding="utf-8"))
        require(approval["fingerprint"] == baseline, "Review the updated storyboard first")
        args.include.extend([args.approval, Path(approval["storyboard"])])
    else:
        require(args.preview_unapproved and args.video.stem.startswith("PRIVATE-UNAPPROVED"),
                "Supply an approval or use a named private preview")
    require(not args.video.exists(), "Use a fresh output filename for this revision")
    progress = Path("renders") / args.video.stem / "progress.json"

    def begin(state):
        state["progress"] = str(progress)
        state["jobs"] = [j for j in state["jobs"] if j["name"] != "Render"]
        state["jobs"].append(dict(name="Render", status="running", pid=os.getpid()))
    archive.state(begin)
    result = "failed"
    try:
        command = [sys.executable, str(Path(__file__).with_name("render.py")), args.timeline,
                   args.video, "--workers", str(args.workers)]
        command.extend(["--approval", args.approval] if args.approval else ["--preview-unapproved"])
        if args.software:
            command.append("--software")
        subprocess.run(command, check=True)
        require(fingerprint(args.timeline) == baseline, "Inputs changed during render")
        args.include.append(args.mutes)
        with archive.stage("Archive and assignment"):
            args.saved_id = archive.save(args)["versions"][-1]["id"]
        print("V", args.saved_id, sep="")
        result = "complete"
    finally:
        def finish(state):
            state.pop("progress", None)
            state["jobs"] = [j for j in state["jobs"] if j["name"] != "Render"]
            state["jobs"].append(dict(name="Render", status=result))
        archive.state(finish)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case")
    parser.add_argument("--cut", default="Long-form")
    commands = parser.add_subparsers(dest="action", required=True)
    save = argparse.ArgumentParser(add_help=False)
    save.add_argument("video", type=Path)
    save.add_argument("--label", required=True)
    save.add_argument("--editor", required=True)
    save.add_argument("--reviewers", nargs="+", help="Independent reviewer roster for this cut")
    save.add_argument("--include", nargs="+", type=Path, default=[])
    save.add_argument("--change", action="append", default=[], help="Edited seconds then description")
    commands.add_parser("save", parents=[save]).add_argument("--timeline", type=Path)
    render = argparse.ArgumentParser(add_help=False, parents=[save])
    render.add_argument("--timeline", type=Path, required=True)
    approval = render.add_mutually_exclusive_group()
    approval.add_argument("--approval", type=Path)
    approval.add_argument("--preview-unapproved", action="store_true")
    render.add_argument("--mutes", type=Path, required=True)
    render.add_argument("--workers", type=int, default=1)
    render.add_argument("--software", action="store_true")
    commands.add_parser("render", parents=[render])
    produce = commands.add_parser("produce", parents=[render])
    produce.add_argument("--reference", type=Path)
    produce.add_argument("--voice-reference", type=Path, action="append", default=[])
    produce.add_argument("--speaker-reference", type=Path, action="append", default=[])
    commands.add_parser("audit").add_argument("version", type=int)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    export = commands.add_parser("export")
    export.add_argument("version", type=int)
    export.add_argument("destination", type=Path)
    commands.add_parser("status")
    scene = commands.add_parser("scene")
    scene.add_argument("version", type=int)
    scene.add_argument("scene", type=int)
    scene.add_argument("decision", choices=["pass", "hold"])
    scene.add_argument("--reviewer", required=True)
    scene.add_argument("--finding", required=True)
    job = commands.add_parser("job")
    job.add_argument("name")
    job.add_argument("status")
    args = parser.parse_args()
    archive = Archive(args.case, args.cut)
    if args.action == "serve":
        with ThreadingHTTPServer(("127.0.0.1", args.port), Review) as server:
            server.archive = archive
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    elif args.action == "produce":
        from production import production
        require(args.reviewers or archive.state().get("reviewers"), "Supply independent reviewers")
        production(archive, args)
    elif args.action == "audit":
        from production import audit
        version(archive.state(), args.version)
        audit(archive, args.version)
    elif args.action == "render":
        render_revision(archive, args)
    elif args.action == "save":
        print("V", archive.save(args)["versions"][-1]["id"], sep="")
    elif args.action == "export":
        archive.export(args.version, args.destination)
    elif args.action == "scene":
        archive.state(lambda state: record_review(state, args))
    elif args.action == "job":
        def update(state):
            state["jobs"] = [j for j in state["jobs"] if j["name"] != args.name]
            state["jobs"].append(dict(name=args.name, status=args.status))
        archive.state(update)
    else:
        print(json.dumps(archive.state(), indent=2))


if __name__ == "__main__":
    main()
