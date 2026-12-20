"""Import review-agent findings tied to a specific local Studio export."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import sqlite3

STATUSES = {s.lower(): s for s in (
    "Verified", "Processing", "Needs human attention", "Blocked", "Human override", "Superseded", "Deferred",
)}
ACTIONABLE = {"Needs human attention", "Blocked", "Human override", "Deferred"}
ISSUE_PREFIX = "agent:"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def cut_identity(cut):
    return cut["id"], cut["revision"], cut["sha256"].lower()


def normalize(payload, cut):
    if (payload["cut_id"], payload["revision"], payload["sha256"].lower()) != cut_identity(cut):
        raise ValueError("Cut ID, revision or SHA-256 differs from the catalog")
    if not re.fullmatch("[0-9a-f]{64}", cut["sha256"].lower()):
        raise ValueError("Invalid cut SHA-256")
    duration = seconds(cut["duration"])
    timed = payload["issues"]
    untimed = payload.get("untimed_issues", [])
    if not isinstance(timed, list) or not isinstance(untimed, list):
        raise ValueError("Issues and untimed issues must be arrays")
    issues = []
    seen = set()
    rows = [(raw, True) for raw in timed] + [(raw, False) for raw in untimed]
    for raw, has_timing in rows:
        issue = {key: raw[key] for key in ("id", "topic", "text", "persona", "evidence", "correction")}
        evidence = issue["evidence"]
        if isinstance(evidence, list) and all(isinstance(value, str) for value in evidence):
            issue["evidence"] = "\n".join(evidence)
        if any(not isinstance(value, str) for value in issue.values()):
            raise ValueError("Issue metadata must use strings")
        if any(not issue[key].strip() for key in ("id", "topic", "text", "persona")):
            raise ValueError("ID, topic, text and persona are required")
        if issue["id"] in seen:
            raise ValueError("Duplicate issue ID")
        seen.add(issue["id"])
        start, end = raw["time"], raw["end"]
        if start is not None or end is not None:
            start, end = seconds(start), seconds(end)
            if has_timing and (start >= duration or not start <= end <= duration):
                raise ValueError(f"Invalid edit range for {issue['id']}")
            if not has_timing:
                issue["text"] += f" (Reported edit range {start}–{end} s.)"
                start = end = None
        status = STATUSES.get(raw["status"].strip().lower())
        if status is None:
            raise ValueError(f"Unknown queue status for {issue['id']}")
        issue.update(time=start, end=end, status=status)
        for key in ("source_time", "source_end"):
            if raw.get(key) is not None:
                issue[key] = seconds(raw[key])
        if "source_end" in issue and issue["source_end"] < issue.get("source_time", math.inf):
            raise ValueError(f"Invalid source range for {issue['id']}")
        if raw.get("source"):
            if not isinstance(raw["source"], str):
                raise ValueError("Source label must be a string")
            issue["source"] = raw["source"]
        issues.append(issue)
    return sorted(issues, key=lambda row: (row["time"] if row["time"] is not None else math.inf, row["id"]))


def seconds(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected finite, nonnegative elapsed seconds")
    return value


def import_cues(path, cut, payload):
    issues = normalize(payload, cut)
    identity = cut_identity(cut)
    video = Path(cut["video"])
    if digest(video) != identity[2]:
        raise ValueError("Video SHA-256 differs from the catalog")
    body = json.dumps(issues, ensure_ascii=False, sort_keys=True)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY, cut_id TEXT NOT NULL, revision TEXT NOT NULL,
            sha256 TEXT NOT NULL, created TEXT NOT NULL, issues TEXT NOT NULL
        )""")
        db.execute("BEGIN IMMEDIATE")
        latest = db.execute(
            "SELECT revision, sha256, issues FROM imports WHERE cut_id=? ORDER BY id DESC LIMIT 1",
            (identity[0],),
        ).fetchone()
        if latest == (*identity[1:], body):
            return False
        db.execute("INSERT INTO imports (cut_id,revision,sha256,created,issues) VALUES (?,?,?,?,?)",
                   (*identity, datetime.now(timezone.utc).isoformat(), body))
    return True


def read_queue(path, cut):
    if not path.exists():
        return {"current": [], "history": []}
    identity = cut_identity(cut)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT id,revision,sha256,created,issues FROM imports WHERE cut_id=? ORDER BY id DESC",
            (identity[0],),
        ).fetchall()
    current, history = [], []
    restored = False
    for number, revision, sha, created, body in rows:
        issues = json.loads(body)
        if not restored and (revision, sha) == identity[1:]:
            restored = True
            current = [dict(issue, actionable=issue["status"] in ACTIONABLE) for issue in issues]
            continue
        archived = [dict(issue, previous_status=issue["status"], status="Superseded") for issue in issues]
        history.append(dict(import_id=number, revision=revision, sha256=sha, imported_at=created, issues=archived))
    return {"current": current, "history": history}


def studio_queue(path, cut):
    """Adapt imported findings for Studio, leaving archived cues as reference only."""
    queue = read_queue(path, cut)
    for issue in queue["current"]:
        fingerprint = hashlib.sha256(json.dumps(issue, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        issue["findingId"] = issue["id"]
        issue["id"] = ISSUE_PREFIX + fingerprint
    return queue


def render_report(cut, queue, output):
    video = Path(cut["video"]).resolve()
    if digest(video) != cut_identity(cut)[2]:
        raise ValueError("Video SHA-256 differs from the catalog")
    try:
        from urllib.parse import quote
        video_url = quote(os.path.relpath(video, output.resolve().parent).replace(os.sep, "/"))
    except ValueError:
        video_url = video.as_uri()
    esc = html.escape

    def card(issue, jump=False):
        timed = issue["time"] is not None
        source = issue.get("source", "")
        if "source_time" in issue:
            source += f" {issue['source_time']:g} s"
            if "source_end" in issue:
                source += f"–{issue['source_end']:g} s"
        timestamp = f"Edit {issue['time']:g}–{issue['end']:g} s" if timed else "Whole cut"
        if jump and timed:
            lead = max(0, issue["time"] - 2)
            timestamp = f'<a href="{esc(video_url)}#t={lead:.9f}" data-seek="{lead:.9f}">{timestamp}</a>'
        status = issue["status"]
        if "previous_status" in issue:
            status += " · previously " + issue["previous_status"]
        return (f"<article><h3>{esc(issue['topic'])}</h3>"
                f"<p>{esc(status)} · {esc(issue['persona'])} · {timestamp}</p>"
                + (f"<p>Source {esc(source.strip())}</p>" if source else "")
                + f"<p>{esc(issue['text'])}</p><dl><dt>Evidence</dt><dd>{esc(issue['evidence'])}</dd>"
                f"<dt>Proposed fix</dt><dd>{esc(issue['correction'])}</dd></dl></article>")

    open_items = "".join(card(issue, True) for issue in queue["current"] if issue["actionable"])
    closed_items = "".join(card(issue, True) for issue in queue["current"] if not issue["actionable"])
    history = "".join(
        f"<section><h3>{esc(batch['revision'])} · {esc(batch['imported_at'])}</h3>"
        f"<p><code>{esc(batch['sha256'])}</code></p>"
        + ("".join(card(issue) for issue in batch["issues"]) or "<p>Empty queue.</p>") + "</section>"
        for batch in queue["history"]
    )
    output.write_text(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Studio agent queue</title>
<style>
body {{ max-width: 65rem; margin: 2rem auto; padding: 0 1rem; font: 1rem system-ui; }}
video {{ width: 100%; max-height: 50vh; background: #151515; }}
article {{ border-bottom: 1px solid #bbb; padding: .5rem 0; }}
dt {{ font-weight: bold; }} dd {{ margin: .15rem 0 .7rem; white-space: pre-wrap; }}
summary {{ cursor: pointer; margin: 1rem 0; }} code {{ overflow-wrap: anywhere; }}
</style>
<h1>{esc(cut.get('title', cut['id']))} · {esc(cut['revision'])}</h1>
<p>Agent review queue · Private playback</p>
<p><code>{esc(cut['sha256'])}</code></p>
<video controls preload="metadata" src="{esc(video_url)}"></video>
<h2>Needs review</h2>{open_items or '<p>No actionable agent cues for this cut.</p>'}
<details><summary>Other current statuses</summary>{closed_items or '<p>No other current cues.</p>'}</details>
<details><summary>Import history</summary>{history or '<p>No earlier imports.</p>'}</details>
<script>
const video = document.querySelector('video');
document.addEventListener('click', event => {{
  const link = event.target.closest('[data-seek]');
  if (!link || !video.readyState) return;
  event.preventDefault();
  video.pause();
  video.currentTime = Number(link.dataset.seek);
  video.scrollIntoView({{block:'center'}});
}});
</script>
</html>
""", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("import", "report"))
    parser.add_argument("input", help="Queue JSON for import, or catalog cut ID for report")
    parser.add_argument("--catalog", type=Path, default=Path("analysis/human-review/catalog.json"))
    parser.add_argument("--queue", type=Path, help="Override the private queue database path")
    parser.add_argument("--output", type=Path, help="Local HTML report path")
    args = parser.parse_args()
    try:
        queue = args.queue or args.catalog.with_name("agent-queue.sqlite")
        payload = read_json(Path(args.input)) if args.operation == "import" else None
        cut_id = payload["cut_id"] if payload is not None else args.input
        matches = [cut for cut in read_json(args.catalog) if cut["id"] == cut_id]
        if len(matches) != 1:
            raise ValueError("Expected exactly one matching cut in the catalog")
        cut = matches[0]
        if args.operation == "import":
            changed = import_cues(queue, cut, payload)
            print("Imported queue snapshot" if changed else "Queue snapshot already current")
        else:
            if not args.output:
                raise ValueError("Report requires --output")
            if args.output.suffix.lower() != ".html" or args.output.exists():
                raise ValueError("Report requires a new .html output path")
            render_report(cut, read_queue(queue, cut), args.output)
            print(args.output)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
