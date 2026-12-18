"""Propose local Commercial Use tracker changes from reviewed mail events."""

import argparse
import csv
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path


HEADERS = (
    "Case ID", "Agency", "Reference", "Destination", "Sent date", "Sent ID",
    "Thread ID", "Status", "Last checked", "Reply ID",
    "Agency response or next action", "Follow-up date", "Follow-up", "Source",
)
AWAITING = "Awaiting response"
AUTOMATIC = "Automatic reply"
FAILED = "Delivery failed"
AGENCY_STATUSES = {"No agency restrictions", "Conditional use", "Restricted", "Unclear"}
REPLY_STATUSES = AGENCY_STATUSES | {AUTOMATIC, FAILED}
TERMS_REQUIRING_REVIEW = {"Restricted", "Conditional use"}


def iso_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError(f"Expected YYYY-MM-DD, got {value!r}")
    return parsed


def field(event, name):
    value = event.get(name, "")
    return value.strip() if isinstance(value, str) else ""


def identity(value):
    return " ".join(value.casefold().split())


def read_tracker(path, as_of):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != HEADERS:
            raise ValueError("Tracker headers must match the Commercial Use schema in order")
        rows = list(reader)
    for number, row in enumerate(rows, 2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Wrong column count in tracker row {number}")
        for name in ("Case ID", "Agency", "Destination", "Sent date", "Sent ID", "Source"):
            if not row[name].strip():
                raise ValueError(f"Missing {name} in tracker row {number}")
        if row["Status"] not in REPLY_STATUSES | {AWAITING}:
            raise ValueError(f"Unknown status in tracker row {number}")
        sent = iso_date(row["Sent date"])
        checked = iso_date(row["Last checked"]) if row["Last checked"] else sent
        if not sent <= checked <= as_of:
            raise ValueError(f"Invalid tracker chronology in row {number}")
        if row["Follow-up date"]:
            iso_date(row["Follow-up date"])
    return rows


def add_sent(rows, event, sent_date):
    values = {
        "Case ID": field(event, "case_id"),
        "Agency": field(event, "agency"),
        "Reference": field(event, "reference"),
        "Destination": field(event, "destination"),
        "Thread ID": field(event, "thread_id"),
        "Sent ID": field(event, "id"),
    }
    if not all(value for name, value in values.items() if name not in {"Reference", "Thread ID"}):
        return "Sent evidence is missing a case, agency, destination or ID"
    if not values["Thread ID"] and not (event.get("portal_verified") is True and values["Reference"]):
        return "Missing thread or verified portal receipt"
    prior = [row for row in rows if row["Sent ID"] == values["Sent ID"]]
    if prior:
        if len(prior) == 1 and all(prior[0][key] == value for key, value in values.items() if value) and prior[0]["Sent date"] == sent_date.isoformat():
            return None
        return "Sent ID conflicts with the tracker"
    replaces = field(event, "replaces_sent_id")
    if replaces:
        failed = [row for row in rows if row["Sent ID"] == replaces]
        if (len(failed) != 1 or failed[0]["Status"] != FAILED
                or sent_date < iso_date(failed[0]["Sent date"])
                or any(identity(failed[0][key]) != identity(values[key]) for key in ("Case ID", "Agency"))):
            return "Replacement lacks a verified matching failed request"
    if any(
        (values["Thread ID"] and row["Thread ID"] == values["Thread ID"])
        or all(identity(row[key]) == identity(values[key]) for key in ("Case ID", "Agency", "Destination"))
        or (values["Reference"] and all(identity(row[key]) == identity(values[key]) for key in ("Agency", "Reference")))
        for row in rows if not (replaces and row["Status"] == FAILED and row["Case ID"] == values["Case ID"] and row["Agency"] == values["Agency"])
    ):
        return "Possible duplicate request"
    row = dict.fromkeys(HEADERS, "")
    row.update(values)
    row.update({"Sent date": sent_date.isoformat(), "Status": AWAITING, "Source": field(event, "source")})
    if replaces:
        row["Agency response or next action"] = f"Replacement for failed send {replaces}"
    rows.append(row)
    return None


def match_reply(rows, event):
    thread = field(event, "thread_id")
    agency = identity(field(event, "agency"))
    reference = identity(field(event, "reference"))
    thread_rows = [row for row in rows if thread and row["Thread ID"] == thread]
    if len(thread_rows) == 1:
        row = thread_rows[0]
        if agency and agency != identity(row["Agency"]):
            return None, "Reply agency conflicts with the matching thread"
        if reference and row["Reference"] and reference != identity(row["Reference"]):
            return None, "Reply reference conflicts with the matching thread"
        return row, None
    if len(thread_rows) > 1:
        return None, "Thread matches multiple requests"
    matches = [
        row for row in rows
        if agency and reference and identity(row["Agency"]) == agency
        and identity(row["Reference"]) == reference
    ]
    if len(matches) == 1 and event.get("match_verified") is True:
        return matches[0], None
    return None, "Reply lacks a unique corroborated match"


def review_reply(event):
    status = field(event, "status")
    if status not in REPLY_STATUSES:
        return "", "Unknown reply status"
    evidence = event.get("evidence")
    if not isinstance(evidence, dict) or not all(
        evidence.get(flag) is True for flag in ("reviewed", "current_message")
    ):
        return "", "Reply needs reviewed evidence from the current message"
    if status in AGENCY_STATUSES and evidence.get("agency_verified") is not True:
        return "", "Agency reply requires verified agency authorship"
    if status in AGENCY_STATUSES and evidence.get("automatic") is not False:
        return "", "Agency reply requires an explicit human-response finding"
    if not field(evidence, "excerpt") or not field(evidence, "summary"):
        return "", "Reply evidence needs an excerpt and a summary"
    return field(evidence, "summary"), None


def reconcile(rows, events, as_of):
    report = {"as_of": as_of.isoformat(), "holds": [], "follow_up_due": []}
    identifiers = Counter(field(event, "id") for event in events if isinstance(event, dict))
    validated = []
    for event in events:
        if not isinstance(event, dict):
            report["holds"].append({"id": "", "reason": "Event must be an object"})
            continue
        message_id = field(event, "id")
        try:
            event_date = iso_date(field(event, "date"))
            if not message_id or identifiers[message_id] != 1:
                raise ValueError("Event ID is missing or duplicated")
            if event_date > as_of:
                raise ValueError("Event date is later than the check date")
            if field(event, "kind") not in {"sent", "reply"} or not field(event, "source"):
                raise ValueError("Event needs a valid kind and source")
        except ValueError as error:
            report["holds"].append({"id": message_id, "reason": str(error)})
            continue
        validated.append((event_date, event))

    for event_date, event in validated:
        if event["kind"].strip() == "sent":
            reason = add_sent(rows, event, event_date)
            if reason:
                report["holds"].append({"id": event["id"], "reason": reason})

    replies = {}
    for event_date, event in validated:
        if event["kind"].strip() != "reply":
            continue
        row, reason = match_reply(rows, event)
        if row is not None:
            summary, reason = review_reply(event)
            if event_date < iso_date(row["Sent date"]):
                reason = "Reply predates the request"
            if any(other is not row and other["Reply ID"] == field(event, "id") for other in rows):
                reason = "Reply ID is already recorded under another request"
            if not reason:
                replies.setdefault(row["Sent ID"], []).append((event_date, event, summary))
        if reason:
            report["holds"].append({"id": event["id"], "reason": reason})

    sent_ids = Counter(row["Sent ID"] for row in rows)
    for row in rows:
        if sent_ids[row["Sent ID"]] > 1:
            report["holds"].append({"id": row["Sent ID"], "reason": "Tracker contains duplicate Sent IDs"})
            continue
        apply_replies(row, replies.get(row["Sent ID"], []), report)
        row["Last checked"] = as_of.isoformat()
        if row["Status"] in {AWAITING, AUTOMATIC}:
            due = iso_date(row["Sent date"]) + timedelta(days=7)
            row["Follow-up date"] = due.isoformat()
            row["Follow-up"] = "Due" if as_of >= due else "Pending"
            if as_of >= due:
                report["follow_up_due"].append({"case_id": row["Case ID"], "sent_id": row["Sent ID"], "date": due.isoformat()})
    return report


def apply_replies(row, replies, report):
    prior_id = row["Reply ID"]
    prior_date = next((day for day, event, _ in replies if field(event, "id") == prior_id), None)
    findings_by_date = {}
    for day, event, summary in replies:
        status = field(event, "status")
        if status != AUTOMATIC:
            findings_by_date.setdefault(day, set()).add((status, summary))

    for day, event, summary in sorted(replies, key=lambda reply: (reply[0], field(reply[1], "id"))):
        message_id = field(event, "id")
        status = field(event, "status")
        if message_id == prior_id or (prior_date and day < prior_date):
            continue
        if row["Status"] in AGENCY_STATUSES and status not in AGENCY_STATUSES:
            continue
        if row["Status"] == FAILED and status == AUTOMATIC:
            continue
        reason = ""
        if len(findings_by_date.get(day, ())) > 1:
            reason = "Same-day replies disagree and require review"
        elif prior_id and prior_date is None and row["Last checked"] and day <= iso_date(row["Last checked"]):
            reason = "Reply order cannot be established against the recorded reply"
        elif prior_id and prior_date == day and status != row["Status"] and status != AUTOMATIC:
            reason = "Reply conflicts with a recorded reply on the same date"
        elif row["Status"] in TERMS_REQUIRING_REVIEW and (status != row["Status"] or summary != row["Agency response or next action"]):
            reason = "A reply changes recorded terms and requires review"
        if reason:
            report["holds"].append({"id": message_id, "reason": reason})
            continue
        row.update({
            "Status": status,
            "Reply ID": message_id,
            "Agency response or next action": summary,
            "Source": field(event, "source"),
        })
        if status != AUTOMATIC:
            row["Follow-up date"] = ""
            row["Follow-up"] = ""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("tracker", "events", "output", "report"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args(argv)
    try:
        as_of = iso_date(args.as_of)
        rows = read_tracker(args.tracker, as_of)
        document = json.loads(args.events.read_text(encoding="utf-8-sig"))
        if not isinstance(document, dict) or not isinstance(document.get("events"), list):
            raise ValueError("Events JSON must contain an events array")
        report = reconcile(rows, document["events"], as_of)
        if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
            raise ValueError("Choose two distinct new output files")
        with args.output.open("x", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=HEADERS)
            writer.writeheader()
            writer.writerows(rows)
        with args.report.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
