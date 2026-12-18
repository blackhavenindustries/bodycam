"""Persistent, local-only production records for Bodycam Studio."""
import json
import ipaddress
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

STAGES = ("intake", "sources", "story", "edit", "technical", "coordinator", "facts",
          "retention", "privacy", "legal", "editorial", "artwork", "publishing", "release")
QUALITY = ("story", "retention", "audio", "accuracy", "privacy")
RIGHTS = ("basis", "terms", "restrictions", "correspondence", "questions")
EVIDENCE = ("time", "claim", "type", "source", "reviewer", "publicUrl", "status")
STATUSES = ("", "pending", "verified", "blocked", "not applicable")
RIGHTS_STATUSES = ("", "under investigation", "permission requested", "permission granted",
                  "permission declined", "another documented basis")


def validate_public_url(value):
    if not value:
        return
    error = ValueError("Public citations must be HTTP or HTTPS URLs without credentials or private hosts")
    if re.search(r"[\s\x00-\x1f\x7f\\]", value):
        raise error
    try:
        url = urlsplit(value)
        host = (url.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        port = url.port
    except (ValueError, UnicodeError) as exc:
        raise error from exc
    if url.scheme not in ("http", "https") or not host or url.username is not None or url.password is not None:
        raise error
    if port == 0 or url.netloc.endswith(":"):
        raise error
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if (len(labels) < 2 or len(host) > 253 or not labels[-1][0:1].isalpha()
                or labels[-1] in {"localhost", "local", "internal", "lan", "home", "corp", "onion"}
                or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)):
            raise error
    else:
        if not address.is_global or address.is_multicast or "%" in host:
            raise error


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
            validate_public_url(row["publicUrl"])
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
