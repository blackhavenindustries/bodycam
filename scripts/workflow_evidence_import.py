"""Validate and optionally import a private exact-cut evidence bundle.

JSON object fields
  cut, revision, sha256          Exact Studio catalog identifiers.
  claims                         List of evidence objects. Required fields are
                                 time, claim, type, source, reviewer and status.
                                 publicUrl is optional and must be a public
                                 HTTP(S) citation for a verified claim.
  outcomes                       List of individual outcome objects. Required
                                 fields are subject, stage, outcome, source,
                                 reviewer and status. Stage is allegation,
                                 arrest, charge, plea, judgment or disposition.
  privacy                        List of privacy ledger objects. Required fields
                                 are editInterval, sourceInterval, protection,
                                 verification, reviewer and status.
                                 Verified intervals use start-end with seconds
                                 or timestamps such as 00:03.125-00:06.
  rights                         Studio rights object with status, basis, terms,
                                 restrictions, correspondence and questions.

Statuses for the three lists are pending, verified and blocked. Claim types
are recorded event, attributed statement, reported observation, reported
result, allegation, judgment and unverified. Use "unknown" for unavailable
source intervals or unresolved outcomes and keep their status pending.
Inputs are reviewed attestations. Validation does not confirm an assessment,
legal entitlement or a Stage 4.5 pass. The default only validates. With
--write, missing Studio evidence and rights records are added and the full
validated bundle is preserved privately. Existing records are left intact.
Citation validation checks URL syntax and conservative host rules offline.
Reviewers confirm public accessibility and source relevance separately.
"""
import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from studio_production_record import RIGHTS, normalize

STATUSES = {"pending", "verified", "blocked"}
CLAIM_TYPES = {"recorded event", "attributed statement", "reported observation",
               "reported result", "allegation", "judgment", "unverified"}
OUTCOME_STAGES = {"allegation", "arrest", "charge", "plea", "judgment", "disposition"}
UNRESOLVED = re.compile(
    r"\b(?:unknown|pending|unverified|unconfirmed|not (?:yet )?(?:known|available|verified|established)|"
    r"to be (?:confirmed|verified|determined)|tbd)\b|^n\s*/\s*a$", re.IGNORECASE)
INTERVAL = re.compile(r"\s*(\d+(?::[0-5]\d){0,2}(?:\.\d+)?)\s*[-–—]\s*"
                      r"(\d+(?::[0-5]\d){0,2}(?:\.\d+)?)\s*")
OUTCOME_FIELDS = ("subject", "stage", "outcome", "source", "reviewer", "status")
PRIVACY_FIELDS = ("editInterval", "sourceInterval", "protection", "verification", "reviewer", "status")


def confirmed(row, fields):
    return all(not UNRESOLVED.search(row[key].strip()) for key in fields)


def ordered_interval(value):
    match = INTERVAL.fullmatch(value)
    if not match:
        return False
    def seconds(timestamp):
        return sum(float(part) * 60 ** index for index, part in enumerate(reversed(timestamp.split(":"))))
    return seconds(match[1]) < seconds(match[2])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_rows(rows, fields, kind):
    require(isinstance(rows, list) and len(rows) <= 100, f"{kind} must be a list of at most 100 entries")
    for index, row in enumerate(rows, 1):
        label = f"{kind} entry {index}"
        require(isinstance(row, dict), f"{label} must be an object")
        for field in fields:
            value = row.get(field)
            require(isinstance(value, str) and 0 < len(value.strip()) <= 4000,
                    f"{label} requires {field}")
        require(row["status"] in STATUSES, f"{label} has an invalid status")
    return rows


def validate(root, bundle):
    require(isinstance(bundle, dict), "Evidence bundle must be an object")
    home = root / "analysis/human-review"
    catalog = json.loads((home / "catalog.json").read_text(encoding="utf-8-sig"))
    matches = [cut for cut in catalog if cut.get("id") == bundle.get("cut")]
    require(len(matches) == 1, "Cut must match one Studio catalog entry")
    cut = matches[0]
    require(all(isinstance(bundle.get(key), str) and bundle[key] == cut.get(key)
                for key in ("revision", "sha256")), "Bundle must match the current cut revision and hash")
    video = (root / cut["video"]).resolve()
    require(video.is_relative_to(root.resolve()) and video.is_file(), "Catalog video must be local to the workspace")
    with video.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == cut["sha256"],
                "Catalog hash does not match video bytes")
    claims = validate_rows(bundle.get("claims"), ("time", "claim", "type", "source", "reviewer", "status"), "claims")
    claims = normalize("evidence", claims)
    for row in claims:
        require(row["type"] in CLAIM_TYPES, "Unknown claim type")
        if row["status"] == "verified":
            require(row["type"] != "unverified" and confirmed(row, ("source", "reviewer")),
                    "Verified claims require confirmed evidence and identified reviewer")
        if row["publicUrl"]:
            require(row["status"] == "verified", "Public citations require verified claims")
    outcomes = validate_rows(bundle.get("outcomes"), OUTCOME_FIELDS, "outcomes")
    for row in outcomes:
        require(row["stage"] in OUTCOME_STAGES, "Unknown outcome stage")
        if row["status"] == "verified":
            require(confirmed(row, ("subject", "outcome", "source", "reviewer")),
                    "Verified outcomes require a confirmed subject, outcome, source and reviewer")
    privacy = validate_rows(bundle.get("privacy"), PRIVACY_FIELDS, "privacy")
    for row in privacy:
        if row["status"] == "verified":
            require(all(ordered_interval(row[key]) for key in ("editInterval", "sourceInterval"))
                    and confirmed(row, ("protection", "verification", "reviewer")),
                    "Verified privacy requires ordered edit and source intervals and completed verification")
    raw_rights = bundle.get("rights")
    require(isinstance(raw_rights, dict) and all(field in raw_rights for field in ("status", *RIGHTS)),
            "Rights record requires status, basis, terms, restrictions, correspondence and questions")
    rights = normalize("rights", raw_rights)
    require(rights["status"] and rights["basis"].strip(), "Rights status and documented basis or open question are required")
    return cut, dict(claims=claims, outcomes=outcomes, privacy=privacy, rights=rights)


def save(root, cut, data):
    home = root / "analysis/human-review"
    ledger = home / "workflow-evidence-ledgers"
    ledger.mkdir(exist_ok=True)
    scope = json.dumps([cut["id"], cut["revision"], cut["sha256"]])
    key = hashlib.sha256(scope.encode()).hexdigest()
    path = ledger / f"{key}.json"
    evidence = {"cut": cut["id"], "revision": cut["revision"], "sha256": cut["sha256"]} | data
    now = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(home / "production-records.sqlite", timeout=5)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS production_records (
            scope TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, updated TEXT NOT NULL,
            PRIMARY KEY (scope, kind))""")
        db.execute("BEGIN IMMEDIATE")
        if path.exists():
            require(json.loads(path.read_text(encoding="utf-8")) == evidence,
                    "An existing private ledger differs. It was preserved")
        else:
            with path.open("x", encoding="utf-8") as stream:
                json.dump(evidence, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        operations = (("evidence", scope, data["claims"]),
                      ("rights", json.dumps([cut["project"]]), data["rights"]))
        for kind, binding, value in operations:
            db.execute("INSERT OR IGNORE INTO production_records VALUES (?, ?, ?, ?)",
                       (binding, kind, json.dumps(value), now))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.bundle.read_text(encoding="utf-8-sig"))
        cut, normalized = validate(args.workspace, data)
        if args.write:
            print(save(args.workspace, cut, normalized))
        else:
            print(f"Validated {cut['id']} {cut['revision']}.")
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        parser.exit(2, f"Import failed. {error}\n")


if __name__ == "__main__":
    main()
