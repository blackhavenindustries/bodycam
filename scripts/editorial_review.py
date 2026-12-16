"""Attach locally reviewed editorial plans to the current top five active incidents."""

import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from footage_capacity import WORK
from rank_incidents import RESEARCH


PLAN_PATH = RESEARCH / "editorial-plans.json"
CAPACITY_PATH = WORK / "capacity.json"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
CONTENT_ID = re.compile(r"[a-f0-9]{64}")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def review_text(plan, capacity, matched, case_id):
    if plan is None:
        return "Editorial review pending."
    text = plan.get("text")
    content = plan.get("content")
    competitors = plan.get("competitors")
    reviewed = plan.get("reviewed")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"Editorial plan has no review text for {case_id}")
    if not isinstance(content, str) or not CONTENT_ID.fullmatch(content):
        raise ValueError(f"Editorial plan has no valid footage fingerprint for {case_id}")
    if not isinstance(competitors, list) or not all(
        isinstance(video_id, str) and VIDEO_ID.fullmatch(video_id) for video_id in competitors
    ):
        raise ValueError(f"Editorial plan has invalid competitor IDs for {case_id}")
    if not isinstance(reviewed, str):
        raise ValueError(f"Editorial plan has no review date for {case_id}")
    reviewed_date = date.fromisoformat(reviewed).isoformat()

    current = capacity.get("content_fingerprint")
    if not current:
        return "Editorial recheck needed. Current footage fingerprint is unavailable."
    if current != content:
        return "Editorial recheck needed. The local footage set changed."
    if capacity.get("ambiguous"):
        return "Editorial recheck needed. The current footage inventory is ambiguous."
    if set(competitors) - matched:
        return "Editorial recheck needed. A cited competitor is outside the current matched sample."
    return f"Reviewed {reviewed_date}\n{text.strip()}"


def attach(tabs, plans_path: Path = PLAN_PATH, capacity_path: Path = CAPACITY_PATH):
    plans = load_json(plans_path)
    capacity = load_json(capacity_path).get("cases", {})
    uploads = tabs["Uploads"]
    case_index = uploads[0].index("Case ID")
    video_index = uploads[0].index("Video ID")
    competitors = defaultdict(set)
    for row in uploads[1:]:
        competitors[row[case_index]].add(row[video_index])

    priority = tabs["Priority"]
    case_index = priority[0].index("Case ID")
    status_index = priority[0].index("Status")
    editor_index = priority[0].index("Format eligibility") + 1
    priority[0].insert(editor_index, "Editorial review")
    active_count = 0
    for row in priority[1:]:
        case_id = row[case_index]
        active = not row[status_index].startswith("Hold.")
        active_count += active
        text = ""
        if active and active_count <= 5:
            text = review_text(plans.get(case_id), capacity.get(case_id, {}), competitors[case_id], case_id)
        row.insert(editor_index, text)
    return tabs
