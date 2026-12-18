"""One loopback origin for every local case, cut and delivery video."""
import argparse
import hashlib
import mimetypes
import human_review
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from review import Archive, Review, ThreadingHTTPServer, UI, digest

HERE = Path(__file__).resolve().parent
VIDEO = {".mp4", ".mov", ".webm", ".m4v", ".mkv", ".avi", ".mxf"}


def token(path):
    return hashlib.sha256(path.as_posix().encode()).hexdigest()[:24]


def inside(path, root):
    return path.resolve().is_relative_to(root.resolve())


def databases():
    root = Path("analysis")
    return {token(p): p for p in root.glob("*/review/*/review.sqlite")
            if p.is_file() and inside(p, root)}


def movies():
    root = Path("deliverables")
    return {token(p): p for p in root.rglob("*") if p.suffix.lower() in VIDEO
            and p.is_file() and inside(p, root)}


def read_archive(db):
    # Discovery must never initialize an empty or damaged database.
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        if not conn.execute("SELECT 1 FROM state WHERE id=1").fetchone():
            raise ValueError("Missing archive state")
    return Archive(db.parents[2].name, db.parent.name)


def reports():
    paths = [*Path("work").glob("*/editorial-report.md"),
             *Path("analysis").glob("*/review/*/runs/*/reference/editorial-report.md")]
    return {token(p): p for p in paths if p.is_file() and inside(p, Path(p.parts[0]))}


@lru_cache(maxsize=512)
def delivery_hash(path, file_id, size, modified, changed):
    return digest(path)


def catalog():
    files = movies()
    rows, tracked = [], {}
    groups = {p.name for p in Path("deliverables").glob("*") if p.is_dir() and re.match(r"^\d{4}-\d+ - ", p.name)
              and ((p / "Long-form").is_dir() or (p / "Shorts").is_dir())}
    for key, db in sorted(databases().items(), key=lambda pair: str(pair[1])):
        case, cut = db.parents[2].name, db.parent.name
        groups.add(case)
        row = dict(case=case, title=cut, id=key, kind="archive", jobs=[], versions=[],
                   holds=0, pending=0, notes=0, fixes=0, status="Unavailable")
        rows.append(row)
        try:
            archive = read_archive(db)
            state = archive.state()
            versions = state["versions"]
            if (state["case"], state["cut"]) != (case, cut):
                raise ValueError("Archive identity mismatch")
            latest = versions[-1] if versions else {}
            assignments = latest.get("assignments", [])
            row.update(jobs=state["jobs"], holds=sum(x["status"] == "hold" for x in assignments),
                       pending=sum(x["status"] == "pending" for x in assignments),
                       notes=sum(not x["resolved"] for x in state["notes"]),
                       fixes=sum(bool(x.get("evidence")) for x in state["notes"]),
                       decode=latest.get("technical", {}).get("decode"),
                       versions=[dict(id=v["id"], label=v["label"], movie=v["movie"],
                                      available=(archive.objects / v["assets"][v["movie"]]).is_file())
                                 for v in versions])
            statuses = {j["status"] for j in row["jobs"]}
            row["status"] = ("Check job" if statuses & {"failed", "interrupted"} else
                             "Running" if "running" in statuses else
                             "Missing media" if any(not v["available"] for v in row["versions"]) else
                             "On hold" if row["holds"] else "In review" if versions else "Preparing")
            for v in versions:
                key = v["assets"][v["movie"]]
                if (archive.objects / key).is_file():
                    tracked.setdefault(Path(v["movie"]).resolve(), set()).add(key)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError, IndexError):
            row["status"] = "Unavailable"
    for key, path in sorted(files.items(), key=lambda pair: str(pair[1])):
        try:
            stat = path.stat()
            hashes = tracked.get(path.resolve())
            if hashes and delivery_hash(path, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns) in hashes:
                continue
        except FileNotFoundError:
            continue
        except PermissionError:
            rows.append(dict(case=path.parent.name, title=path.stem, path=str(path), id=key,
                             kind="file", status="Unavailable", size=0))
            continue
        rel = path.relative_to("deliverables")
        group = rel.parts[0] if len(rel.parts) > 1 else "Unfiled"
        case = next((c for c in sorted(groups) if re.match(r"^\d{4}-\d+ - ", c)
                     and group.endswith("-" + c.split(" - ")[0])), group)
        rows.append(dict(case=case, title=path.stem, path=rel.as_posix(), id=key,
                         kind="file", status="File only", size=stat.st_size))
    return dict(rows=rows, cases=sorted(groups | {r["case"] for r in rows}),
                reports=[dict(id=k, name=p.parent.parent.name if p.parent.name == "reference" else p.parent.name)
                         for k, p in reports().items()],
                files=len(files), archives=sum(r["kind"] == "archive" for r in rows))


class Hub(Review):
    @property
    def archive(self):
        return self.selected

    def route_cut(self):
        match = re.fullmatch(r"/cut/([a-f0-9]{24})(/.*)", self.path)
        if not match:
            return False
        db = databases().get(match[1])
        if not db:
            return False
        try:
            self.selected = read_archive(db)
        except (sqlite3.Error, OSError, ValueError):
            return False
        self.path = match[2]
        return True

    def do_POST(self):
        if self.allowed() and self.path in ("/human/notes", "/human/comment", "/human/suggestion", "/human/production-record", "/human/workflow", "/human/publishing"):
            return human_review.handle(self, post=True)
        if not self.allowed() or not self.route_cut():
            return self.send_error(403)
        return super().do_POST()

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path.partition("?")[0] in ("/human/publishing", "/human/production-record", "/human/workflow"):
            return human_review.handle(self)
        self.path = self.path.split("?")[0]
        if self.path.startswith("/human"):
            return human_review.handle(self)
        if self.path == "/catalog":
            return self.send_data(catalog())
        if self.path.startswith("/report/"):
            report = reports().get(self.path[8:])
            if not report:
                return self.send_error(404)
            return self.send_data(report.read_bytes(), "text/plain; charset=utf-8")
        if self.path in ("/motion/", "/motion/index.html", "/motion/app.js", "/motion/style.css"):
            file = HERE / "css-motion" / (self.path[8:] or "index.html")
            return self.send_data(file.read_bytes(), mimetypes.guess_type(file)[0])
        if self.path in ("/", "/hub.js", "/hub.css"):
            file = HERE / "hub-ui" / (self.path[1:] or "index.html")
            return self.send_data(file.read_bytes(), mimetypes.guess_type(file)[0])
        if self.path.startswith("/file/"):
            file = movies().get(self.path[6:])
            if not file:
                return self.send_error(404)
            return self.stream_movie(file, mimetypes.guess_type(file)[0] or "video/mp4")
        if self.route_cut():
            if self.path == "/":
                html = (UI / "index.html").read_text(encoding="utf8").replace(
                    '<span class="muted">Review room</span>',
                    '<a style="color:var(--accent)" href="/">All cases</a>')
                return self.send_data(html.encode(), "text/html; charset=utf-8")
            return super().do_GET()
        return self.send_error(404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Hub) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
