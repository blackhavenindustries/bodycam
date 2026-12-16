"""Review private, manually exported post-publication analytics offline."""

import argparse
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path


CHECKPOINTS = {"24h": 24, "72h": 72, "7d": 168, "28d": 672}
PLATFORMS = {"YouTube", "TikTok", "Instagram", "Rumble"}
FORMATS = {"long-form", "short-form"}
METRICS = {
    "views", "impressions", "ctr", "reach", "hook", "retention",
    "watch_time", "average_view_duration", "comments", "packaging_test",
}
CLASSIFICATIONS = {
    "Established rule", "Validated learning", "Experiment", "Rejected approach",
    "Case-specific",
}
OBSERVATION_KINDS = {
    "audience_context", "comment_theme", "distribution_context", "hook",
    "retention", "packaging_test", "package_change",
}
REVIEW_DECISIONS = {"approved", "deferred", "rejected"}
UNITS = {"count", "percent", "seconds", "minutes", "hours"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def field(record, key):
    value = record.get(key)
    require(isinstance(value, str) and value.strip(), f"{key} must be a non-empty string")
    return value


def timestamp(value):
    require(isinstance(value, str), "timestamp must be a string")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(result.utcoffset() is not None, f"timestamp needs a UTC offset: {value}")
    return result.astimezone(timezone.utc)


def records(document, key):
    value = document.get(key, [])
    require(isinstance(value, list) and all(isinstance(item, dict) for item in value),
            f"{key} must be an array of objects")
    return value


def unique(index, key, value):
    require(key not in index, f"duplicate identifier: {key}")
    index[key] = value


def metric_index(snapshot):
    metrics = {}
    for metric in records(snapshot, "metrics"):
        name = field(metric, "name")
        unit = field(metric, "unit")
        definition = field(metric, "definition")
        require(name in METRICS and unit in UNITS, f"unsupported metric or unit: {name}/{unit}")
        value = metric.get("value")
        require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
                f"{name} must have a finite, nonnegative value")
        require(unit != "percent" or name == "retention" or value <= 100,
                f"{name} percent cannot exceed 100")
        require(unit != "count" or value == int(value), f"{name} count must be an integer")
        unique(metrics, (name, definition, unit), value)
    return metrics


def reviews(document, as_of):
    require(isinstance(document, dict), "input must be a JSON object")
    publications = {}
    snapshots = {}
    snapshot_keys = {}
    suggestions = {}
    for publication in records(document, "publications"):
        publication_id = field(publication, "id")
        unique(publications, publication_id, publication)
        require(field(publication, "platform") in PLATFORMS, f"unsupported platform: {publication_id}")
        require(field(publication, "format") in FORMATS, f"unsupported format: {publication_id}")
        field(publication, "asset_revision")
        field(publication, "package_revision")
        field(publication, "cohort")
        timestamp(publication.get("published_at"))
    for snapshot in records(document, "snapshots"):
        snapshot_id = field(snapshot, "id")
        publication_id = field(snapshot, "publication_id")
        require(publication_id in publications, f"unknown publication: {publication_id}")
        publication = publications[publication_id]
        checkpoint = field(snapshot, "checkpoint")
        require(checkpoint in CHECKPOINTS, f"unsupported checkpoint: {checkpoint}")
        field(snapshot, "source")
        published = timestamp(publication["published_at"])
        due = published + timedelta(hours=CHECKPOINTS[checkpoint])
        observed = timestamp(snapshot.get("observed_at"))
        coverage_start = timestamp(snapshot.get("coverage_start"))
        covered = timestamp(snapshot.get("coverage_end"))
        require(coverage_start == published, f"{snapshot_id} requires lifetime coverage starting at publication")
        require(published < covered <= observed and observed >= due,
                f"{snapshot_id} requires post-publication coverage and observation at or after its checkpoint")
        require(covered >= due, f"{snapshot_id} has incomplete checkpoint coverage")
        metric_index(snapshot)
        for note in records(snapshot, "observations"):
            require(field(note, "kind") in OBSERVATION_KINDS, f"{snapshot_id} has unsupported observation")
            field(note, "summary")
            field(note, "sample")
        require(snapshot.get("metrics") or snapshot.get("observations"),
                f"{snapshot_id} requires metrics or qualitative observations")
        unique(snapshot_keys, (publication_id, checkpoint), snapshot_id)
        unique(snapshots, snapshot_id, snapshot)
    for suggestion in records(document, "recommendations"):
        suggestion_id = field(suggestion, "id")
        unique(suggestions, suggestion_id, suggestion)
        require(field(suggestion, "classification") in CLASSIFICATIONS,
                f"unsupported classification: {suggestion_id}")
        for key in ("finding", "action", "playbook_target", "limitations"):
            field(suggestion, key)
        evidence = suggestion.get("snapshot_ids")
        require(isinstance(evidence, list) and evidence and
                all(isinstance(item, str) and item in snapshots for item in evidence),
                f"{suggestion_id} requires existing snapshot IDs")
        require(len(evidence) == len(set(evidence)), f"{suggestion_id} repeats snapshot IDs")
        if "follow_up" in suggestion:
            field(suggestion, "follow_up")
        if "review" in suggestion:
            review = suggestion["review"]
            require(isinstance(review, dict), f"{suggestion_id} review must be an object")
            require(field(review, "decision") in REVIEW_DECISIONS,
                    f"{suggestion_id} has an unsupported review decision")
            for key in ("reviewer", "rationale"):
                field(review, key)
            reviewed_at = timestamp(review.get("reviewed_at"))
            require(all(timestamp(snapshots[item]["observed_at"]) <= reviewed_at for item in evidence),
                    f"{suggestion_id} was reviewed before its evidence was available")
    snapshot_keys = {
        key: snapshot_id for key, snapshot_id in snapshot_keys.items()
        if timestamp(snapshots[snapshot_id]["observed_at"]) <= as_of
    }
    schedule = []
    visible_publications = []
    for publication_id, publication in publications.items():
        published = timestamp(publication["published_at"])
        if published > as_of:
            continue
        visible_publications.append(publication)
        for checkpoint, hours in CHECKPOINTS.items():
            due = published + timedelta(hours=hours)
            snapshot_id = snapshot_keys.get((publication_id, checkpoint))
            status = "upcoming" if as_of < due else "due"
            if snapshot_id:
                covered = timestamp(snapshots[snapshot_id]["coverage_end"])
                status = "captured" if covered == due else "captured_with_extended_window"
            schedule.append({"publication_id": publication_id, "checkpoint": checkpoint,
                             "due_at": due.isoformat(), "status": status, "snapshot_id": snapshot_id})
    visible_ids = set(snapshot_keys.values())
    visible = {snapshot_id: snapshots[snapshot_id] for snapshot_id in snapshot_keys.values()}
    return {
        "as_of": as_of.isoformat(),
        "publications": visible_publications,
        "schedule": schedule,
        "snapshots": list(visible.values()),
        "comparisons": comparisons(schedule, publications, visible),
        "playbook_recommendations": [
            visible_recommendation(item, as_of)
            for item in suggestions.values() if set(item["snapshot_ids"]) <= visible_ids
        ],
    }


def visible_recommendation(suggestion, as_of):
    result = suggestion.copy()
    review = result.get("review")
    if review and timestamp(review["reviewed_at"]) > as_of:
        del result["review"]
    return result


def comparisons(schedule, publications, snapshots):
    """Only compare matched cumulative coverage and identical metric definitions."""
    cohorts = {}
    for row in schedule:
        if row["status"] != "captured":
            continue
        publication = publications[row["publication_id"]]
        group = (publication["platform"], publication["format"], publication["cohort"], row["checkpoint"])
        snapshot = snapshots[row["snapshot_id"]]
        for metric_key, value in metric_index(snapshot).items():
            cohorts.setdefault((group, metric_key), []).append(
                {"publication_id": publication["id"], "snapshot_id": snapshot["id"], "value": value}
            )
    results = []
    for (group, metric_key), values in cohorts.items():
        if len(values) < 2:
            continue
        platform, format_name, cohort, checkpoint = group
        name, definition, unit = metric_key
        results.append({"platform": platform, "format": format_name, "cohort": cohort,
                        "checkpoint": checkpoint, "metric": name, "definition": definition,
                        "unit": unit, "values": values})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="private JSON manifest containing metric snapshots")
    parser.add_argument("--as-of", help="review time with UTC offset (defaults to current time)")
    args = parser.parse_args()
    try:
        as_of = timestamp(args.as_of) if args.as_of else datetime.now(timezone.utc)
        document = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = reviews(document, as_of)
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(2, f"performance review: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
