"""Attach cached, evidence-bound reviews to the ranked active cases."""

import hashlib
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from footage_capacity import WORK
from rank_incidents import RESEARCH, ROOT


PLAN_PATH = RESEARCH / "editorial-plans.json"
CAPACITY_PATH = WORK / "capacity.json"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
CONTENT_ID = re.compile(r"[a-f0-9]{64}")
TIMECODE = re.compile(r"\d{2,}:[0-5]\d:[0-5]\d(?:\.\d{3})?")
CAMERA_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,39}")
CASE_FIELDS = ("id", "name", "status", "hold", "hook", "beats", "evidence")

EDITORIAL_HEADER = [
    "Case ID", "Priority", "Incident", "Review status", "Titles", "Opening options",
    "Runtime", "Documentary sequence", "Thumbnail concepts", "Shorts", "Competitor weaknesses",
    "Failure risk", "Director review", "Independent skeptic review", "Challengers", "Resolution",
]
QUEUE_HEADER = [
    "Case ID", "Priority", "Incident", "Format eligibility", "Review status", "Director review",
    "Independent skeptic review", "Challengers", "Resolution",
]
TIMELINE_HEADER = [
    "Case ID", "Priority", "Incident", "Proposed edit time", "Camera", "Source elapsed time",
    "Predicted interest (1–10)", "Reason",
]


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def local_evidence_hash(link):
    path = Path(link)
    if "://" in link or path.is_absolute() or ".." in path.parts:
        return None
    evidence = (ROOT / path).resolve()
    if evidence.is_relative_to(ROOT) and evidence.is_file():
        with evidence.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    return None


def review_fingerprint(case, matched):
    """Bind material case details and the current matched video IDs, independent of metrics."""
    identity = {key: case[key] for key in CASE_FIELDS if key in case}
    identity["evidence"] = sorted(
        ((item, local_evidence_hash(item["url"])) for item in case.get("evidence", [])),
        key=canonical_json,
    )
    inputs = [identity, sorted(set(matched))]
    return hashlib.sha256(canonical_json(inputs).encode("utf-8")).hexdigest()


def review_text(plan, capacity, matched, case_id, inputs_fingerprint=None):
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
    ) or len(competitors) != len(set(competitors)):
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
    saved_inputs = plan.get("inputs_fingerprint")
    if saved_inputs and saved_inputs != inputs_fingerprint:
        return "Editorial recheck needed. Case evidence or the matched competitor set changed."
    if not saved_inputs:
        return f"Incomplete legacy review from {reviewed_date}\n{text.strip()}"
    return f"Reviewed {reviewed_date}\n{text.strip()}"


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def time_seconds(value):
    hours, minutes, seconds = value.split(":")
    return 3600 * int(hours) + 60 * int(minutes) + float(seconds)


def timecode(value):
    return isinstance(value, str) and bool(TIMECODE.fullmatch(value))


def cue(item):
    return (isinstance(item, dict) and isinstance(item.get("camera"), str)
            and CAMERA_LABEL.fullmatch(item["camera"]) and timecode(item.get("at")))


def clip(item, *required):
    return (cue(item) and timecode(item.get("end"))
            and time_seconds(item["end"]) > time_seconds(item["at"])
            and all(nonblank(item.get(key)) for key in required))


def valid_list(items, validator, minimum, maximum=None):
    return (isinstance(items, list) and minimum <= len(items)
            and (maximum is None or len(items) <= maximum)
            and all(validator(item) for item in items))


def distinct_text(items):
    return len({item.strip().casefold() for item in items}) == len(items)


def review_note(item):
    return (isinstance(item, dict) and nonblank(item.get("reviewer"))
            and nonblank(item.get("finding")))


def challenger(item, other_cases):
    return (isinstance(item, dict) and isinstance(item.get("case_id"), str)
            and item["case_id"] in other_cases and nonblank(item.get("reason")))


def valid_timeline(items):
    if not valid_list(items, lambda item: (
        cue(item) and timecode(item.get("edit_at")) and type(item.get("interest")) is int
        and 1 <= item["interest"] <= 10 and nonblank(item.get("reason"))
    ), 1):
        return False
    positions = [time_seconds(item["edit_at"]) for item in items]
    return positions == sorted(set(positions))


def missing_sections(plan, challenger_cases, top_five):
    timeline_check = ("predicted interest timeline", valid_timeline(plan.get("timeline")))
    if not top_five:
        return [] if timeline_check[1] else [timeline_check[0]]

    director = plan.get("director")
    skeptic = plan.get("skeptic")
    checks = [
        ("director review", review_note(director)),
        ("independent skeptic review", review_note(director) and review_note(skeptic)
         and director["reviewer"].strip().casefold() != skeptic["reviewer"].strip().casefold()),
        ("challenger assessment", valid_list(plan.get("challengers"),
         lambda item: challenger(item, challenger_cases), 1 if challenger_cases else 0)
         and (bool(plan["challengers"]) or nonblank(plan.get("no_challenger_reason")))),
        ("resolution", nonblank(plan.get("resolution"))),
        timeline_check,
    ]
    titles = plan.get("titles")
    checks.extend([
        ("three distinct titles", valid_list(titles, nonblank, 3, 3) and distinct_text(titles)),
        ("three openings with source ranges and cuts", valid_list(
            plan.get("openings"), lambda item: clip(item, "beat", "cut"), 3, 3)),
        ("runtime and rationale", timecode(plan.get("runtime"))
         and time_seconds(plan["runtime"]) > 0 and nonblank(plan.get("runtime_reason"))),
        ("documentary sequence with source ranges and cuts", valid_list(
            plan.get("sequence"), lambda item: clip(item, "beat", "cut"), 1)),
        ("three thumbnail concepts with source frames", valid_list(
            plan.get("thumbnails"), lambda item: cue(item) and nonblank(item.get("concept")), 3, 3)),
        ("supported Shorts or reason for omission", valid_list(
            plan.get("shorts"), lambda item: clip(item, "opening", "context", "payoff", "cut"), 0, 5)
         and (bool(plan["shorts"]) or nonblank(plan.get("no_shorts_reason")))),
        ("competitor weaknesses or access limits", nonblank(plan.get("competitor_weaknesses"))),
        ("failure risk", nonblank(plan.get("failure_risk"))),
    ])
    return [section for section, passed in checks if not passed]


def clip_line(item, fields):
    parts = [item["camera"], f"{item['at']}–{item['end']}"]
    return " | ".join([*parts, *(item[field] for field in fields)])


def review_columns(plan):
    challengers = "\n".join(
        f"{item['case_id']} | {item['reason']}" for item in (plan.get("challengers") or [])
        if isinstance(item, dict) and nonblank(item.get("case_id")) and nonblank(item.get("reason"))
    )
    findings = [note["finding"] if review_note(note) else ""
                for note in (plan.get("director"), plan.get("skeptic"))]
    return [*findings, challengers or plan.get("no_challenger_reason", ""), plan.get("resolution", "")]


def editorial_columns(plan):
    return [
        "\n".join(plan["titles"]),
        "\n".join(clip_line(item, ("beat", "cut")) for item in plan["openings"]),
        f"{plan['runtime']} | {plan['runtime_reason']}",
        "\n".join(clip_line(item, ("beat", "cut")) for item in plan["sequence"]),
        "\n".join(f"{item['camera']} {item['at']} | {item['concept']}" for item in plan["thumbnails"]),
        "\n".join(clip_line(item, ("opening", "context", "payoff", "cut")) for item in plan["shorts"])
        or plan["no_shorts_reason"],
        plan["competitor_weaknesses"], plan["failure_risk"], *review_columns(plan),
    ]


def grouped_rows(tab):
    groups = defaultdict(list)
    if tab:
        case_index = tab[0].index("Case ID")
        for row in tab[1:]:
            groups[row[case_index]].append(dict(zip(tab[0], row)))
    return groups


def attach(tabs, plans_path: Path = PLAN_PATH, capacity_path: Path = CAPACITY_PATH, *, cases=None):
    plans = load_json(plans_path)
    capacity = load_json(capacity_path).get("cases", {})
    uploads = grouped_rows(tabs["Uploads"])
    evidence = grouped_rows(tabs.get("Incident evidence"))
    priority = tabs["Priority"]
    headers = priority[0][:]
    case_index = headers.index("Case ID")
    status_index = headers.index("Status")
    editor_index = headers.index("Format eligibility") + 1
    priority[0].insert(editor_index, "Editorial review")
    active_cases = [row[case_index] for row in priority[1:] if not row[status_index].startswith("Hold.")]
    deep_cases = set(active_cases[:10])
    challenger_cases = set(active_cases[5:10])
    editorial = [EDITORIAL_HEADER[:]]
    queue = [QUEUE_HEADER[:]]
    timelines = [TIMELINE_HEADER[:]]

    for row in priority[1:]:
        item = dict(zip(headers, row))
        case_id = item["Case ID"]
        row.insert(editor_index, "")
        if case_id not in deep_cases:
            continue
        top_five = len(editorial) <= 5
        case = (cases or {}).get(case_id)
        if case is None:
            case = {
                "id": case_id, "name": item.get("Incident", ""), "status": item["Status"],
                "evidence": [{"label": entry["Evidence"], "url": entry["Public URL or local path"]}
                             for entry in evidence[case_id]],
            }
        matched = {entry["Video ID"] for entry in uploads[case_id]}
        plan = plans.get(case_id)
        summary = review_text(plan, capacity.get(case_id, {}), matched, case_id, review_fingerprint(case, matched))
        status = summary.splitlines()[0]
        ready = status.startswith("Reviewed ")
        if ready:
            missing = missing_sections(plan, challenger_cases, top_five)
            if missing:
                status = "Editorial review incomplete. Missing or invalid " + ", ".join(missing) + "."
                summary = status + "\n" + plan["text"].strip()
                ready = False

        identity = [case_id, item.get("Priority", ""), item.get("Incident", "")]
        queue.append([*identity, item["Format eligibility"], status, *(review_columns(plan) if ready else [""] * 4)])
        if top_five:
            row[editor_index] = summary
            editorial.append([*identity, status, *(editorial_columns(plan) if ready else [""] * 12)])
        if ready:
            for point in plan["timeline"]:
                timelines.append([*identity, point["edit_at"], point["camera"], point["at"],
                                  point["interest"], point["reason"]])

    tabs["Top 5 Editorial"] = editorial
    tabs["Top 10 Deep Review"] = queue
    tabs["Predicted Interest Timeline"] = timelines
    return tabs
