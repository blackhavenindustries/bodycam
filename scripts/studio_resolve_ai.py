"""Record a verified fix against an exact Studio export without approving the cut."""
import argparse
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

import human_review as review
from studio_queue import digest
from studio_server import write_catalog


def record(cut_id, revision, sha256, reasons, suggestions=None, corrections=None):
    home = review.HOME
    path = home / "ai-resolutions.json"
    with closing(sqlite3.connect(home / "catalog-write.sqlite")) as db, db:
        db.execute("BEGIN EXCLUSIVE")
        cuts, assets = review.catalog()
        cut = review.with_agent_queues(cuts)[cut_id]
        if (revision, sha256) != (cut["revision"], cut["sha256"]) or digest(assets[cut["video"]]) != sha256:
            raise ValueError("Expected the exact current reviewed export")
        history = review.records(cuts, history=True)
        flags = review.flag_ids(history, cut) - review.flag_ids(review.records(cuts), cut)
        allowed = flags | review.current_issue_ids(cut)
        entries = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else []
        if not isinstance(entries, list):
            raise ValueError("Invalid resolution file")
        for issue, reason in reasons.items():
            if issue not in allowed or not isinstance(reason, str) or not 0 < len(reason.strip()) <= 10000:
                raise ValueError(f"Provide a prior flag or current finding and verification evidence for {issue}")
            row = dict(cut=cut_id, revision=revision, sha256=sha256, issue=issue, reason=reason.strip())
            suggestion = (suggestions or {}).get(issue)
            if suggestion is not None:
                if not isinstance(suggestion, str) or not 0 < len(suggestion.strip()) <= 10000:
                    raise ValueError("Provide a nonempty review suggestion")
                row["suggestion"] = suggestion.strip()
            correction = (corrections or {}).get(issue, {})
            time = correction.get("correctionTime")
            verification = correction.get("verification")
            editor = correction.get("editor")
            verifier = correction.get("verifier")
            if not all(isinstance(x, str) and x.strip() for x in (suggestion, verification, editor, verifier)) or time is None:
                raise ValueError("Supply one issue, suggestion, correction time, verification, editor and independent verifier")
            if editor.strip().casefold() == verifier.strip().casefold():
                raise ValueError("The editor cannot verify their own correction")
            row.update(editor=editor.strip(), verifier=verifier.strip())
            if time is not None:
                if type(time) not in (float, int) or not math.isfinite(time) or not 0 <= time < cut["duration"]:
                    raise ValueError("Correction time must be inside the current export")
                row["correctionTime"] = time
            if verification is not None:
                if not isinstance(verification, str) or not 0 < len(verification.strip()) <= 10000:
                    raise ValueError("Provide nonempty verification evidence")
                row["verification"] = verification.strip()
            if not any(all(old.get(k) == v for k, v in row.items()) for old in entries):
                entries.append(row)
        write_catalog(path, entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("cut", "revision", "sha256", "issue", "reason"):
        parser.add_argument(key)
    parser.add_argument("--suggestion", help="Specific follow-up for the reviewer")
    parser.add_argument("--correction-time", type=float, help="Verified time in seconds on the current export")
    parser.add_argument("--verification", help="Source, playback, or QA evidence for this correction")
    parser.add_argument("--editor", required=True)
    parser.add_argument("--verifier", required=True)
    args = parser.parse_args()
    record(args.cut, args.revision, args.sha256, {args.issue: args.reason}, {args.issue: args.suggestion},
           {args.issue: {"correctionTime": args.correction_time, "verification": args.verification, "editor": args.editor, "verifier": args.verifier}})
