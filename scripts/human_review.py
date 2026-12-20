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
from urllib.parse import parse_qs
from studio_publishing import publishing
from studio_queue import ISSUE_PREFIX, studio_queue

HOME = Path("analysis/human-review")
GEMINI_GALLERY = "gemini-gallery.json"
UI = Path(__file__).parent / "hub-ui"
FIELDS = ("video", "previous", "cover", "description", "captions")
TYPES = {".mp4", ".webm", ".mov", ".m4v", ".srt", ".vtt", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".md"}


def gallery_options(cut, media):
    """Prefer exact source frames and retain older images for private reference."""
    match = re.fullmatch(r"([\w-]+)-(long-form|short-\d+)", cut["id"])
    if not match:
        return []
    case, key = match.groups()
    subdir = "long-form/gallery" if key == "long-form" else "shorts-gallery"
    paths = Path("analysis").glob(f"{case} - */review/take-e/*/{subdir}/gallery.json")
    current_revision = re.fullmatch(r"(.*?)(\d+(?:\.\d+)*)", cut["revision"])
    fallback = []
    fallback_order = ()
    for path in sorted(paths, key=lambda p: p.stat().st_mtime_ns, reverse=True):
        if not path.resolve().is_relative_to(Path("analysis").resolve()):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            movie = data["movies"][key]
            matches_movie = movie["sha256"] == cut["sha256"] and movie["movie"] == Path(cut["video"]).name
            options = []
            rows = [row for row in data["options"] if row["cut_id"] == key]
            consistent_revision = len({row["revision"] for row in rows}) == 1
            previous = {}
            previous_revisions = {}
            seen = set()
            for row in rows:
                if row.get("boundHash", movie["sha256"]) != movie["sha256"]:
                    continue
                revision = row["revision"]
                exact = matches_movie and revision == cut["revision"]
                if not exact:
                    old = re.fullmatch(r"(.*?)(\d+(?:\.\d+)*)", revision)
                    if not consistent_revision or not old or not current_revision or old[1] != current_revision[1]:
                        continue
                    order = tuple(map(int, old[2].split(".")))
                    if order >= tuple(map(int, current_revision[2].split("."))) or order <= fallback_order:
                        continue
                image = (path.parent / row["preview_path"]).resolve()
                if (not image.is_relative_to(path.parent.resolve()) or not image.is_file()
                        or image.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}):
                    continue
                ident = row["option_id"]
                if not exact:
                    old_id = "prior-" + revision.replace(".", "-") + "-" + ident
                    group = previous.setdefault(order, {})
                    group.setdefault(old_id, (image, row))
                    previous_revisions[order] = revision
                    continue
                if ident in seen:
                    continue
                seen.add(ident)
                candidate = ""
                if cut["id"] == "2024-43826-long-form" and cut["revision"] == "E11":
                    candidate = {"long-form-01":"A", "long-form-08":"B", "long-form-12":"C"}.get(ident, "")
                options.append(dict(id=ident, url=media(image), headline=row.get("headline", ""),
                                    camera=row.get("camera", ""), sourceTime=row.get("source_elapsed_time", ""),
                                    editTime=row.get("edit_elapsed_time", ""), candidate=candidate))
            if options:
                return options
            if previous:
                fallback_order = max(previous)
                fallback = [
                    (ident, image, row.get("headline", ""), previous_revisions[fallback_order])
                    for ident, (image, row) in previous[fallback_order].items()
                ]
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            continue
    return [dict(id=ident, url=media(image), headline=headline, priorRevision=revision)
            for ident, image, headline, revision in fallback]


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


def index_stamp(path):
    # Atomic replacements can share a timestamp on Windows.
    info = path.stat()
    return info.st_ino, info.st_size, info.st_mtime_ns


def catalog():
    path = (HOME / "catalog.json").resolve()
    cuts, assets = load_catalog(path, index_stamp(path))
    gallery_path = path.parent / GEMINI_GALLERY
    if not gallery_path.is_file():
        return cuts, assets
    if gallery_path.resolve() != gallery_path:
        raise ValueError("Gemini gallery index redirects outside its expected path")
    galleries = load_gemini_index(gallery_path, index_stamp(gallery_path))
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
    approvals = ({row["cut"]: row for row in records(cuts) if row.get("issue") == "__cut__"}
                 if (HOME / "feedback.sqlite").exists() else {})
    result = {}
    for key, cut in cuts.items():
        queue = studio_queue(queue_path, cut)
        note = approvals.get(key, {})
        binding = cut.get("playbackBinding") or {}
        token = binding.get("token")
        if (token and note.get("action") == "approve" and
                re.match(r"^\[studio-playback-v1 override " + re.escape(token) + r"\](?: |$)", note.get("text", "")) and
                not cut.get("withheld") and binding.get("revision") == cut["revision"] and
                binding.get("sha256") == cut["sha256"] and binding.get("gallery") ==
                sum(not option.get("priorRevision") for option in cut.get("thumbnailOptions", []))):
            queue["current"].append({"id": f"privacy-override:{note['id']}", "actionable": True,
                                     "findingId": "privacy-override", "time": 0, "end": cut["duration"],
                                     "status": "Needs human attention", "topic": "Privacy review under override",
                                     "text": "Review the full export and its bound artwork after the privacy override.",
                                     "persona": "Privacy reviewer", "evidence": [], "correction": ""})
        result[key] = dict(cut, agentQueue=queue)
    return result


def connect():
    db = sqlite3.connect(HOME / "feedback.sqlite", timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
    return db


def records(cuts, history=False, connection=None):
    if connection is None:
        with closing(connect()) as db:
            return records(cuts, history, db)
    rows = []
    for key, data in connection.execute("SELECT id,data FROM feedback ORDER BY id"):
        item = json.loads(data)
        if item.get("action") == "fix" and item.get("issue") not in (None, "__cut__"):
            marker = re.match(r"\[studio-issue-v1:(escalate|reopen)\] ?", item.get("text", ""))
            if marker:
                item.update(action=marker[1], text=item["text"][marker.end():])
        cut = cuts.get(item["cut"])
        if history or cut and (cut["sha256"], cut["revision"]) == (item["sha256"], item["revision"]):
            rows.append(dict(item, id=key))
    return rows


def flag_ids(rows, cut):
    return {
        f"note:{row['id']}" for row in rows
        if row["cut"] == cut["id"] and is_flag(row)
    }


def is_flag(row):
    return row["action"] == "flag" and not row.get("issue") and not is_thumbnail_note(row)


def is_thumbnail_note(row):
    return re.match(r"^\[thumbnail-choice:v[123]\] ", row.get("originalText", row["text"])) is not None


def is_suggestion(row):
    return (row.get("issue") != "__cut__" and type(row.get("time")) in (float, int)
            and math.isfinite(row["time"]) and bool(row.get("originalText", row["text"]).strip())
            and not is_thumbnail_note(row))


def current_issue_ids(cut):
    return {str(item["id"]) for item in cut["issues"] + cut.get("agentQueue", {}).get("current", [])}


def ai_resolutions(cuts, history, field="reason"):
    path = HOME / "ai-resolutions.json"
    try:
        entries = json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, ValueError):
        return {}
    result = {}
    if not isinstance(entries, list):
        return result
    seen = set()
    for entry in reversed(entries):
        if not isinstance(entry, dict) or not isinstance(entry.get("cut"), str):
            continue
        cut = cuts.get(entry["cut"])
        if not cut or (entry.get("revision"), entry.get("sha256")) != (cut["revision"], cut["sha256"]):
            continue
        issue, reason = entry.get("issue"), entry.get(field)
        if type(issue) not in (int, str):
            continue
        binding = (cut["id"], str(issue))
        if binding in seen:
            continue
        seen.add(binding)
        if field == "correctionTime":
            if type(reason) not in (int, float) or not 0 <= reason < cut["duration"]:
                continue
        elif not isinstance(reason, str) or not 0 < len(reason.strip()) <= 10000:
            continue
        else:
            reason = reason.strip()
        issue = str(issue)
        if issue in current_issue_ids(cut) or issue in flag_ids(history, cut):
            result.setdefault(cut["id"], {})[issue] = reason
    return result


def connect_comments():
    db = connect()
    db.execute("""CREATE TABLE IF NOT EXISTS comment_edits (
        id INTEGER PRIMARY KEY, cut TEXT NOT NULL, revision TEXT NOT NULL,
        sha256 TEXT NOT NULL, issue TEXT NOT NULL, text TEXT NOT NULL, created TEXT NOT NULL
    )""")
    return db


def comment_edits(connection=None):
    if connection is None:
        with closing(connect_comments()) as db:
            return comment_edits(db)
    return {(key, revision, sha256, issue): text for key, revision, sha256, issue, text in connection.execute(
        "SELECT cut,revision,sha256,issue,text FROM comment_edits ORDER BY id"
    )}


def comment_catalog(cuts, assets):
    from thumbnail_jobs import generation_status

    history = records(cuts, history=True)
    resolutions = ai_resolutions(cuts, history)
    recommendations = ai_resolutions(cuts, history, field="suggestion")
    correction_times = ai_resolutions(cuts, history, field="correctionTime")
    verification = ai_resolutions(cuts, history, field="verification")
    edits = comment_edits()
    result = []
    for key, cut in cuts.items():
        current_notes = (row for row in history
                         if (row["revision"], row["sha256"]) == (cut["revision"], cut["sha256"]))
        valid_issues = current_issue_ids(cut) | flag_ids(current_notes, cut)
        try:
            check_revision(cut, assets)
        except ValueError:
            result.append(dict(cut, commentEdits={}, aiResolutions={}, aiRecommendations={},
                               thumbnailGeneration={"status": "blocked", "detail": "Video changed."}))
            continue
        binding = (key, cut["revision"], cut["sha256"])
        result.append(dict(cut, commentEdits={issue: edits[binding + (issue,)] for issue in valid_issues
                                             if binding + (issue,) in edits},
                           aiResolutions=resolutions.get(key, {}),
                           aiRecommendations=recommendations.get(key, {}),
                           aiCorrectionTimes=correction_times.get(key, {}),
                           aiVerification=verification.get(key, {}),
                           thumbnailGeneration=generation_status(cut)))
    return result


def save_comment(cuts, assets, body):
    cut = cuts[body["cut"]]
    check_revision(cut, assets)
    if (body.get("revision"), body.get("sha256")) != (cut["revision"], cut["sha256"]):
        raise ValueError("Revision changed. Reload before saving.")
    issue, text = body.get("issue"), body.get("text")
    if type(issue) not in (int, str) or issue in ("", "__cut__") or not isinstance(text, str):
        raise ValueError("Invalid review item or comment")
    text = text.strip()
    if len(text) > 10000:
        raise ValueError("Comment is too long")
    issue = str(issue)
    if issue not in current_issue_ids(cut) and issue not in flag_ids(records(cuts), cut):
        raise ValueError("Unknown review item")
    with closing(connect_comments()) as db, db:
        db.execute("INSERT INTO comment_edits(cut,revision,sha256,issue,text,created) VALUES (?,?,?,?,?,?)",
                   (cut["id"], cut["revision"], cut["sha256"], issue, text, datetime.now(timezone.utc).isoformat()))
    return {"text": text}


def review_history(cuts, connection=None):
    """Return prior feedback with safe jump targets, never prior approval state."""
    result = []
    edits = comment_edits(connection)
    history = records(cuts, history=True, connection=connection)
    resolutions = ai_resolutions(cuts, history)
    links, states = {}, {}
    for row in history:
        cut = cuts.get(row["cut"])
        if not cut or (row["revision"], row["sha256"]) != (cut["revision"], cut["sha256"]):
            continue
        if row.get("suggestionFrom"):
            links[row["suggestionFrom"]] = row
        if row.get("issue") is not None:
            states[(row["cut"], str(row["issue"]))] = row["action"]
    for row in history:
        cut = cuts.get(row["cut"])
        if not cut:
            continue
        target = label = response = None
        current = (row["revision"], row["sha256"]) == (cut["revision"], cut["sha256"])
        agent_finding = str(row.get("issue")).startswith(ISSUE_PREFIX)
        if current and agent_finding:
            finding = next((x for x in cut.get("agentQueue", {}).get("current", [])
                            if x["id"] == row["issue"]), None)
            if finding and finding["time"] is not None:
                target, label = finding["time"], "Current agent finding"
        elif current and not row.get("context"):
            target, label = row.get("time"), "Current cut"
        elif not current:
            topic = re.compile(r"^" + re.escape(row["revision"]) + r"\s+note\s+#?" + str(row["id"]) + r"\b", re.I)
            matches = [i for i in cut["issues"] if topic.search(i.get("topic", ""))]
            if len(matches) == 1:
                entry = matches[0]
                target, label = entry.get("time"), "Edit review point"
                response = entry.get("text", "").removeprefix(row.get("text", "")).strip()
        if target is None and not (current and agent_finding) and row.get("sourceTime") is not None and row.get("camera"):
            times = []
            for span in cut["spans"]:
                if not span.get("source") or span["camera"] != row["camera"]:
                    continue
                if row.get("sourceAsset") and row["sourceAsset"] != span["source"]:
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
        binding = (row["cut"], row["revision"], row["sha256"], f"note:{row['id']}")
        if binding in edits:
            row = dict(row, originalText=row["text"], text=edits[binding])
        item = dict(row, currentTime=target, mapping=label, response=response)
        if is_suggestion(row):
            linked = links.get(row.get("suggestionFrom", row["id"]))
            note = linked or (row if current and is_flag(row) else None)
            issue = f"note:{(note or row)['id']}"
            state = states.get((row["cut"], issue))
            resolved = (state in ("approve", "skip", "resolve") or
                        (state not in ("fix", "reopen") and issue in resolutions.get(row["cut"], {})))
            text = edits.get((row["cut"], cut["revision"], cut["sha256"], issue), (note or row)["text"])
            item["suggestion"] = dict(text=text, status="resolved" if resolved else "open",
                                      noteId=note["id"] if note else None, canAct=note is not None or target is not None)
        result.append(item)
    return result


def check_revision(cut, assets):
    if "videoStamp" in cut and str(assets[cut["video"]].stat().st_mtime_ns) != cut["videoStamp"]:
        raise ValueError("Video changed since verification. Rebuild the review catalog.")


def save_suggestion(cuts, assets, body):
    cut = cuts[body["cut"]]
    check_revision(cut, assets)
    if (body.get("revision"), body.get("sha256")) != (cut["revision"], cut["sha256"]):
        raise ValueError("Revision changed. Reload before saving.")
    note_id, action, text = body.get("id"), body.get("action"), body.get("text")
    if type(note_id) is not int or action not in ("edit", "resolve", "reopen"):
        raise ValueError("Invalid suggestion or action")
    if action == "edit":
        if not isinstance(text, str) or not 0 < len(text.strip()) <= 10000:
            raise ValueError("Enter a suggestion of up to 10000 characters")
        text = text.strip()
    with closing(connect_comments()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = next((row for row in review_history({cut["id"]: cut}, db) if row["id"] == note_id), None)
        if not row or "suggestion" not in row:
            raise ValueError("Unknown suggestion")
        suggestion = row["suggestion"]
        if not suggestion["canAct"]:
            raise ValueError("This suggestion has no verified time on the current cut")
        current_id = suggestion["noteId"]
        now = datetime.now(timezone.utc).isoformat()
        if current_id is None:
            seed_text = suggestion["text"] or row.get("originalText", row["text"])
            flag = feedback_row(cut, row["currentTime"], None, None, "flag", seed_text, None)
            flag.update(suggestionFrom=row.get("suggestionFrom", note_id), suggestionSource=note_id)
            current_id = db.execute("INSERT INTO feedback(data) VALUES (?)", (json.dumps(flag),)).lastrowid
        else:
            flag = None
        issue = f"note:{current_id}"
        if action == "edit" and text != suggestion["text"]:
            db.execute("INSERT INTO comment_edits(cut,revision,sha256,issue,text,created) VALUES (?,?,?,?,?,?)",
                       (cut["id"], cut["revision"], cut["sha256"], issue, text, now))
        desired_status = {"edit": suggestion["status"], "resolve": "resolved", "reopen": "open"}[action]
        stored_status = "open" if flag else suggestion["status"]
        if desired_status != stored_status or flag and action == "reopen" and suggestion["status"] == "resolved":
            target = flag["time"] if flag else row["currentTime"]
            if flag is None and current_id != note_id:
                target = json.loads(db.execute("SELECT data FROM feedback WHERE id = ?", (current_id,)).fetchone()[0])["time"]
            update = feedback_row(cut, target, issue, None, "resolve" if desired_status == "resolved" else "reopen", "", None)
            db.execute("INSERT INTO feedback(data) VALUES (?)", (json.dumps(update),))
    return dict(text=text if action == "edit" else suggestion["text"], status=desired_status,
                noteId=current_id, canAct=True)


def feedback_row(cut, t, issue, entry, action, text, detached):
    span = next((s for s in cut["spans"] if t is not None and s["start"] <= t < s["end"] and s.get("source")), None)
    if detached is not None:
        if not span or action != "flag" or type(detached) not in (float, int) or not math.isfinite(detached) or detached < 0:
            raise ValueError("Invalid source context")
    return dict(context=detached is not None, cut=cut["id"], project=cut["project"], title=cut["title"], revision=cut["revision"],
                sha256=cut["sha256"], issue=issue, topic=entry["topic"] if entry else "",
                time=t, camera=span["camera"] if span else "", sourceAsset=span["source"] if span else None,
                sourceTime=detached if detached is not None else round(span["offset"] + (t - span["start"]) * span.get("speed", 1), 4) if span else None,
                action=action, text=text, created=datetime.now(timezone.utc).isoformat())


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
    if action == "flag" and not issue and text.startswith("[thumbnail-choice:v3] "):
        prefix = f"[thumbnail-choice:v3] {cut['id']} {cut['revision']} "
        if not text.startswith(prefix):
            raise ValueError("Thumbnail selection belongs to a different cut or revision.")
        selection = text[len(prefix):]
        if selection != "-":
            ids = selection.split("|")
            valid = {option["id"] for option in cut["thumbnailOptions"] if not option.get("priorRevision")}
            limit = 3 if cut["id"].endswith("-long-form") else 1
            if len(ids) > limit or len(set(ids)) != len(ids) or not set(ids) <= valid:
                raise ValueError("Choose distinct thumbnails from this cut's current gallery.")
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
        if not note and action in ("fix", "reopen") and body.get("revision") == cut["revision"]:
            history = records(cuts, history=True)
            if issue in ai_resolutions({cut["id"]: cut}, history).get(cut["id"], {}):
                note = next((r for r in history if r["cut"] == cut["id"] and issue == f"note:{r['id']}"), None)
        if not note or issue_action and (
            note["action"] != "flag" or note.get("issue")
            or re.match(r"^\[thumbnail-choice:v[123]\] ", note["text"])
        ):
            raise ValueError("Unknown review item")
    row = feedback_row(cut, t, issue, entry, action, text, body.get("contextTime"))
    if issue == "__cut__":
        from thumbnail_jobs import enqueue, playback_confirmed
        from thumbnails import is_case_export

        with closing(sqlite3.connect(HOME / "catalog-write.sqlite", timeout=5)) as lock, lock:
            lock.execute("BEGIN EXCLUSIVE")
            current, assets = catalog()
            fresh = current[cut["id"]]
            if (fresh["revision"], fresh["sha256"], fresh["video"]) != (cut["revision"], cut["sha256"], cut["video"]):
                raise ValueError("Revision changed. Reload before saving.")
            check_revision(fresh, assets)
            if action == "approve" and fresh.get("withheld"):
                raise ValueError("This cut is withheld from standalone use.")
            video = assets[fresh["video"]]
            thumbnail_approval = action == "approve" and not fresh.get("deferred") and is_case_export(video)
            if thumbnail_approval and (body.get("revision") != fresh["revision"] or not playback_confirmed(text)):
                raise ValueError("Confirm Studio playback for this exact revision before approving.")
            with closing(connect()) as db, db:
                key = db.execute("INSERT INTO feedback(data) VALUES (?)", (json.dumps(row),)).lastrowid
                if thumbnail_approval:
                    enqueue(db, fresh, video, key)
        return dict(row, id=key)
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
        if h.path.partition("?")[0] == "/human/workflow":
            import workflow_tracker
            return workflow_tracker.handle(h, post)
        if h.path.partition("?")[0] == "/human/production-record":
            import studio_production_record
            return studio_production_record.handle(h, post)
        if not post and h.path in ("/human/production-record.css", "/human/production-record.js",
                                    "/human/production-learning.js", "/human/workflow.js", "/human/workflow.css",
                                    "/human/publishing-review.js", "/human/publishing-review.css"):
            file = UI / h.path.rsplit("/", 1)[1]
            mime = "text/css" if file.suffix == ".css" else "text/javascript"
            return h.send_data(file.read_bytes(), mime + "; charset=utf-8")
        if post:
            if h.path not in ("/human/notes", "/human/comment", "/human/suggestion", "/human/publishing") or h.headers.get_content_type() != "application/json":
                return h.send_error(403)
            size = int(h.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                raise ValueError("Invalid request size")
            cuts, assets = catalog()
            body = json.loads(h.rfile.read(size))
            if h.path == "/human/publishing":
                cut = cuts[body.get("cut")]
                check_revision(cut, assets)
                return h.send_data(publishing(HOME, cut, assets, body))
            cuts = with_agent_queues(cuts)
            if h.path == "/human/comment":
                return h.send_data(save_comment(cuts, assets, body))
            if h.path == "/human/suggestion":
                return h.send_data(save_suggestion(cuts, assets, body))
            return h.send_data(save(cuts, body))
        if h.path in ("/human", "/human/", "/human.css", "/human.js"):
            file = UI / ("human.html" if h.path.rstrip("/") == "/human" else h.path[1:])
            return h.send_data(file.read_bytes(), {".html":"text/html", ".js":"text/javascript",
                                ".css":"text/css"}[file.suffix] + "; charset=utf-8")
        route, _, query = h.path.partition("?")
        if route == "/human/performance":
            from performance_review import reviews
            manifest = HOME / "performance-review.json"
            if not manifest.is_file():
                return h.send_data({})
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            return h.send_data(reviews(data, datetime.now(timezone.utc)))
        cuts, assets = catalog()
        if route == "/human/publishing":
            keys = parse_qs(query).get("cut", [])
            if len(keys) != 1 or keys[0] not in cuts:
                raise ValueError("Select a valid cut for publishing")
            cut = cuts[keys[0]]
            check_revision(cut, assets)
            return h.send_data(publishing(HOME, cut, assets))
        if h.path == "/human/catalog":
            return h.send_data(comment_catalog(with_agent_queues(cuts), assets))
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
