"""Persistent, local-only production records for Bodycam Studio."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import parse_qs

STAGES = ("intake", "sources", "story", "edit", "technical", "coordinator", "facts",
          "retention", "privacy", "legal", "editorial", "artwork", "publishing", "release")
QUALITY = ("story", "retention", "audio", "accuracy", "privacy")
RIGHTS = ("basis", "terms", "restrictions", "correspondence", "questions")
EVIDENCE = ("time", "claim", "type", "source", "reviewer", "publicUrl", "status")
STATUSES = ("", "pending", "verified", "blocked", "not applicable")
RIGHTS_STATUSES = ("", "under investigation", "permission requested", "permission granted",
                  "permission declined", "another documented basis")


def normalize(kind, value):
    def clean(row, keys):
        if not isinstance(row, dict):
            raise ValueError("Invalid record")
        result = {key: row.get(key, "") for key in keys}
        if any(not isinstance(value, str) or len(value) > 4000 for value in result.values()):
            raise ValueError("Invalid record field")
        return result

    if kind == "evidence":
        if not isinstance(value, list) or len(value) > 100:
            raise ValueError("Invalid evidence list")
        rows = [clean(row, EVIDENCE) for row in value]
        for row in rows:
            if row["status"] not in STATUSES:
                raise ValueError("Invalid evidence status")
            if row["publicUrl"] and not row["publicUrl"].startswith(("https://", "http://")):
                raise ValueError("Public citations must be HTTP or HTTPS URLs")
        return rows
    if kind == "rights":
        data = clean(value, ("status", *RIGHTS))
        if data["status"] not in RIGHTS_STATUSES:
            raise ValueError("Invalid rights status")
        return data
    keys = {"readiness": STAGES, "quality": QUALITY}[kind]
    if not isinstance(value, dict):
        raise ValueError("Invalid review record")
    data = {key: clean(value.get(key, {}), ("status", "note")) for key in keys}
    if any(row["status"] not in STATUSES for row in data.values()):
        raise ValueError("Invalid review status")
    return data


def handle(h, post=False):
    import human_review

    try:
        query = parse_qs(h.path.partition("?")[2])
        if post:
            if h.headers.get_content_type() != "application/json":
                return h.send_error(403)
            size = int(h.headers.get("Content-Length", "0"))
            if not 0 < size <= 131072:
                raise ValueError("Invalid request size")
            body = json.loads(h.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Invalid production record")
        else:
            body = {"cut": query.get("cut", [""])[0]}
        cuts, assets = human_review.catalog()
        cut = cuts[body["cut"]]
        cut_scope = json.dumps([cut["id"], cut["revision"], cut["sha256"]])
        rights_scope = json.dumps([cut["project"]])
        with closing(sqlite3.connect(human_review.HOME / "production-records.sqlite", timeout=5)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS production_records (
                scope TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL,
                updated TEXT NOT NULL, PRIMARY KEY (scope, kind))""")
            if post:
                db.execute("BEGIN IMMEDIATE")
                cuts, assets = human_review.catalog()
                cut = cuts[body["cut"]]
                if json.dumps([cut["id"], cut["revision"], cut["sha256"]]) != cut_scope or (
                    body.get("revision"), body.get("sha256")
                ) != (cut["revision"], cut["sha256"]):
                    return h.send_data({"error": "The cut changed. Reload Studio."}, status=409)
                human_review.check_revision(cut, assets)
                kind = body["kind"]
                data = normalize(kind, body["data"])
                scope = rights_scope if kind == "rights" else cut_scope
                prior = db.execute("SELECT updated FROM production_records WHERE scope=? AND kind=?",
                                   (scope, kind)).fetchone()
                if body.get("updated") != (prior[0] if prior else None):
                    return h.send_data({"error": "The record changed. Reload Studio before editing."}, status=409)
                db.execute("INSERT OR REPLACE INTO production_records VALUES (?, ?, ?, ?)",
                           (scope, kind, json.dumps(data), datetime.now(timezone.utc).isoformat()))
            rows = db.execute("""SELECT kind,data,updated FROM production_records
                WHERE (scope=? AND kind!='rights') OR (scope=? AND kind='rights')""",
                              (cut_scope, rights_scope)).fetchall()
        return h.send_data({
            "revision": cut["revision"], "sha256": cut["sha256"],
            "records": {kind: {"data": json.loads(data), "updated": updated}
                        for kind, data, updated in rows},
        })
    except (KeyError, TypeError, ValueError) as exc:
        return h.send_data({"error": f"Invalid production record request. {exc}"}, status=400)
    except sqlite3.Error:
        return h.send_data({"error": "The local production records are unavailable."}, status=503)
