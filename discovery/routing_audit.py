"""Check a discovery run's recorded assignments against the routing policy."""

import argparse
import csv
from pathlib import Path
import sys


ROUTE_FIELDS = ("profile", "model", "effort")
POLICY_FIELDS = ("stage", *ROUTE_FIELDS)
AUDIT_FIELDS = (
    "stage", "case_ids", "assignment", *ROUTE_FIELDS, "status", "evidence", "reason",
)
POLICY_PATH = (
    Path(__file__).resolve().parents[1] / ".agents/skills/bodycam-discovery/routing.csv"
)


def read_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        missing = [field for field in fields if field not in headers]
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(missing)}")
        if len(set(headers)) != len(headers):
            raise ValueError(f"{path}: duplicate column names")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path}:{reader.line_num}: wrong number of columns")
            yield reader.line_num, {field: row[field].strip() for field in fields}


def read_policy(path):
    policy = {}
    for line, row in read_rows(path, POLICY_FIELDS):
        stage = row["stage"]
        if not all(row.values()) or stage in policy:
            raise ValueError(f"{path}:{line}: incomplete route or duplicate stage: {stage!r}")
        policy[stage] = tuple(row[field] for field in ROUTE_FIELDS)
    if not policy:
        raise ValueError(f"{path}: no routes defined")
    return policy


def audit(path, policy):
    rows = list(read_rows(path, AUDIT_FIELDS))
    drafting_assignments = {
        row["assignment"].casefold()
        for _, row in rows
        if row["stage"] == "drafting" and row["assignment"]
    }
    if not rows:
        yield f"{path}: no assignments recorded"
    for line, row in rows:
        location = f"{path}:{line}"
        stage = row["stage"]
        status = row["status"]
        expected = policy.get(stage)
        if not stage:
            yield f"{location}: missing stage"
        elif expected is None:
            yield f"{location}: unknown stage {stage!r}"

        if status == "completed":
            required = ("case_ids", "assignment", *ROUTE_FIELDS, "evidence")
            missing = [field for field in required if not row[field]]
            if missing:
                yield f"{location}: missing completed assignment fields: {', '.join(missing)}"
            if expected:
                for field, value in zip(ROUTE_FIELDS, expected):
                    if row[field] and row[field] != value:
                        yield f"{location}: {stage} requires {field} {value!r}, got {row[field]!r}"
        elif status in ("blocked", "unverified"):
            detail = row["reason"] or row["evidence"] or "no details recorded"
            yield f"{location}: {stage} is {status}: {detail}"
        else:
            yield f"{location}: invalid status {status!r}; use completed, blocked, or unverified"

        if row["profile"] == "bodycam_astra_medium" and not row["reason"]:
            yield f"{location}: bodycam_astra_medium requires an escalation reason"
        if stage == "independent-review" and row["assignment"].casefold() in drafting_assignments:
            yield f"{location}: independent reviewer {row['assignment']!r} also assigned to drafting"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_csv", type=Path)
    args = parser.parse_args(argv)
    try:
        findings = list(audit(args.audit_csv, read_policy(POLICY_PATH)))
    except (OSError, ValueError, csv.Error) as error:
        print(error, file=sys.stderr)
        return 2
    if findings:
        print("\n".join(findings), file=sys.stderr)
        return 1
    print(f"Routing audit passed for recorded assignments in {args.audit_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
