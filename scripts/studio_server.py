"""Serve private local Studio playback and register verified cut manifests."""

import argparse
from contextlib import closing
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from threading import Event

import human_review


MOVIE = {".mp4", ".webm", ".mov", ".m4v"}
ART = {".jpg", ".jpeg", ".png", ".webp"}
TEXT = {".txt", ".md"}
CAPTIONS = {".srt", ".vtt"}
MEDIA_FIELDS = {"video": MOVIE, "previous": MOVIE, "cover": ART, "privateAlternate": ART,
                "description": TEXT, "captions": CAPTIONS}
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
SHA256 = re.compile(r"[0-9a-f]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def string(value, name):
    require(isinstance(value, str) and value.strip(), f"{name} requires text")
    return value


def seconds(value, name):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
            f"{name} requires finite, nonnegative elapsed seconds")
    return value


def rows(value, name):
    require(isinstance(value, list) and all(isinstance(item, dict) for item in value),
            f"{name} requires an array of objects")
    return value


def media_path(value, allowed, name):
    raw = Path(string(value, name))
    root = Path.cwd().resolve()
    require(not raw.is_absolute() and not raw.drive and not raw.root and ".." not in raw.parts,
            f"{name} requires a workspace-relative path")
    path = raw.resolve(strict=True)
    rel = path.relative_to(root)
    require(rel.parts and rel.parts[0] in {"analysis", "deliverables", "source"},
            f"{name} is outside the allowed workspace media directories")
    require(path.is_file() and path.suffix.lower() in allowed, f"{name} has an unsupported file type")
    return rel.as_posix()


def fingerprint(path):
    def identity(snapshot):
        return (snapshot.st_dev, snapshot.st_ino, snapshot.st_size,
                snapshot.st_mtime_ns, snapshot.st_ctime_ns)

    before = path.stat()
    with path.open("rb") as stream:
        handle_before = os.fstat(stream.fileno())
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
        handle_after = os.fstat(stream.fileno())
    after = path.stat()
    require(identity(before) == identity(after) and identity(handle_before) == identity(handle_after),
            "Video changed while checking SHA-256")
    return sha, str(after.st_mtime_ns)


def manifest_cut(raw):
    require(isinstance(raw, dict), "Manifest requires one cut object")
    cut = {key: string(raw.get(key), key) for key in ("id", "project", "title", "revision", "sha256")}
    require(IDENTIFIER.fullmatch(cut["id"]), "Invalid cut ID")
    require(SHA256.fullmatch(cut["sha256"]), "Expected lowercase video SHA-256")
    duration = seconds(raw.get("duration"), "duration")
    require(duration > 0, "duration must be positive")
    cut["duration"] = duration
    for key, types in MEDIA_FIELDS.items():
        if key == "video" or raw.get(key):
            cut[key] = media_path(raw.get(key), types, key)
    for key in ("withheld", "deferred"):
        if key in raw:
            require(type(raw[key]) is bool, f"{key} requires true or false")
            cut[key] = raw[key]
    if "references" in raw:
        references = raw["references"]
        require(isinstance(references, list), "references requires an array")
        for pair in references:
            require(isinstance(pair, list) and len(pair) == 2, "references require label and video ID pairs")
            string(pair[0], "reference label")
            require(re.fullmatch(r"[A-Za-z0-9_-]{11}", string(pair[1], "reference ID")),
                    "Invalid YouTube video ID")
        cut["references"] = references
    cut["spans"] = []
    end = 0
    for span in rows(raw.get("spans", []), "spans"):
        start = seconds(span.get("start"), "span start")
        finish = seconds(span.get("end"), "span end")
        require(end <= start < finish <= duration, "Spans must be ordered, disjoint and inside the cut")
        end = finish
        item = {"start": start, "end": finish}
        if span.get("source"):
            item.update(source=media_path(span["source"], MOVIE, "span source"),
                        camera=string(span.get("camera"), "span camera"),
                        offset=seconds(span.get("offset"), "span offset"),
                        speed=seconds(span.get("speed", 1), "span speed"))
            require(item["speed"] > 0, "span speed must be positive")
        cut["spans"].append(item)
    cut["issues"] = []
    ids = set()
    for issue in rows(raw.get("issues", []), "issues"):
        ident = issue.get("id")
        require(type(ident) in (int, str) and IDENTIFIER.fullmatch(str(ident)),
                "Invalid issue ID")
        require(str(ident) not in ids, "Duplicate issue ID")
        ids.add(str(ident))
        start = seconds(issue.get("time"), "issue time")
        end = seconds(issue.get("end", start), "issue end")
        require(start < duration and start <= end <= duration, "Issue range must be inside the cut")
        row = dict(id=ident, time=start, end=end, topic=string(issue.get("topic"), "issue topic"),
                   text=string(issue.get("text"), "issue text"))
        for key in ("artId", "findingId"):
            if key in issue:
                row[key] = string(issue[key], f"issue {key}")
        cut["issues"].append(row)
    sha, stamp = fingerprint(Path(cut["video"]))
    require(sha == cut["sha256"], "Video SHA-256 differs from the manifest")
    cut["videoStamp"] = stamp
    for field in ("captions", "narration"):
        if field == "captions" and cut.get(field):
            companion = Path(cut[field])
        elif field == "narration" and raw.get("narrationTranscript"):
            companion = Path(media_path(raw["narrationTranscript"], TEXT, "narrationTranscript"))
        else:
            continue
        cut[field + "Fingerprint"] = fingerprint(companion)[0]
    return cut


def review_directory():
    home = human_review.HOME.absolute()
    require(home.resolve() == home, "Review directory must stay inside the workspace")
    for name in ("catalog.json", "catalog-write.sqlite", "feedback.sqlite", "agent-queue.sqlite"):
        child = home / name
        require(child.resolve() == child, f"Review file redirects outside its expected path: {name}")
    home.mkdir(parents=True, exist_ok=True)
    return home


def write_catalog(path, cuts):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as output:
        temporary = Path(output.name)
        try:
            json.dump(cuts, output, ensure_ascii=False, allow_nan=False, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
            output.close()
            temporary.replace(path)
        finally:
            output.close()
            temporary.unlink(missing_ok=True)


def ingest(path, expected=None):
    cut = manifest_cut(json.loads(path.read_text(encoding="utf-8-sig")))
    home = review_directory()
    catalog = home / "catalog.json"
    with closing(sqlite3.connect(home / "catalog-write.sqlite", timeout=5)) as lock, lock:
        lock.execute("BEGIN EXCLUSIVE")
        cuts = rows(json.loads(catalog.read_text(encoding="utf-8-sig")), "catalog") if catalog.exists() else []
        matches = [i for i, row in enumerate(cuts) if row.get("id") == cut["id"]]
        require(len(matches) <= 1, "Duplicate cut in existing catalog")
        if matches:
            previous = cuts[matches[0]]
            if cut == {k: v for k, v in previous.items() if k != "revisionBaseline"}:
                return "unchanged"
            require(expected and previous["sha256"] == expected,
                    "Cut already exists. Supply --replace-sha256 with its current hash.")
            require(cut["revision"] != previous["revision"] and cut["video"] != previous["video"],
                    "A replacement requires a fresh revision and video path")
            require(cut["project"] == previous["project"], "A replacement must keep the existing project")
            if cut.get("previous") == previous["video"]:
                baseline = {k: previous[k] for k in ("revision", "duration", "captionsFingerprint",
                                                     "narrationFingerprint") if k in previous}
                baseline["spans"] = [
                    {**span, **({"source": "/human/media/" + hashlib.sha256(
                        str(Path(span["source"]).resolve()).encode()).hexdigest()} if span.get("source") else {})}
                    for span in previous.get("spans", [])
                ]
                cut["revisionBaseline"] = baseline
            cuts[matches[0]] = cut
        else:
            require(expected is None, "No existing cut matches --replace-sha256")
            cuts.append(cut)
        from style_cards import queue_review
        queue_review(home, cut)
        write_catalog(catalog, cuts)
    return "registered"


class StudioHandler(BaseHTTPRequestHandler):
    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get_all("Host") == [host]
                and self.headers.get_all("Origin", []) in ([], ["http://" + host])
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def send_data(self, data, kind="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path.partition("?")[0] in ("/human/publishing", "/human/production-record", "/human/workflow"):
            return human_review.handle(self)
        self.path = self.path.partition("?")[0]
        if self.path == "/":
            self.path = "/human"
        if self.path in ("/human", "/human.css", "/human.js") or self.path.startswith("/human/"):
            return human_review.handle(self)
        self.send_error(404)

    def do_POST(self):
        if not self.allowed():
            return self.send_error(403)
        return human_review.handle(self, post=True)

    def stream_movie(self, file, media_type="video/mp4"):
        if not file.is_file():
            return self.send_error(404)
        with file.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            span = self.headers.get("Range")
            start, end = 0, size - 1
            if span is not None:
                match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", span)
                if not match or not any(match.groups()):
                    return self.unsatisfied_range(size)
                start = int(match[1]) if match[1] else max(0, size - int(match[2]))
                if match[1] and match[2]:
                    end = min(end, int(match[2]))
                if start > end:
                    return self.unsatisfied_range(size)
            self.send_response(206 if span is not None else 200)
            self.send_header("Content-Type", media_type)
            self.send_header("Accept-Ranges", "bytes")
            if span is not None:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            remaining = end - start + 1
            self.send_header("Content-Length", str(remaining))
            self.end_headers()
            try:
                stream.seek(start)
                while remaining:
                    block = stream.read(min(remaining, 262144))
                    if not block:
                        break
                    self.wfile.write(block)
                    remaining -= len(block)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def unsatisfied_range(self, size):
        self.send_response(416)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Local workspace with review media")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="Run the private review room")
    serve.add_argument("--port", type=int, default=8770)
    register = commands.add_parser("ingest", help="Register or explicitly replace one cut")
    register.add_argument("manifest", type=Path)
    register.add_argument("--replace-sha256", help="Current cut hash for an explicit revision replacement")
    args = parser.parse_args()
    manifest = args.manifest.resolve() if args.command == "ingest" else None
    try:
        os.chdir(args.workspace.resolve(strict=True))
        if args.command == "ingest":
            if args.replace_sha256 is not None:
                require(SHA256.fullmatch(args.replace_sha256), "--replace-sha256 requires a lowercase SHA-256")
            result = ingest(manifest, args.replace_sha256)
            print(result)
            return
        home = review_directory()
        require((home / "catalog.json").is_file(), "Register a cut with ingest before serving Studio")
        with ThreadingHTTPServer(("127.0.0.1", args.port), StudioHandler) as server:
            from thumbnail_jobs import start_worker

            stop = Event()
            start_worker(stop)
            print(f"http://127.0.0.1:{server.server_port}/human", flush=True)
            try:
                server.serve_forever()
            finally:
                stop.set()
    except KeyboardInterrupt:
        return
    except (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error) as error:
        parser.exit(2, f"studio: {error}\n")


if __name__ == "__main__":
    main()
