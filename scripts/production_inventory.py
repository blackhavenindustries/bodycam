"""Read a local Google Sheets snapshot for production intake without clearing any gates."""

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path


PRIORITY_FIELDS = ("Incident", "Why here", "Status", "Format eligibility", "Observed", "Confidence")
EDITORIAL_TABS = ("Top 5 Editorial", "Top 10 Deep Review")


def sheet_rows(snapshot, tab, required=("Case ID",)):
    values = snapshot.get(tab)
    if not isinstance(values, list) or any(not isinstance(row, list) for row in values):
        raise ValueError(f"{tab}: expected a sheet values array")

    for index, headers in enumerate(values):
        if all(field in headers for field in required):
            break
    else:
        raise ValueError(f"{tab}: missing header with {', '.join(required)}")

    columns = [(column, header) for column, header in enumerate(headers) if header]
    names = [header for _, header in columns]
    if any(not isinstance(name, str) for name in names) or len(set(names)) != len(names):
        raise ValueError(f"{tab}: header labels must be unique strings")

    for number, row in enumerate(values[index + 1:], start=index + 2):
        record = {name: row[column] if column < len(row) else "" for column, name in columns}
        if any(value is not None and value != "" for value in record.values()):
            yield number, record


def case_rows(snapshot, tab, issues, required=("Case ID",)):
    groups = defaultdict(list)
    for number, record in sheet_rows(snapshot, tab, required):
        case_id = record["Case ID"]
        if not isinstance(case_id, str) or not case_id.strip():
            issues.append({"code": "missing_or_invalid_case_id", "tab": tab, "row": number})
            continue
        groups[case_id].append((number, record))

    for case_id, rows in groups.items():
        if len(rows) > 1:
            issues.append({
                "code": "duplicate_case_id", "tab": tab, "case_id": case_id,
                "rows": [number for number, _ in rows],
            })
    return groups


def numeric_priority(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def build_inventory(snapshot, case_id=None, ignore_editorial=False):
    if not isinstance(snapshot, dict):
        raise ValueError("expected a JSON object mapping tab names to sheet values")

    issues = []
    priority = case_rows(snapshot, "Priority", issues, ("Case ID", "Priority", *PRIORITY_FIELDS))
    footage = case_rows(snapshot, "Footage", issues)
    editorial = {}
    if not ignore_editorial:
        for tab in EDITORIAL_TABS:
            if tab in snapshot:
                editorial[tab] = case_rows(snapshot, tab, issues)

    for unmatched in sorted(footage.keys() - priority.keys()):
        issues.append({
            "code": "unmatched_footage", "tab": "Footage", "case_id": unmatched,
            "rows": [number for number, _ in footage[unmatched]],
        })

    cases = []
    for key, priority_rows in priority.items():
        if key not in footage:
            issues.append({"code": "missing_footage", "tab": "Footage", "case_id": key})

        for row, record in priority_rows:
            rank = numeric_priority(record["Priority"])
            if rank is None:
                issues.append({
                    "code": "invalid_priority", "tab": "Priority", "case_id": key,
                    "row": row, "value": record["Priority"],
                })
            entry = {
                "Case ID": key,
                "Priority": rank,
                "priority_sheet_row": row,
                **{field: record[field] for field in PRIORITY_FIELDS},
                "footage": [details for _, details in footage.get(key, [])],
            }
            if not ignore_editorial:
                entry["advisory_editorial"] = {
                    tab: [details for _, details in groups[key]]
                    for tab, groups in editorial.items() if key in groups
                }
            cases.append(entry)

    if case_id is not None:
        cases = [entry for entry in cases if entry["Case ID"] == case_id]
        issues = [issue for issue in issues if issue.get("case_id") in (case_id, None)]
        if case_id not in priority:
            issues.append({"code": "case_not_in_priority", "tab": "Priority", "case_id": case_id})

    cases.sort(key=lambda entry: (entry["Priority"] is None, entry["Priority"] or 0,
                                  entry["priority_sheet_row"]))
    return {"cases": cases, "issues": issues, "production_clearance": "requires separate verification"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="JSON object mapping tab names to values arrays")
    parser.add_argument("--case", help="return inventory for the exact Case ID")
    parser.add_argument("--ignore-editorial", action="store_true", help="omit advisory editorial data")
    args = parser.parse_args()

    try:
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
        result = build_inventory(snapshot, args.case, args.ignore_editorial)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
