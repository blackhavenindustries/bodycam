"""Build a private, resumable bodycam discovery shortlist and draft queue."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import csv
from datetime import date, datetime
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import mean, median
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
MEMORY = ROOT / "runs" / "research-memory.sqlite3"
EDITORIAL = {"kicking": 15, "resistance": 10, "dialogue": 10, "story": 5, "hook": 5}
AUDIENCE = {"mean_views": 25, "median_views": 15, "views_per_day": 10, "channels": 5}
CASE_FIELDS = (
    "Case ID", "Incident date", "City", "County", "State", "Agency",
    "Lookup identifiers", "Custody evidence", "Cruiser priority", "Case evidence",
    "Request destination", "Source scope", "Next action",
)
UPLOAD_FIELDS = ("Case ID", "YouTube URL", "Channel", "Upload date", "Views",
                 "Format", "Observation UTC", "Focal match evidence")
MIN_REQUEST_SCORE = 50
REQUEST_FIELDS = ("Case ID", "Agency", "Records portal or recipient", "Request draft",
                  "Request status", "Owner or next action", "Destination verification",
                  "Duplicate check", "Official case number", "Exact scope", "Filing priority", "Queue")
CRUISER_PRIORITY = {"door/window": 0, "divider/interior": 1, "seat": 1}
DEFAULT_REQUEST_SCOPE = (
    "Please provide the complete incident recordings, including body-worn camera video with "
    "original audio from all relevant responding officers, dashcam and in-car recordings, "
    "and any applicable incident and arrest reports."
)
EXISTING_RELEASE_LANGUAGE = (
    "If any requested records are already available, please send the existing links first "
    "and avoid processing those records again."
)
REDACTION_LANGUAGE = "Please apply required redactions and omit unrelated personal information."
REUSE_LANGUAGE = (
    "Please confirm whether any restrictions apply to editing, redistribution, publication or "
    "commercial monetization, and identify any applicable statutory provisions, licensing "
    "requirements or release conditions."
)
FEE_LANGUAGE = (
    "Electronic delivery only, with a $0 limit. I do not authorize fees, deposits or "
    "billable work. If costs may apply, please send a free itemized estimate only and "
    "wait for my written approval."
)


def read_csv(path, fields, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        absent = set(required) - set(reader.fieldnames or ())
        if absent:
            raise ValueError(f"{path} missing columns: {', '.join(sorted(absent))}")
        return [{key: (row.get(key) or "").strip() for key in fields} for row in reader]


def youtube_id(url):
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = parsed.path.strip("/").split("/")
    value = ""
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if parts[0] == "watch":
            value = parse_qs(parsed.query).get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in {"shorts", "embed", "live"}:
            value = parts[1]
    elif host == "youtu.be" and len(parts) == 1:
        value = parts[0]
    return value if re.fullmatch(r"[\w-]{11}", value, flags=re.ASCII) else ""


def identity(case, review):
    """Use an official number plus canonical agency and state when available."""
    def normalized(value):
        return "".join(ch for ch in value.casefold() if ch.isalnum())

    number = normalized(review.get("official_case_number", ""))
    agency = normalized(case["Agency"])
    state = normalized(case["State"])
    if number and agency and state:
        return f"official:{state}:{agency}:{number}"
    return "case:" + case["Case ID"].casefold()


def public_destination(value):
    if re.fullmatch(r"[^\s@]+@(?:[\w-]+\.)+[A-Za-z]{2,}", value):
        return True
    parsed = urlparse(value)
    return bool(parsed.scheme == "https" and parsed.hostname and not (
        parsed.username or parsed.password or parsed.query or parsed.fragment
    ))


def scale(value, maximum, cap):
    return maximum * min(1.0, math.log1p(value) / math.log1p(cap))


def score(case, uploads, review):
    valid = {}
    for upload in uploads:
        video = youtube_id(upload["YouTube URL"])
        views = upload["Views"]
        if not (video and views.isascii() and views.isdecimal() and
                upload["Focal match evidence"] and upload["Observation UTC"]):
            continue
        observed = datetime.fromisoformat(upload["Observation UTC"].replace("Z", "+00:00"))
        if observed.tzinfo is None:
            raise ValueError(f"Observation time needs a timezone for {video}")
        canonical = upload | {"YouTube URL": f"https://www.youtube.com/watch?v={video}"}
        item = (observed, int(views), canonical)
        if video not in valid or observed > valid[video][0]:
            valid[video] = item
        elif observed == valid[video][0] and canonical != valid[video][2]:
            raise ValueError(f"Conflicting observations for {video} at {observed.isoformat()}")

    rows = sorted(valid.items())
    counts = [item[1] for _, item in rows]
    channels = {upload["Channel"].casefold() for _, (_, _, upload) in rows if upload["Channel"]}
    channel_count = len(channels) if all(item[2]["Channel"] for _, item in rows) else None
    daily = []
    for _, (observed, views, upload) in rows:
        if upload["Upload date"]:
            age = (observed.date() - date.fromisoformat(upload["Upload date"])).days
            if age >= 0:
                daily.append(views / max(age, 1))

    average = mean(counts) if counts else None
    typical = median(counts) if counts else None
    velocity = median(daily) if daily else None
    points = {
        "mean_views": scale(average, 25, 1_000_000) if counts else None,
        "median_views": scale(typical, 15, 1_000_000) if counts else None,
        "views_per_day": scale(velocity, 10, 10_000) if daily else None,
        "channels": 5 * max(0, min(4, channel_count - 1)) / 4 if counts and channel_count is not None else None,
    }
    for factor, weight in EDITORIAL.items():
        assessment = review.get("editorial", {}).get(factor)
        if assessment is None:
            points[factor] = None
            continue
        level = assessment.get("level")
        if type(level) is not int or not 0 <= level <= 2 or not assessment.get("evidence", "").strip():
            raise ValueError(f"{case['Case ID']} needs a 0–2 level and evidence for {factor}")
        points[factor] = weight * level / 2

    missing = [key for key, value in points.items() if value is None]
    subtotal = sum(value for value in points.values() if value is not None)
    newest = max((item[0].isoformat() for _, item in rows), default="")
    _, highest = max(rows, key=lambda row: row[1][1], default=("", (None, "", {})))
    formats = {item[2]["Format"] for _, item in rows if item[2]["Format"]}
    return {
        **case, "Viral score": round(subtotal, 2) if counts else "",
        "Evidence points available": sum(weight for key, weight in (AUDIENCE | EDITORIAL).items()
                                         if key not in missing),
        "Missing score factors": ", ".join(missing),
        "Sample": "Single-upload sample" if len(counts) == 1 else "Multiple uploads" if counts else "No verified views",
        "Matched uploads": len(counts), "Distinct channels": channel_count if counts else "",
        "Mean views": average, "Median views": typical, "Median views per day": velocity,
        "Velocity observations": len(daily), "Highest upload views": highest[1],
        "Highest upload URL": highest[2].get("YouTube URL", ""), "Newest observation": newest,
        "Mixed formats": "yes" if len(formats) > 1 else "",
        **{f"Points {key}": round(value, 2) if value is not None else "" for key, value in points.items()},
    }


def subject_blocker(review):
    status = review.get("subject_status")
    if status in ("celebrity", "public-figure"):
        return "Excluded celebrity or public figure"
    if status != "private":
        return "Subject screening incomplete"
    return ""


def request_draft(case, review):
    if reason := subject_blocker(review):
        return None, reason
    checks = {
        "verified incident and identifiers": case["Case evidence"] and case["Lookup identifiers"]
        and case["Incident date"] and case["Agency"] and review.get("incident_verified") is True,
        "focal evidence and verified filing behavior": case["Custody evidence"] and bool(review.get("behavior_evidence", "").strip()),
        "public verified destination": public_destination(case["Request destination"])
        and bool(review.get("destination_evidence", "").strip()),
        "current duplicate and coverage check": review.get("disposition") == "eligible"
        and bool(review.get("duplicate_check", "").strip()),
    }
    missing = [check for check, passed in checks.items() if not passed]
    if missing:
        return None, ", ".join(missing)

    scope = (review.get("request_scope") or "").strip() or DEFAULT_REQUEST_SCOPE
    case_number = review.get("official_case_number", "")
    location = ", ".join(filter(None, (case.get("City") or case.get("County"), case.get("State"))))
    subject = f"Public records request — {case['Incident date']} — {location or case['Agency']}"
    if case_number:
        subject += f" — Case {case_number}"
    body = (
        f"Subject: {subject}\n\n"
        f"Hello,\n\nI’m requesting public records for {case['Lookup identifiers'].strip().rstrip('.')}.\n\n"
        f"{EXISTING_RELEASE_LANGUAGE}\n\n{scope}\n\n{REDACTION_LANGUAGE}\n\n"
        f"{REUSE_LANGUAGE}\n\n{FEE_LANGUAGE}\n\nThank you."
    )
    draft = {
        "Case ID": case["Case ID"], "Agency": case["Agency"],
        "Records portal or recipient": case["Request destination"], "Request draft": body,
        "Request status": "Generated draft", "Owner or next action": "Independent QA and exact draft approval",
        "Destination verification": review["destination_evidence"], "Duplicate check": review["duplicate_check"],
        "Official case number": case_number, "Exact scope": scope,
    }
    return draft, ""


@contextmanager
def open_memory(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS research (
            run TEXT, saved TEXT NOT NULL, case_id TEXT, incident_key TEXT NOT NULL,
            agency TEXT NOT NULL, outcome TEXT NOT NULL, evidence TEXT NOT NULL,
            PRIMARY KEY (run, case_id)
        )""")
        yield connection


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run_pipeline(cases, uploads, reviews, output, memory, workers):
    ids = {case["Case ID"] for case in cases}
    if "" in ids or len(ids) != len(cases):
        raise ValueError("Case IDs must be nonempty and unique")
    unknown = ({upload["Case ID"] for upload in uploads} | reviews.keys()) - ids
    if unknown:
        raise ValueError(f"Unknown case IDs: {', '.join(sorted(unknown))}")

    by_case = defaultdict(list)
    video_cases = defaultdict(set)
    for upload in uploads:
        by_case[upload["Case ID"]].append(upload)
        video = youtube_id(upload["YouTube URL"])
        if video and upload["Focal match evidence"]:
            video_cases[video].add(upload["Case ID"])
    video_conflicts = set().union(*(owners for owners in video_cases.values() if len(owners) > 1))

    keys = {case["Case ID"]: identity(case, reviews.get(case["Case ID"], {})) for case in cases}
    repeats = Counter(keys.values())
    with open_memory(memory) as connection:
        known = defaultdict(set)
        for incident_key, case_id in connection.execute(
            """SELECT incident_key, case_id FROM research AS current
               WHERE outcome != 'duplicate' AND NOT EXISTS (
                   SELECT 1 FROM research AS newer WHERE newer.case_id = current.case_id
                   AND (newer.saved, newer.rowid) > (current.saved, current.rowid)
               )"""
        ):
            known[incident_key].add(case_id.casefold())

    def assess(case):
        case_id = case["Case ID"]
        review = reviews.get(case_id, {})
        key = keys[case_id]
        disposition = review.get("disposition", "")
        block = subject_blocker(review)
        if repeats[key] > 1 or known[key] - {case_id.casefold()} or case_id in video_conflicts:
            block = "Potential duplicate case ID. Reconcile against research memory."
        elif disposition in {"duplicate", "identity-hold"}:
            block = review.get("hold_reason") or disposition

        ranked = score(case, by_case[case_id], review) if not block else {
            **case, "Viral score": "", "Sample": "Held before scoring"
        }
        if disposition and disposition != "eligible":
            block = block or review.get("hold_reason") or disposition
        if not block:
            points = ranked["Viral score"]
            if points == "":
                block = f"Unranked. A score of at least {MIN_REQUEST_SCORE}/100 is required."
            elif points < MIN_REQUEST_SCORE:
                block = f"Score {points}/100 is below the request minimum of {MIN_REQUEST_SCORE}/100."
        draft, reason = request_draft(case, review) if not block else (None, block)
        return ranked, draft, reason

    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(assess, cases))
    ranking = sorted(
        (score_row for score_row, _, _ in results if score_row["Viral score"] != ""),
        key=lambda row: (-row["Viral score"], -row["Evidence points available"],
                         -row["Mean views"], row["Case ID"]),
    )
    by_rank = {row["Case ID"]: index for index, row in enumerate(ranking, 1)}
    for row in ranking:
        index = by_rank[row["Case ID"]]
        row["Rank"] = index
        row["Shortlist"] = "Top 10" if index <= 10 else "Reserve" if index <= 15 else ""
    unranked = [row for row, _, _ in results if row["Case ID"] not in by_rank]
    ranked_fields = ("Rank", "Shortlist", "Viral score", "Sample", "Evidence points available",
                     "Missing score factors", *CASE_FIELDS, "Matched uploads", "Distinct channels",
                     "Mean views", "Median views", "Median views per day", "Velocity observations",
                     "Highest upload views", "Highest upload URL", "Newest observation", "Mixed formats",
                     *(f"Points {key}" for key in AUDIENCE | EDITORIAL))
    ready = [(row, draft) for row, draft, _ in results if draft]
    ready.sort(key=lambda item: (CRUISER_PRIORITY.get(item[0]["Cruiser priority"].casefold(), 2),
                                 by_rank.get(item[0]["Case ID"], math.inf), item[0]["Case ID"]))
    for index, (_, draft) in enumerate(ready, 1):
        draft["Filing priority"] = index
        draft["Queue"] = "Proposed batch" if index <= 10 else "Reserve"
    holds = [{"Case ID": row["Case ID"], "Draft blocker": reason} for row, _, reason in results if reason]

    output.mkdir(parents=True)
    write_csv(output / "proposed-ranking.csv", ranking + unranked, ranked_fields)
    write_csv(output / "draft-queue.csv", [draft for _, draft in ready], REQUEST_FIELDS)
    write_csv(output / "draft-holds.csv", holds, ("Case ID", "Draft blocker"))

    snapshot = str(output.resolve())
    with open_memory(memory) as connection:
        connection.executemany(
            "INSERT INTO research VALUES (?, datetime('now'), ?, ?, ?, ?, ?)",
            ((snapshot, case["Case ID"], keys[case["Case ID"]], case["Agency"],
              reviews.get(case["Case ID"], {}).get("disposition", ""),
              json.dumps({"case": case, "uploads": by_case[case["Case ID"]],
                          "review": reviews.get(case["Case ID"], {})}, ensure_ascii=False)) for case in cases),
        )
    print(f"{len(ranking)} ranked, {len(unranked)} unranked, {len(ready)} generated drafts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--uploads", type=Path)
    parser.add_argument("--review", type=Path, help="Optional evidence and request checks keyed by Case ID")
    parser.add_argument("--output", type=Path, help="New private output directory")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--memory", type=Path, default=MEMORY)
    parser.add_argument("--lookup", help="Look up research history by case ID or agency")
    arguments = parser.parse_args()
    try:
        if arguments.lookup:
            if not arguments.memory.exists():
                print("No research memory saved yet.")
                return
            query = arguments.lookup.casefold()
            with open_memory(arguments.memory) as connection:
                for row in connection.execute(
                    "SELECT run, saved, case_id, agency, evidence FROM research ORDER BY saved DESC, run DESC, case_id"
                ):
                    if query in row[2].casefold() or query in row[3].casefold():
                        print(json.dumps({"run": row[0], "saved_utc": row[1], **json.loads(row[4])}, ensure_ascii=True))
            return
        if not all((arguments.cases, arguments.uploads, arguments.output)):
            parser.error("--cases, --uploads and --output are required for a run")
        if arguments.output.exists():
            parser.error("--output must be a new directory")
        cases = read_csv(arguments.cases, CASE_FIELDS, ("Case ID", "Agency"))
        uploads = read_csv(arguments.uploads, UPLOAD_FIELDS, UPLOAD_FIELDS)
        reviews = json.loads(arguments.review.read_text(encoding="utf-8-sig")) if arguments.review else {}
        run_pipeline(cases, uploads, reviews, arguments.output, arguments.memory, arguments.workers)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
