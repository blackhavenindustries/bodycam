"""Check the independent coordinator report before Studio tracker handoff."""
import argparse
import csv
import hashlib
import json
from contextlib import closing
from datetime import date
from pathlib import Path

import workflow_tracker as tracker
from style_cards import fields, requirements, identity


def validate(db, cut, report):
    history = tracker.events(db, cut)
    assignment, watch, listening = (history.get(n, [{}])[0] for n in (1, 3, 21))
    if any(event.get("state") != "verified" for event in (assignment, watch, listening)):
        raise ValueError("Complete tracker assignment #1, cold watch #3 and listening #21 first")
    if min(watch["id"], listening["id"]) < assignment["id"]:
        raise ValueError("Repeat reviews after the assignment change")
    reviewer = watch["actor"].strip().casefold()
    if reviewer == assignment["worker"].strip().casefold() or listening["actor"].casefold() != reviewer:
        raise ValueError("Use one independent coordinator for both playback checks")
    expected = {r["id"]: identity(cut, r) for r in requirements(cut)}
    reviewed = []
    with report.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != fields:
            raise ValueError("Use the generated worksheet columns")
        for row in reader:
            if len(row) != len(fields):
                raise ValueError("Malformed worksheet row")
            if row[1] != cut["id"]:
                continue
            if row[:8] != expected.pop(row[0], None):
                raise ValueError("Stale, duplicate or unexpected review card " + row[0])
            if row[8] not in ("Verified", "Decision", "N/A") or not all(x.strip() for x in row[9:]):
                raise ValueError("Resolve defects and complete evidence for " + row[0])
            if not row[7].startswith("Catalog issue ") and row[8] == "N/A":
                raise ValueError("Mandatory playback coverage cannot be skipped")
            actor, _, when = row[-1].rpartition(" | ")
            if actor.strip().casefold() != reviewer or date.fromisoformat(when) > date.today():
                raise ValueError("Use the playback reviewer and date as Name | YYYY-MM-DD")
            reviewed.append(row)
    if expected:
        raise ValueError("Missing cards " + ", ".join(expected))
    db.execute("""INSERT INTO style_reviews(scope,assignment,watch,listening,reviewer,evidence)
                  VALUES(?,?,?,?,?,?)""", (tracker.scope(cut, 2), assignment["id"], watch["id"],
                  listening["id"], reviewer, json.dumps(reviewed)))
    return [row[0] for row in reviewed if row[8] == "Decision"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cut")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    home = root / "analysis/human-review"
    try:
        catalog = json.loads((home / "catalog.json").read_text(encoding="utf-8-sig"))
        cut = next(c for c in catalog if c["id"] == args.cut)
        with (root / cut["video"]).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != cut["sha256"]:
                raise ValueError("Video changed since registration")
        with closing(tracker.connect(home)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            decisions = validate(db, cut, args.report)
    except (ValueError, OSError, StopIteration, csv.Error) as error:
        parser.error(str(error) or "Unknown Studio cut")
    print("Evidence recorded. Complete tracker #2 and #4. Human decisions:", decisions)
