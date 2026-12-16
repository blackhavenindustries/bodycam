"""Score ranked sources from private, evidence-bound assessments and matched uploads."""

import csv
import json
import math
from collections import Counter, defaultdict
from statistics import mean

from footage_capacity import WORK
from rank_incidents import RESEARCH, channel_stats, timestamp, upload_format, youtube_id

VERSION = "2.0"
INPUTS_PATH = RESEARCH / "ranking-score-inputs.json"
CAPACITY_PATH = WORK / "capacity.json"
UPLOAD_PATHS = (RESEARCH / "received-uploads.csv", RESEARCH / "ranking-uploads.csv")
CATEGORIES = (
    ("excitement", "Excitement (20)", 20),
    ("hook", "Hook (15)", 15),
    ("retention", "Retention (15)", 15),
    ("differentiation", "Differentiation (10)", 10),
    ("quality", "Quality (10)", 10),
    ("thumbnail", "Thumbnail (5)", 5),
    ("shorts", "Shorts (5)", 5),
)
FORMAT_FACTORS = {
    "Full video • prior cut": 1.0,
    "Full video • likely": 1.0,
    "Shorts first": 0.8,
    "Shorts first • review": 0.8,
    "Shorts only": 0.7,
}
AUDIENCE = "Audience score (100)"
PRODUCTION = "Production priority score (100)"
EXPERIMENT = "Demand (20)"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def shown(value, digits=1):
    return "" if value is None else round(value, digits)


def demand(rows):
    averages = sorted(mean(values) for values in channel_stats(rows).values())
    if len(averages) < 2:
        return None
    typical = math.sqrt(mean(averages) * mean(averages[:-1]))
    # One million typical views reaches the ceiling. Zero observed views is a scored zero.
    return min(20, 20 * math.log10(typical + 1) / 6)


def assessment(case_id, record, capacity):
    if not record:
        return {}, None, "Editorial assessment missing"
    if not isinstance(record, dict):
        raise ValueError(f"Ranking score record for {case_id} must be an object")
    fingerprint = capacity.get("content_fingerprint")
    if not fingerprint or fingerprint != record.get("content") or capacity.get("ambiguous"):
        return {}, None, "Footage fingerprint is stale, missing or ambiguous"
    evidence = record.get("evidence") or {}
    if not isinstance(evidence, dict):
        raise ValueError(f"Ranking score evidence for {case_id} must be an object")
    scores = {}
    for key, _, maximum in CATEGORIES:
        value = record.get(key)
        locator = evidence.get(key)
        if value is not None and (not number(value) or not 0 <= value <= maximum):
            raise ValueError(f"Invalid {key} score for {case_id}")
        if value is not None and isinstance(locator, str) and locator.strip():
            scores[key] = value
    effort = record.get("effort_hours")
    if effort is not None and (not number(effort) or effort < 0):
        raise ValueError(f"Invalid effort_hours for {case_id}")
    locator = evidence.get("effort_hours")
    effort = effort if isinstance(locator, str) and locator.strip() else None
    return scores, effort, ""


def history_by_video(paths, matched_ids):
    observations = defaultdict(dict)
    for path in paths:
        if not path.is_file():
            continue
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("platform", "").strip().casefold() != "youtube":
                    continue
                video_id = youtube_id(row.get("source_url", ""))
                if video_id not in matched_ids:
                    continue
                try:
                    observed = timestamp(row["date"])
                    excluded = row.get("notes", "").strip().casefold() == "exclude"
                    views = None if excluded else int(row["views"])
                except (ValueError, TypeError):
                    continue
                if views is None or views >= 0:
                    observations[video_id][observed] = views
    return observations


def snapshot_metrics(row, snapshots):
    observed = row["observed"]
    try:
        published = timestamp(row.get("published", ""))
    except (ValueError, TypeError):
        published = None
    age = (observed - published).total_seconds() / 86400 if published else None
    age = age if age is not None and age >= 0 else None
    velocity = row["views"] / max(1, age) if age is not None else None
    older = sorted(
        ((stamp, views) for stamp, views in snapshots.items()
         if stamp <= observed and (published is None or stamp >= published)), reverse=True
    )
    # An exclusion removes the earlier comparison window even if a later row reinstated the match.
    usable = []
    previous_bound = observed
    for stamp, views in older:
        if views is None:
            break
        gap = (previous_bound - stamp).total_seconds() / 86400
        if gap >= 1:
            usable.append((stamp, views, gap))
            previous_bound = stamp
        if len(usable) == 2:
            break
    recent = None
    momentum = None
    if usable:
        _, last_views, days = usable[0]
        if days <= 30 and row["views"] >= last_views:
            recent = (row["views"] - last_views) / days
            if len(usable) == 2:
                _, earlier_views, earlier_days = usable[1]
                if earlier_days <= 30 and last_views >= earlier_views:
                    momentum = recent - (last_views - earlier_views) / earlier_days
    return age, velocity, recent, momentum


def baseline_index(records):
    index = defaultdict(list)
    for row in records:
        key = (row.get("channel_id"), str(row.get("format", "")).strip().casefold())
        median = row.get("median_views")
        sample = row.get("sample_size")
        evidence = row.get("evidence")
        if (not key[0] or not key[1] or not number(median) or median <= 0
                or not isinstance(sample, int) or isinstance(sample, bool) or sample < 3
                or not isinstance(evidence, str) or not evidence.strip()):
            raise ValueError("Invalid comparable-channel baseline")
        for bound in ("min_age_days", "max_age_days"):
            if bound in row and (not number(row[bound]) or row[bound] < 0):
                raise ValueError(f"Invalid channel baseline {bound}")
        if row.get("min_age_days", 0) > row.get("max_age_days", math.inf):
            raise ValueError("Reversed channel baseline age range")
        index[key].append((timestamp(row["observed"]), row))
    return index


def comparable(row, fmt, age, baselines):
    if fmt == "Unknown":
        return None
    candidates = []
    for observed, baseline in baselines[(row.get("channel_id"), fmt.casefold())]:
        has_bounds = "min_age_days" in baseline or "max_age_days" in baseline
        age_matches = not has_bounds or (age is not None and baseline.get("min_age_days", 0)
                                        <= age <= baseline.get("max_age_days", math.inf))
        if observed <= row["observed"] and age_matches:
            candidates.append((observed, baseline))
    return max(candidates, key=lambda value: value[0])[1] if candidates else None


def comparable_format(row):
    explicit = str(row.get("format") or "").strip()
    if explicit and explicit.casefold() not in {"unknown", "format unverified", "format unknown"}:
        return explicit
    return "Shorts" if upload_format(row) == "Shorts" else "Unknown"


def competitor_rows(uploads, paths, baselines, names):
    ids = {row["video_id"] for rows in uploads.values() for row in rows}
    snapshots = history_by_video(paths, ids)
    result = [[
        "Incident", "Case ID", "Video ID", "YouTube URL", "Channel", "Channel ID", "Format",
        "Published", "Observed", "Views", "Age (days)", "Lifetime views/day", "Recent views/day",
        "Momentum (views/day change)", "Comparable channel median", "Relative to median (x)",
        "Baseline sample", "Baseline observed", "Baseline evidence", "Incident format split",
        "Matched uploads published in prior 30 days", "Unknown or invalid publish dates", "Match evidence",
    ]]
    for case_id in sorted(uploads, key=lambda key: (names.get(key, "").casefold(), key)):
        rows = uploads[case_id]
        if not rows:
            continue
        as_of = max(row["observed"] for row in rows)
        recent_supply = 0
        unresolved_dates = 0
        for row in rows:
            try:
                age = (as_of - timestamp(row.get("published", ""))).total_seconds() / 86400
                recent_supply += 0 <= age <= 30
                unresolved_dates += age < 0
            except (ValueError, TypeError):
                unresolved_dates += 1
        formats = Counter(comparable_format(row) for row in rows)
        split = ", ".join(f"{fmt}: {count}" for fmt, count in sorted(formats.items()))
        for row in sorted(rows, key=lambda item: (-item["views"], item["video_id"])):
            fmt = comparable_format(row)
            age, velocity, recent, momentum = snapshot_metrics(row, snapshots[row["video_id"]])
            reference = comparable(row, fmt, age, baselines)
            median = reference["median_views"] if reference else None
            result.append([
                names.get(case_id, row.get("query", "")), case_id, row["video_id"],
                f"https://www.youtube.com/watch?v={row['video_id']}", row["channel"], row.get("channel_id") or "",
                fmt, row.get("published") or "", row["date"], row["views"], shown(age), shown(velocity),
                shown(recent), shown(momentum), shown(median), shown(row["views"] / median, 2) if median else "",
                reference["sample_size"] if reference else "", reference["observed"] if reference else "",
                reference["evidence"] if reference else "", split,
                recent_supply if unresolved_dates < len(rows) else "", unresolved_dates,
                row.get("match_evidence") or "Historical incident match",
            ])
    return result


def apply(tabs, uploads, history, *, upload_paths=None, inputs_path=INPUTS_PATH, capacity_path=CAPACITY_PATH):
    """Update Priority and add scored evidence, competitor observations and the method."""
    inputs = load_json(inputs_path)
    capacity = load_json(capacity_path).get("cases", {})
    assessments = inputs.get("cases", {})
    baselines = baseline_index(inputs.get("channel_baselines", []))
    previous = history[-1]["positions"] if history else {}
    headers, *rows = tabs["Priority"]
    column = {name: idx for idx, name in enumerate(headers)}
    headers[column["Score"]] = "Legacy reach index"
    new_headers = [
        AUDIENCE, PRODUCTION, "Scoring status", "Effort estimate (hours)", EXPERIMENT,
        *[label for _, label, _ in CATEGORIES],
    ]
    headers[column["Case ID"]:column["Case ID"]] = new_headers
    states = []
    names = {}
    panel = [["Case ID", "Incident", "Category", "Maximum", "Points", "Evidence", "Footage fingerprint",
              "Review state", "Scoring version"]]

    for row in rows:
        case_id = row[column["Case ID"]]
        name = row[column["Incident"]]
        names[case_id] = name
        hold = row[column["Status"]].startswith("Hold.")
        fmt = row[column["Format eligibility"]]
        matched = uploads.get(case_id, [])
        reach = demand(matched)
        record = assessments.get(case_id, {})
        source = capacity.get(case_id, {})
        scores, effort, issue = assessment(case_id, record, source)
        audience = reach + sum(scores.values()) if reach is not None and len(scores) == len(CATEGORIES) else None
        factor = FORMAT_FACTORS.get(fmt)
        production = (audience * factor / (1 + effort / 24)
                      if audience is not None and effort is not None and factor is not None and not hold else None)
        missing = [label.split(" (")[0] for key, label, _ in CATEGORIES if key not in scores]
        notes = []
        if issue:
            notes.append(issue)
        elif missing:
            notes.append("Missing " + ", ".join(missing))
        if reach is None:
            notes.append("Demand requires two matched channels")
        if audience is not None and effort is None:
            notes.append("Effort estimate missing")
        if factor is None:
            notes.append("Format needs review")
        if hold:
            notes.append("Production hold")
        score_state = ". ".join(notes) + "." if notes else "Scored from current evidence."
        old_reason = row[column["Why here"]]
        row[column["Why here"]] = f"{old_reason} {score_state}".strip()
        values = [
            shown(audience), shown(production), score_state, shown(effort), shown(reach),
            *[shown(scores.get(key)) for key, _, _ in CATEGORIES],
        ]
        row[column["Case ID"]:column["Case ID"]] = values
        states.append((hold, production, audience, reach, name, case_id, row))
        legacy_evidence = record.get("evidence") or {}
        if not isinstance(legacy_evidence, dict):
            raise ValueError(f"Ranking score evidence for {case_id} must be an object")
        fingerprint = record.get("content", "")
        panel.append([case_id, name, EXPERIMENT, 20, shown(reach),
                      "Matched uploads and equal-channel view distribution" if reach is not None else "",
                      "", "Scored" if reach is not None else "Pending", VERSION])
        for key, label, maximum in CATEGORIES:
            panel.append([
                case_id, name, label, maximum, shown(scores.get(key)), legacy_evidence.get(key, ""),
                fingerprint, "Scored" if key in scores else issue or "Pending evidence", VERSION,
            ])
        panel.append([case_id, name, "Effort estimate (hours)", "", shown(effort),
                      legacy_evidence.get("effort_hours", ""), fingerprint,
                      "Estimated" if effort is not None else issue or "Pending evidence", VERSION])

    def descending(value):
        return -value if value is not None else math.inf

    states.sort(key=lambda item: (
        item[0], descending(item[1]), descending(item[2]), descending(item[3]), item[4].casefold(), item[5],
    ))
    for position, (*_, case_id, row) in enumerate(states, start=1):
        row[column["Priority"]] = position
        prior_index = column["Previous priority"]
        if row[prior_index] != "Baseline":
            row[prior_index] = previous.get(case_id, "New" if previous else "Baseline")
    for row in tabs.get("Provisional and unmatched", [])[1:]:
        h = tabs["Provisional and unmatched"][0]
        case_id = row[h.index("Case or request ID")]
        names.setdefault(case_id, row[h.index("Incident or inventory group")])
    tabs["Priority"][:] = [headers, *(item[-1] for item in states)]
    if not history and "History" in tabs:
        # Replace the transient initial snapshot generated before sorting. Saved history is immutable here.
        previous_rows = tabs["History"]
        if len(previous_rows) > 1:
            at = previous_rows[1][0]
            previous_rows[1:] = [[at, position, item[4], item[5]] for position, item in enumerate(states, 1)]
    tabs["Score evidence"] = panel
    tabs["Competitors"] = competitor_rows(uploads, UPLOAD_PATHS if upload_paths is None else upload_paths, baselines, names)
    tabs["Method"] = [
        ["Field", "Meaning"],
        ["Scoring version", VERSION],
        ["Audience score (100)", "Demand 20, excitement 20, hook 15, retention 15, differentiation 10, quality 10, thumbnail 5 and Shorts 5. All eight must be scored."],
        ["Demand (20)", "Two or more matched channels. Logarithmic scale up to 20 points at one million typical views. Typical views are the geometric mean of the equal-channel mean and the mean without the largest channel."],
        ["Production priority score (100)", "Audience score × format factor ÷ (1 + effort hours ÷ 24). Full video factor 1, Shorts first 0.8, Shorts only 0.7. Requires supported format, effort and an active case."],
        ["Order", "Active first, then holds. Within each, use descending production score, audience score and demand, with blanks last at each step. Ties use incident name and case ID."],
        ["Scoring evidence", "Visible point assignments require case-specific evidence and a matching current footage fingerprint. Effort is an estimate."],
        ["Competitor metrics", "Recent is observed views/day between dated snapshots at most 30 days apart. Momentum is that rate minus the previous observed rate. Median comparisons require a comparable channel and format baseline."],
        ["Saturation signal", "Format counts and the number of matched incident uploads published in the 30 days preceding the latest incident observation. Search coverage limits the count."],
        ["Legacy reach index", "Previous ranking calculation retained for comparison. Current Priority uses version 2.0."],
    ]
    return tabs
