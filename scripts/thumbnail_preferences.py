"""Local, reversible ranking signals from Studio thumbnail choices."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

TAGS = {"action", "interaction", "movement", "setting", "direct", "curiosity",
        "expression", "reaction", "dialogue", "location", "detail", "wide", "closeup"}
DEFAULTS = {"action", "interaction", "movement", "setting", "direct"}


def _path():
    import human_review
    return human_review.HOME / "thumbnail-tags.sqlite"


def record(video, digest, images, tags_list):
    """Index only local attributes, never use notes or upload viewing history."""
    dbfile = _path()
    dbfile.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(dbfile)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tags (movie TEXT, digest TEXT, option TEXT, labels TEXT, "
                   "PRIMARY KEY(movie,digest,option))")
        for image, tags in zip(images, tags_list, strict=True):
            image = Path(image).resolve(strict=True)
            sha = hashlib.sha256(image.read_bytes()).hexdigest()
            option = "gemini-" + hashlib.sha256((str(image) + ":" + sha).encode()).hexdigest()
            db.execute("INSERT OR REPLACE INTO tags VALUES(?,?,?,?)",
                       (str(Path(video).resolve()), digest, option, json.dumps(sorted(TAGS.intersection(tags)))))


def choices():
    """One current vote per registered cut. Cleared, superseded and stale picks do not vote."""
    import human_review as h
    if not (_path().is_file() and (h.HOME/'catalog.json').is_file() and (h.HOME/'feedback.sqlite').is_file()):
        return []
    cuts, assets = h.catalog()
    latest = {}
    for note in h.records(cuts):
        key = note["cut"]
        prefix = f"[thumbnail-choice:v3] {key} {cuts[key]['revision']} "
        if note["action"] == "flag" and not note.get("issue") and note["text"].startswith(prefix):
            # Only the primary is an editorial preference. Alternatives are experiments.
            latest[key] = note["text"][len(prefix):].partition("|")[0]
    votes = []
    with closing(sqlite3.connect(_path())) as db:
        for key, ident in latest.items():
            cut = cuts[key]
            if not any(o["id"] == ident for o in cut["thumbnailOptions"]):
                continue
            row = db.execute("SELECT labels FROM tags WHERE movie=? AND digest=? AND option=?",
                             (str(assets[cut["video"]]),cut["sha256"],ident)).fetchone()
            if row and json.loads(row[0]):
                votes.append(set(json.loads(row[0])))
    return votes


def bonus(tags):
    """Three-point ceiling. Quality and evidence checks always come first."""
    tags = TAGS.intersection(tags)
    if not tags:
        return 0.0
    votes = choices()
    base = len(tags & DEFAULTS) / len(tags)
    similarity = sum(len(tags & vote) / len(tags | vote) for vote in votes)
    return round((base + 3 * similarity) / (1 + len(votes)), 4)
