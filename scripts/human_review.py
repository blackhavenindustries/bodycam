"""Local, append-only human review records and a fixed allowlist of review assets."""
import csv
import hashlib
import io
import json
import math
import mimetypes
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from studio_queue import ISSUE_PREFIX, studio_queue

HOME = Path("analysis/human-review")
GEMINI_GALLERY = "gemini-gallery.json"
UI = Path(__file__).parent / "hub-ui"
FIELDS = ("video", "previous", "cover", "description", "captions")
TYPES = {".mp4", ".webm", ".mov", ".m4v", ".srt", ".vtt", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".md"}


def gallery_options(cut, media):
    """Bind the latest matching gallery to this exact export, never a previous edit."""
    match = re.fullmatch(r"([\w-]+)-(long-form|short-\d+)", cut["id"])
    if not match:
        return []
    case, key = match.groups()
    subdir = "long-form/gallery" if key == "long-form" else "shorts-gallery"
    paths = Path("analysis").glob(f"{case} - */review/take-e/*/{subdir}/gallery.json")
    for path in sorted(paths, key=lambda p: p.stat().st_mtime_ns, reverse=True):
        if not path.resolve().is_relative_to(Path("analysis").resolve()):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            movie = data["movies"][key]
            if movie["sha256"] != cut["sha256"] or movie["movie"] != Path(cut["video"]).name:
                continue
            options = []
            for row in data["options"]:
                if row["cut_id"] != key or row["revision"] != cut["revision"]:
                    continue
                image = (path.parent / row["preview_path"]).resolve()
                if (not image.is_relative_to(path.parent.resolve()) or not image.is_file()
                        or image.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}):
                    continue
                ident = row["option_id"]
                candidate = row.get("candidate", "")
                options.append(dict(id=ident, url=media(image), headline=row.get("headline", ""),
                                    camera=row.get("camera", ""), sourceTime=row.get("source_elapsed_time", ""),
                                    editTime=row.get("edit_elapsed_time", ""), candidate=candidate))
            return options
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            continue
    return []


@lru_cache(maxsize=2)
def load_catalog(path, stamp):
    cuts = json.loads(path.read_text(encoding="utf-8-sig"))
    assets = {}
    def media(name):
        p = Path(name).resolve()
        if not any(p.is_relative_to(Path(root).resolve()) for root in ("source", "deliverables", "analysis")):
            raise ValueError("Asset outside workspace")
        if p.suffix.lower() not in TYPES or not p.is_file():
            raise ValueError("Missing or unsupported asset: " + p.name)
        url = "/human/media/" + hashlib.sha256(str(p).encode()).hexdigest()
        assets[url] = p
        return url

    by_id = {}
    for cut in cuts:
        if cut["id"] in by_id:
            raise ValueError("Duplicate cut")
        by_id[cut["id"]] = cut
        cut["thumbnailOptions"] = gallery_options(cut, media)
        for key in FIELDS:
            if cut.get(key):
                cut[key] = media(cut[key])
        for span in cut["spans"]:
            if span.get("source"):
                span["source"] = media(span["source"])
    return by_id, assets


def catalog():
    path = (HOME / "catalog.json").resolve()
    cuts, assets = load_catalog(path, path.stat().st_mtime_ns)
    gallery_path = path.parent / GEMINI_GALLERY
    if not gallery_path.is_file():
        return cuts, assets
    if gallery_path.resolve() != gallery_path:
        raise ValueError("Gemini gallery index redirects outside its expected path")
    galleries = load_gemini_index(gallery_path, gallery_path.stat().st_mtime_ns)
    cuts, assets = cuts.copy(), assets.copy()
    for cut_id, cut in cuts.items():
        video = assets[cut["video"]]
        movie = video.relative_to(Path.cwd().resolve()).as_posix()
        entry = galleries.get(movie, {}).get(cut["sha256"])
        if not entry:
            continue
        options = list(cut["thumbnailOptions"])
        seen = {assets[option["url"]] for option in options}
        try:
            current = (str(video.stat().st_mtime_ns) == entry["videoStamp"]
                       and cut.get("videoStamp", entry["videoStamp"]) == entry["videoStamp"])
        except FileNotFoundError:
            current = False
        if current:
            for name, item in entry["images"].items():
                relative = Path(name)
                if (relative.is_absolute() or relative.drive or ".." in relative.parts
                        or not relative.parts or relative.parts[0] not in {"analysis", "deliverables"}
                        or relative.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}):
                    continue
                image = relative.absolute()
                try:
                    if (image in seen or image.resolve() != image or not image.is_file() or
                            str(image.stat().st_mtime_ns) != item["stamp"]):
                        continue
                except FileNotFoundError:
                    continue
                url = "/human/media/" + hashlib.sha256(
                    (str(image) + ":" + item["sha256"]).encode()).hexdigest()
                assets[url] = image
                seen.add(image)
                options.append(dict(id="gemini-" + url.rsplit("/", 1)[1],
                                    url=url, headline="Gemini artwork", origin="gemini",
                                    extension=image.suffix.lower()))
        cuts[cut_id] = dict(cut, thumbnailOptions=options)
    return cuts, assets


@lru_cache(maxsize=2)
def load_gemini_index(path, stamp):
    return json.loads(path.read_text(encoding="utf-8"))


def with_agent_queues(cuts):
    queue_path = HOME / "agent-queue.sqlite"
    if not queue_path.exists():
        return cuts
    return {
        key: dict(cut, agentQueue=studio_queue(queue_path, cut))
        for key, cut in cuts.items()
    }


def connect():
    db = sqlite3.connect(HOME / "feedback.sqlite", timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
    return db


def records(cuts, history=False):
    with closing(connect()) as db:
        rows = []
        for key, data in db.execute("SELECT id,data FROM feedback ORDER BY id"):
            item = json.loads(data)
            if item.get("action") == "fix" and item.get("issue") not in (None, "__cut__"):
                marker = re.match(r"\[studio-issue-v1:(escalate|reopen)\] ?", item.get("text", ""))
                if marker:
                    item.update(action=marker[1], text=item["text"][marker.end():])
            cut = cuts.get(item["cut"])
            if history or cut and (cut["sha256"], cut["revision"]) == (item["sha256"], item["revision"]):
                rows.append(dict(item, id=key))
        return rows


def review_history(cuts):
    """Return prior feedback with safe jump targets, never prior approval state."""
    result = []
    for row in records(cuts, history=True):
        cut = cuts.get(row["cut"])
        if not cut:
            continue
        target = label = response = None
        current = (row["revision"], row["sha256"]) == (cut["revision"], cut["sha256"])
        if str(row.get("issue")).startswith(ISSUE_PREFIX):
            finding = next((x for x in cut.get("agentQueue", {}).get("current", [])
                            if x["id"] == row["issue"]), None)
            if current and finding and finding["time"] is not None:
                target, label = finding["time"], "Current agent finding"
            result.append(dict(row, currentTime=target, mapping=label, response=None))
            continue
        if current and not row.get("context"):
            target, label = row.get("time"), "Current cut"
        elif not current:
            topic = re.compile(r"^" + re.escape(row["revision"]) + r"\s+note\s+#?" + str(row["id"]) + r"\b", re.I)
            matches = [i for i in cut["issues"] if topic.search(i.get("topic", ""))]
            if len(matches) == 1:
                entry = matches[0]
                target, label = entry.get("time"), "Edit review point"
                response = entry.get("text", "").removeprefix(row.get("text", "")).strip()
        if target is None and row.get("sourceTime") is not None and row.get("camera"):
            times = []
            for span in cut["spans"]:
                if not span.get("source") or span["camera"] != row["camera"]:
                    continue
                speed = span.get("speed", 1)
                if not isinstance(speed, (float, int)) or speed <= 0:
                    continue
                t = span["start"] + (row["sourceTime"] - span["offset"]) / speed
                if span["start"] <= t < span["end"]:
                    times.append(t)
            if len(times) == 1:
                target, label = times[0], "Same source frame"
        if target is None or not 0 <= target < cut["duration"]:
            target = label = None
        result.append(dict(row, currentTime=target, mapping=label, response=response))
    return result


def check_revision(cut, assets):
    if "videoStamp" in cut and str(assets[cut["video"]].stat().st_mtime_ns) != cut["videoStamp"]:
        raise ValueError("Video changed since verification. Rebuild the review catalog.")


def save(cuts, body):
    cut = cuts[body["cut"]]
    check_revision(cut, catalog()[1])
    if body["sha256"] != cut["sha256"] or body.get("revision", cut["revision"]) != cut["revision"]:
        raise ValueError("Revision changed. Reload before saving.")
    t = body["time"]
    if t is not None and (type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= cut["duration"] + .1):
        raise ValueError("Invalid edit time")
    issue = body.get("issue")
    action = body["action"]
    text = body.get("text", "").strip()
    issue_action = action in ("escalate", "reopen")
    if action not in ("approve", "fix", "skip", "flag", "resolve", "escalate", "reopen") or len(text) > 10000:
        raise ValueError("Invalid action or note length")
    if action == "flag" and not text:
        raise ValueError("Enter a note")
    if issue == "__cut__" and cut.get("withheld") and action == "approve":
        raise ValueError("This cut is withheld from standalone use.")
    if issue_action and (type(issue) not in (int, str) or issue in ("", "__cut__")):
        raise ValueError("Select a review item")
    entry = next((x for x in cut["issues"] if str(x["id"]) == str(issue)), None)
    if isinstance(issue, str) and issue.startswith(ISSUE_PREFIX):
        entry = next((x for x in cut.get("agentQueue", {}).get("current", []) if x["id"] == issue), None)
        if entry is None:
            raise ValueError("Agent finding changed. Reload before saving.")
        if body.get("revision") != cut["revision"] or t != entry["time"]:
            raise ValueError("Agent finding requires the exact revision and edit time")
    if issue not in (None, "__cut__") and not entry:
        if not str(issue).startswith("note:"):
            raise ValueError("Unknown review item")
        note = next((r for r in records(cuts) if r["cut"] == cut["id"] and issue == f"note:{r['id']}"), None)
        if not note or issue_action and (
            note["action"] != "flag" or note.get("issue")
            or re.match(r"^\[thumbnail-choice:v[123]\] ", note["text"])
        ):
            raise ValueError("Unknown review item")
    span = next((s for s in cut["spans"] if t is not None and s["start"] <= t < s["end"] and s.get("source")), None)
    detached = body.get("contextTime")
    if detached is not None:
        if not span or action != "flag" or type(detached) not in (float, int) or not math.isfinite(detached) or detached < 0:
            raise ValueError("Invalid source context")
    row = dict(context=detached is not None, cut=cut["id"], project=cut["project"], title=cut["title"], revision=cut["revision"],
               sha256=cut["sha256"], issue=issue, topic=entry["topic"] if entry else "",
               time=t, camera=span["camera"] if span else "",
               sourceTime=detached if detached is not None else round(span["offset"] + (t - span["start"]) * span.get("speed", 1), 4) if span else None,
               action=action, text=text, created=datetime.now(timezone.utc).isoformat())
    with closing(connect()) as db, db:
        key = db.execute("INSERT INTO feedback(data) VALUES (?)", (json.dumps(row),)).lastrowid
    return dict(row, id=key)


def export(cuts):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    fields = "id created project cut title revision sha256 issue topic time camera sourceTime context action text".split()
    writer.writerow(fields)
    for row in records(cuts, history=True):
        def safe(v):
            return "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
        writer.writerow([safe(row.get(key)) for key in fields])
    return buf.getvalue().encode("utf-8-sig")


def handle(h, post=False):
    try:
        if post:
            if h.path != "/human/notes" or h.headers.get_content_type() != "application/json":
                return h.send_error(403)
            size = int(h.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                raise ValueError("Invalid request size")
            return h.send_data(save(with_agent_queues(catalog()[0]), json.loads(h.rfile.read(size))))
        if h.path in ("/human", "/human/", "/human.css", "/human.js"):
            file = UI / ("human.html" if h.path.rstrip("/") == "/human" else h.path[1:])
            return h.send_data(file.read_bytes(), {".html":"text/html", ".js":"text/javascript",
                                ".css":"text/css"}[file.suffix] + "; charset=utf-8")
        cuts, assets = catalog()
        if h.path == "/human/catalog":
            return h.send_data(list(with_agent_queues(cuts).values()))
        if h.path == "/human/notes":
            return h.send_data(records(cuts))
        if h.path == "/human/history":
            return h.send_data(review_history(with_agent_queues(cuts)))
        if h.path == "/human/feedback.csv":
            return h.send_data(export(cuts), "text/csv; charset=utf-8")
        if h.path in assets:
            for cut in cuts.values():
                if cut["video"] == h.path:
                    check_revision(cut, assets)
            file = assets[h.path]
            if file.suffix.lower() in (".srt", ".txt", ".md", ".vtt"):
                return h.send_data(file.read_bytes(), "text/plain; charset=utf-8")
            return h.stream_movie(file, mimetypes.guess_type(file)[0] or "video/mp4")
        return h.send_error(404)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error) as e:
        return h.send_data({"error": str(e)}, status=400)
