"""Import an operator-verified local platform observation into Studio."""
import argparse
import json
import sqlite3
import sys
from datetime import datetime
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

import human_review
from studio_publishing import PLATFORMS, receipt_versions

SCHEDULED = {"Scheduled", "Published"}
STATES = SCHEDULED | {"Blocked", "Unverified", "Processing", "Submitted"}


def import_receipt(path, cuts, entry):
    cut_id = entry["cut"]
    cut = cuts[cut_id]
    if (entry["revision"], entry["sha256"]) != (cut["revision"], cut["sha256"]):
        raise ValueError("Receipt does not match the registered revision and video")
    platform, state = entry["platform"], entry["state"]
    if platform not in PLATFORMS or state not in STATES:
        raise ValueError("Unknown platform or receipt state")
    fields = ("account", "eligibility", "capability", "checkedAt", "postId",
              "actualTime", "actualTimezone", "state", "evidence", "exception")
    observation = {key: entry[key] for key in fields if key in entry}
    if any(not isinstance(value, str) for value in observation.values()):
        raise ValueError("Receipt fields must be strings")
    if not all(observation.get(key, "").strip() for key in ("account", "evidence", "checkedAt")):
        raise ValueError("Record the account, observation time and readback evidence")
    checked = datetime.fromisoformat(entry["checkedAt"])
    if checked.utcoffset() is None:
        raise ValueError("Observation time requires an offset")
    if state in SCHEDULED:
        post_id = entry.get("postId", "")
        if not post_id or not all(char.isalnum() or char in "_-" for char in post_id):
            raise ValueError("Use the platform post ID")
        actual = datetime.fromisoformat(entry["actualTime"])
        zone = ZoneInfo(entry["actualTimezone"])
        if actual.utcoffset() is None or actual.astimezone(zone).utcoffset() != actual.utcoffset():
            raise ValueError("Local slot requires the offset in effect in the named timezone")

    with closing(sqlite3.connect(path.with_suffix(".lock.sqlite"), timeout=5)) as lock, lock:
        lock.execute("BEGIN IMMEDIATE")
        records = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        previous = records.get(cut_id, {})
        for other_cut, other in records.items():
            if state not in SCHEDULED or other_cut == cut_id:
                continue
            for version in receipt_versions(other):
                other_receipt = version.get("platforms", {}).get(platform, {})
                if (other_receipt.get("postId") == entry["postId"]
                        and other_receipt.get("account", "").casefold() == entry["account"].casefold()):
                    raise ValueError("Post ID is already bound to a different cut")
        versions = [{k: v for k, v in version.items() if k != "priorRevisions"}
                    for version in receipt_versions(previous) if version]
        record = {"revision": cut["revision"], "sha256": cut["sha256"], "platforms": {}}
        for index, version in enumerate(versions):
            if (version.get("revision"), version.get("sha256")) == (cut["revision"], cut["sha256"]):
                record = versions.pop(index)
                break
        if versions:
            record["priorRevisions"] = versions
        history = record.setdefault("history", [])
        historical = {"platform": platform, **observation}
        if historical in history:
            return
        history.append(historical)
        current = record["platforms"].get(platform, {})
        if not current or checked >= datetime.fromisoformat(current["checkedAt"]):
            if state not in SCHEDULED and current.get("state") in SCHEDULED:
                current["exception"] = observation.get("exception") or observation["evidence"]
            else:
                record["platforms"][platform] = observation
        records[cut_id] = record
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        cuts, _ = human_review.catalog()
        import_receipt(human_review.HOME / "publishing-release-evidence.json", cuts,
                       json.loads(args.receipt.read_text(encoding="utf-8-sig")))
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(1, str(exc) + "\n")
    print("Recorded local platform evidence.")
