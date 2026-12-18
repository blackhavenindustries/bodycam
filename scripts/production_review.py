"""Validate private production review records and prepare exact-cut Studio queues."""

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from incident_source import source_asset

CUT_SECTIONS = ("timeline", "claims", "privacy", "retention", "independent_review", "issues")
INCIDENT_SECTIONS = ("evidence", "incident_timeline", "early_privacy")
SECTIONS = INCIDENT_SECTIONS + CUT_SECTIONS
OMISSION_CHECKS = (
    "missing_context", "excluded_material", "unsupported_inference", "competing_explanation",
    "privacy_and_harm",
)
RECHECKS = {
    "evidence": ("evidence approval", "claim verification", "chronology and overlap"),
    "incident_timeline": ("evidence approval", "chronology and overlap", "affected cuts and omitted context"),
    "early_privacy": ("early privacy inventory", "all affected visual and audio uses", "artwork treatments"),
    "timeline": ("storyboard and creative approval", "render and technical QA", "captions and sync", "retention and independent omissions review"),
    "claims": ("evidence approval", "claim verification", "YouTube and written reporting comparisons"),
    "privacy": ("early privacy inventory", "all affected visual and audio uses", "artwork treatments"),
    "retention": ("before-and-after retention critique",),
    "independent_review": ("independent omissions review",),
    "issues": ("Studio issue reconciliation",),
    "video": ("render and technical QA", "captions and sync", "bound artwork and companions"),
    "artwork": ("cover and gallery inventory", "affected cut and artwork review"),
    "editor": ("verify independent omissions reviewer identity",),
    "sound": ("full playback with sound", "dialogue context and intelligibility", "captions and sync", "audio privacy"),
    "captions": ("caption wording against source", "caption timing and sync", "caption privacy"),
    "identity": ("fresh Studio draft and manifest",),
}
FORMAL = ("Studio full playback with sound", "Stage 4.5 exact video and artwork or explicit current Studio override", "independent legal-risk review", "independent fact review with comparisons", "independent editorial review", "human delivery approvals")


def read_record(path, sections, contents=None):
    if contents is None:
        contents = path.read_bytes()
    data = json.loads(contents.decode("utf-8-sig"))
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError(f"Expected schema 1 in {path}")
    for section in sections:
        if not isinstance(data.get(section), list) or not all(isinstance(row, dict) for row in data[section]):
            raise ValueError(f"{section} must be an array of objects")
        keys = [row.get("id") for row in data[section]]
        if not all(filled(key) for key in keys) or len(set(keys)) != len(keys):
            raise ValueError(f"{section} rows require unique nonblank IDs")
    return data


def read_incident(path, contents=None):
    data = read_record(path, INCIDENT_SECTIONS, contents)
    if not filled(data.get("incident_id")):
        raise ValueError("Missing incident ID")
    return data


def read_pack(folder):
    data = read_record(folder / "review.json", CUT_SECTIONS)
    for field in ("cut_id", "revision", "incident"):
        if not filled(data.get(field)):
            raise ValueError(f"Missing {field}")
    if data.get("kind") not in ("documentary", "short"):
        raise ValueError("kind must be documentary or short")
    if any(section in data for section in INCIDENT_SECTIONS):
        raise ValueError("Store shared evidence, chronology and early privacy in the incident record")
    incident_file = (folder / data["incident"]).resolve()
    contents = incident_file.read_bytes()
    incident = read_incident(incident_file, contents)
    data["incident_sha256"] = hashlib.sha256(contents).hexdigest()
    data["incident_id"] = incident["incident_id"]
    data["incident_path"] = incident_file
    for section in INCIDENT_SECTIONS:
        data[section] = incident[section]
    return data


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def interval(value):
    return (
        isinstance(value, list) and len(value) == 2
        and all(type(point) in (int, float) and math.isfinite(point) for point in value)
        and 0 <= value[0] < value[1]
    )


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, result):
    payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if path is None:
        print(payload, end="")
        return
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def init_record(path, data, sections):
    path.parent.mkdir(parents=True, exist_ok=True)
    data.update({section: [] for section in sections})
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(data, indent=2) + "\n")


def init_pack(folder, cut_id, revision, kind, incident_path):
    if not filled(cut_id) or not filled(revision):
        raise ValueError("Cut ID and revision are required")
    read_incident(incident_path)
    try:
        locator = os.path.relpath(incident_path.resolve(), folder.resolve())
    except ValueError:
        locator = str(incident_path.resolve())
    init_record(folder / "review.json", {
        "schema": 1, "cut_id": cut_id, "revision": revision, "kind": kind, "editor": "", "incident": locator,
    }, CUT_SECTIONS)


def within(inner, outer):
    return interval(inner) and interval(outer) and outer[0] <= inner[0] < inner[1] <= outer[1]


def issue(issue_id, topic, text, correction, persona, evidence=(), edit=None):
    start, end = edit if interval(edit) else (None, None)
    return {
        "id": issue_id, "time": start, "end": end, "topic": topic, "text": text,
        "persona": persona, "evidence": "\n".join(evidence), "correction": correction, "status": "Needs human attention",
    }


def inspect(data, video_hash, artwork):
    issues = []
    evidence = {}
    timeline = {}
    ids = set()

    def add(issue_id, topic, text, correction, persona, refs=(), edit=None, segment=None):
        if issue_id in ids:
            raise ValueError(f"Duplicate queue ID {issue_id}")
        ids.add(issue_id)
        descriptions = [f"{key}: {evidence[key]['reference']} — {evidence[key]['observation']}" for key in refs]
        cue = issue(issue_id, topic, text, correction, persona, descriptions, edit)
        if segment and filled(segment.get("camera")) and interval(segment.get("camera_source")):
            cue["source"] = segment["camera"]
            cue["source_time"], cue["source_end"] = segment["camera_source"]
        issues.append(cue)

    def refs(row):
        values = row.get("evidence")
        if isinstance(values, list):
            return [key for key in values if filled(key) and key in evidence]
        return []

    def valid_refs(row):
        values = row.get("evidence")
        return bool(refs(row)) and len(refs(row)) == len(values)

    for row in data["evidence"]:
        key = row["id"]
        if not all(filled(row.get(field)) for field in ("reference", "observation")):
            add(f"evidence/{key}", "evidence", f"Evidence {key} lacks a reference or observation.",
                "Record a precise primary locator and what it supports.", "Evidence reviewer")
            continue
        evidence[key] = row

    moments = {}
    candidates = {}
    if not data["incident_timeline"]:
        add("missing/incident_timeline", "timeline", "No shared incident moments are mapped.",
            "Map the authorized recordings and verify chronology and overlap before editorial selection.", "Footage reviewer")
    for row in data["incident_timeline"]:
        key = row["id"]
        recordings = row.get("recordings")
        if (
            not filled(row.get("description"))
            or not filled(row.get("chronology"))
            or not valid_refs(row)
            or not isinstance(recordings, dict) or not recordings
            or not all(filled(camera) and isinstance(mapping, dict)
                       and interval(mapping.get("source")) and interval(mapping.get("camera_source"))
                       for camera, mapping in recordings.items())
        ):
            add(f"incident_timeline/{key}", "timeline", f"Incident moment {key} lacks a verified source mapping.",
                "Record chronology, observations, evidence and canonical and camera-local time for each recording.", "Footage reviewer", refs(row))
            continue
        moments[key] = row
        candidates[key] = set()
    privacy_covered = set()
    for row in data["early_privacy"]:
        key = row["id"]
        moment = row.get("moment")
        if (
            not filled(moment) or moment not in moments
            or row.get("kind") not in ("visual", "audio", "none_observed")
            or not filled(row.get("candidate"))
            or not filled(row.get("planned_treatment"))
            or not valid_refs(row)
        ):
            add(f"early_privacy/{key}", "privacy", f"Early privacy record {key} is incomplete.",
                "Document the candidate or negative finding, supporting evidence and planned treatment before rendering.", "Privacy reviewer", refs(row))
            continue
        privacy_covered.add(moment)
        if row["kind"] != "none_observed":
            candidates[moment].add(key)
    for moment in sorted(moments.keys() - privacy_covered):
        add(f"early_privacy/{moment}/missing", "privacy", f"No early privacy record for incident moment {moment}.",
            "Inspect the authorized material for visual and audio privacy candidates.", "Privacy reviewer", refs(moments[moment]))

    previous_end = 0
    for row in data["timeline"]:
        key = row["id"]
        timeline[key] = row
        edit = row.get("edit")
        if not interval(edit) or not math.isclose(edit[0], previous_end, rel_tol=0, abs_tol=1e-6):
            add(f"timeline/{key}/edit", "timeline", f"Edit mapping at {key} is invalid, out of sequence or has a gap.",
                "Map the complete edit in order.", "Footage reviewer", refs(row), edit, row)
        if interval(edit):
            previous_end = edit[1]
        if (row.get("type") == "disclaimer" and data["kind"] == "documentary"
                and len(data["timeline"]) > 1 and row is data["timeline"][-1] and interval(edit)
                and math.isclose(edit[1] - edit[0], 12, rel_tol=0, abs_tol=1e-6)):
            continue
        moment = moments.get(str(row.get("moment")), {})
        recording = moment.get("recordings", {}).get(str(row.get("camera")), {})
        asset = source_asset(row.get("asset"))
        if (
            row.get("type") != "footage" or asset is None
            or ("asset" in recording and asset != source_asset(recording["asset"]))
            or not moment or not filled(row.get("camera"))
            or not within(row.get("source"), recording.get("source"))
            or not within(row.get("camera_source"), recording.get("camera_source"))
            or not valid_refs(row)
            or row.get("use") not in ("primary", "alternate", "repeat")
        ):
            add(f"timeline/{key}/source", "timeline", f"Source mapping needs evidence at {key}.",
                "Link the incident moment and record corresponding canonical and camera-local times, evidence and footage use.", "Footage reviewer", refs(row), edit, row)
        if moment and moment["id"] not in privacy_covered:
            add(f"timeline/{key}/privacy", "privacy", "The source moment has no early privacy inventory.",
                "Inspect the source moment, then check the treatment in this use.", "Privacy reviewer", refs(row), edit, row)

    groups = {}
    for row in data["timeline"]:
        moment = row.get("moment")
        if filled(moment) and moment in moments:
            groups.setdefault(moment, []).append(row)
    for moment, rows in groups.items():
        if sum(row.get("use") == "primary" for row in rows) != 1 or rows[0].get("use") != "primary":
            add(f"overlap/{moment}", "overlap", f"Moment {moment} lacks a clear first use.",
                "Mark the first use primary and identify later uses as alternate or repeat.", "Footage reviewer",
                refs(rows[0]), rows[0].get("edit"), rows[0])

    checked_privacy = set()
    checked_artwork = set()
    for section, topic, persona, correction in (
        ("claims", "claim", "Evidence reviewer", "Check the primary evidence against the exact on-screen or spoken wording. Mark unknown dialogue [unclear] and preserve surrounding context."),
        ("privacy", "privacy", "Privacy reviewer", "Verify the candidate and protections across every related use and artwork item. Keep the finding open until reviewed."),
        ("retention", "retention", "Creative reviewer", "Document the baseline, proposed change, viewer benefit and any context lost, then verify the result against the latest cut."),
        ("independent_review", "omissions", "Independent reviewer", "Review the exact cut in a fresh context, check primary evidence and record the possible omission or the basis for the finding."),
    ):
        if not data[section]:
            add(f"missing/{section}", topic, f"No {section.replace('_', ' ')} records are available.",
                correction, persona)
        for row in data[section]:
            segment = timeline.get(str(row.get("segment")), {})
            edit = segment.get("edit")
            key = row["id"]
            if section == "claims":
                ready = (
                    filled(row.get("wording")) and valid_refs(row)
                    and (bool(segment) or filled(row.get("surface")))
                    and row.get("status") in ("supported", "attributed", "none_observed")
                    and (
                        row.get("category") != "court_disposition"
                        or (row.get("status") == "supported" and any(evidence[ref].get("type") == "court_record" for ref in refs(row)))
                    )
                )
                report = row.get("wording")
            elif section == "privacy":
                ready = (
                    filled(row.get("candidate")) and valid_refs(row)
                    and (bool(segment) or filled(row.get("surface")))
                    and filled(row.get("treatment")) and row.get("status") in ("checked", "none_observed")
                    and video_hash is not None and row.get("sha256") == video_hash
                )
                if ready and segment and row.get("status") == "checked" and filled(row.get("candidate_id")):
                    checked_privacy.add((segment["id"], row["candidate_id"]))
                if ready and filled(row.get("artwork_sha256")):
                    checked_artwork.add(row["artwork_sha256"])
                report = row.get("candidate")
            elif section == "retention":
                ready = (
                    bool(segment) and valid_refs(row) and all(filled(row.get(field)) for field in
                        ("before", "after", "viewer_effect", "context_tradeoff"))
                    and filled(row.get("baseline_reference")) and interval(row.get("baseline_edit"))
                    and within(row.get("after_edit"), edit)
                    and video_hash is not None and row.get("sha256") == video_hash
                )
                report = row.get("after")
            else:
                ready = (
                    row.get("check") in OMISSION_CHECKS and valid_refs(row)
                    and filled(row.get("method"))
                    and filled(data.get("editor")) and filled(row.get("reviewer"))
                    and row["reviewer"].strip().casefold() != data["editor"].strip().casefold()
                    and row.get("fresh_context") is True and filled(row.get("finding"))
                    and row.get("disposition") in ("clear", "resolved")
                    and (row.get("disposition") != "resolved" or filled(row.get("resolution")))
                    and video_hash is not None and row.get("sha256") == video_hash
                )
                report = row.get("finding")
            if not ready:
                add(f"{section}/{key}", topic, report if filled(report) else f"Review {key} is incomplete.",
                    correction, persona, refs(row),
                    row.get("after_edit", edit) if section == "retention" else row.get("edit", edit), segment)

    for moment, rows in groups.items():
        for row in rows:
            for candidate in sorted(candidates[moment]):
                if (row["id"], candidate) not in checked_privacy:
                    add(f"privacy/{row['id']}/{candidate}", "privacy",
                        f"Early privacy candidate {candidate} lacks an exact-cut check for {row['id']}.",
                        "Check privacy treatment or confirm exclusion in this use.", "Privacy reviewer",
                        refs(row), row.get("edit"), row)

    covered = {
        row["check"] for row in data["independent_review"] if row.get("check") in OMISSION_CHECKS
    }
    for check in OMISSION_CHECKS:
        if check not in covered:
            add(f"omissions/{check}", "omissions", f"No independent check for {check.replace('_', ' ')}.",
                "Record the reviewer, exact hash, primary evidence and disposition.", "Independent reviewer")

    if not timeline:
        add("missing/timeline", "timeline", "No edit segments are mapped.",
            "Map this cut to the authorized source with separate editorial and source times.", "Footage reviewer")
    if not artwork:
        add("missing/artwork", "artwork", "No cover or gallery artwork was supplied.",
            "Reconcile the Studio inventory and bind each actual artwork file before formal review.", "Production coordinator")
    for index, (path, digest) in enumerate(artwork.items(), 1):
        if digest not in checked_artwork:
            add(f"artwork/{index}", "artwork", f"No privacy check is bound to {Path(path).name}.",
                "Inspect the exact artwork for visual privacy and record the file hash.", "Privacy reviewer")

    for row in data["issues"]:
        key = row["id"]
        if not all(filled(row.get(field)) for field in ("topic", "text", "correction", "persona")):
            raise ValueError(f"Issue {key} requires topic, text, correction and persona")
        if row.get("edit") is not None and not interval(row["edit"]):
            raise ValueError(f"Issue {key} requires a valid edit range")
        if row.get("evidence") and not valid_refs(row):
            raise ValueError(f"Issue {key} references unknown evidence")
        segment = timeline.get(str(row.get("segment")), {})
        add(f"finding/{key}", row["topic"], row["text"], row["correction"], row["persona"],
            refs(row), row.get("edit", segment.get("edit")), segment)

    issues.sort(key=lambda row: (row["time"] is None, row["time"] or 0, row["id"]))
    return issues


def asset_hashes(paths):
    return {str(path.resolve()): sha256(path) for path in paths}


def inventory_identity(inventory):
    return sorted((Path(path).name, digest) for path, digest in (inventory or {}).items())


def compare(previous, current, previous_hash, current_hash, old_artwork, new_artwork, restored=False,
            *, previous_sound=None, sound=None, previous_captions=None, captions=None):
    if previous["cut_id"] != current["cut_id"] or previous["kind"] != current["kind"]:
        raise ValueError("Revision comparison requires the same cut ID and kind")
    if previous["incident_id"] != current["incident_id"]:
        raise ValueError("Revision comparison requires the same incident ID")
    if previous["revision"] == current["revision"]:
        raise ValueError("Revision comparison requires two distinct revision IDs")
    changed = {}
    for section in SECTIONS:
        old = {row["id"]: row for row in previous[section]}
        new = {row["id"]: row for row in current[section]}
        keys = [key for key in sorted(old.keys() | new.keys()) if old.get(key) != new.get(key)]
        if section in ("timeline", "incident_timeline"):
            old_positions = {key: index for index, key in enumerate(old)}
            keys = sorted(set(keys) | {key for index, key in enumerate(new) if old_positions.get(key) != index})
        if keys:
            changed[section] = keys
    if previous.get("editor") != current.get("editor"):
        changed["editor"] = "changed"
    if previous_hash != current_hash or previous_hash is None or current_hash is None:
        changed["video"] = "changed" if previous_hash and current_hash else "identity unverified"
        changed["sound"] = "embedded audio requires verification"
    if previous_sound != sound:
        changed["sound"] = "sound input changed"
    if inventory_identity(previous_captions) != inventory_identity(captions):
        changed["captions"] = "caption companion changed"
    if inventory_identity(old_artwork) != inventory_identity(new_artwork) or not old_artwork or not new_artwork:
        changed["artwork"] = "changed" if old_artwork and new_artwork else "inventory unverified"
    changed["identity"] = "restored revision" if restored else "new revision"
    steps = [step for category in changed for step in RECHECKS[category]]
    return {
        "cut_id": current["cut_id"], "previous_revision": previous["revision"], "revision": current["revision"],
        "previous_sha256": previous_hash, "sha256": current_hash, "changed": changed,
        "previous_incident_sha256": previous["incident_sha256"], "incident_sha256": current["incident_sha256"],
        "previous_artwork_sha256": old_artwork, "artwork_sha256": new_artwork,
        "previous_sound_sha256": previous_sound, "sound_sha256": sound,
        "previous_captions_sha256": previous_captions, "captions_sha256": captions,
        "recheck": list(dict.fromkeys(steps + list(FORMAL))),
    }


def report(data, video_hash, artwork, duration=None):
    findings = inspect(data, video_hash, artwork)
    if duration is not None and data["timeline"]:
        last = data["timeline"][-1].get("edit")
        if not interval(last) or not math.isclose(last[1], duration, rel_tol=0, abs_tol=1e-6):
            findings.append(issue("timeline/duration", "timeline", "Edit map duration differs from Studio.",
                                  "Reconcile the complete edit against the exact export.", "Footage reviewer"))
    timed = []
    untimed = []
    for finding in findings:
        inside_cut = finding["time"] is not None and (
            duration is None or finding["end"] <= duration
        )
        (timed if inside_cut else untimed).append(finding)
    return {
        "incident_id": data["incident_id"], "incident_sha256": data["incident_sha256"],
        "cut_id": data["cut_id"], "revision": data["revision"], "sha256": video_hash,
        "artwork_sha256": artwork, "issues": timed, "untimed_issues": untimed,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    incident = sub.add_parser("init-incident")
    incident.add_argument("incident", type=Path)
    incident.add_argument("--incident-id", required=True)
    init = sub.add_parser("init")
    init.add_argument("pack", type=Path)
    init.add_argument("--incident", required=True, type=Path)
    init.add_argument("--cut-id", required=True)
    init.add_argument("--revision", required=True)
    init.add_argument("--kind", required=True, choices=("documentary", "short"))
    for name in ("audit", "assess"):
        command = sub.add_parser(name)
        command.add_argument("pack", type=Path)
        command.add_argument("--video", type=Path, required=name == "audit")
        command.add_argument("--artwork", type=Path, action="append", default=[])
        command.add_argument("--duration", type=float, help="Exact Studio playback duration in seconds")
        command.add_argument("--output", type=Path)
    recheck = sub.add_parser("recheck")
    for argument in ("previous_pack", "current_pack"):
        recheck.add_argument(argument, type=Path)
    for argument in ("--previous-video", "--video", "--previous-sound", "--sound", "--output"):
        recheck.add_argument(argument, type=Path)
    for argument in ("--previous-artwork", "--artwork", "--previous-captions", "--captions"):
        recheck.add_argument(argument, type=Path, action="append", default=[])
    recheck.add_argument("--restored", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "init-incident":
            if not filled(args.incident_id):
                raise ValueError("Incident ID is required")
            init_record(args.incident, {"schema": 1, "incident_id": args.incident_id}, INCIDENT_SECTIONS)
            return 0
        if args.command == "init":
            init_pack(args.pack, args.cut_id, args.revision, args.kind, args.incident)
            return 0
        packs = [
            (folder, read_pack(folder))
            for name in ("pack", "previous_pack", "current_pack")
            if (folder := getattr(args, name, None)) is not None
        ]
        if args.output:
            inputs = [getattr(args, name, None) for name in ("video", "previous_video", "sound", "previous_sound")]
            for name in ("artwork", "previous_artwork", "captions", "previous_captions"):
                inputs.extend(getattr(args, name, []))
            for folder, data in packs:
                inputs.extend((folder / "review.json", data["incident_path"]))
            if any(path and path.resolve() == args.output.resolve() for path in inputs):
                raise ValueError("Output must differ from every input file")
        if args.command in ("audit", "assess"):
            if args.duration is not None and (not math.isfinite(args.duration) or args.duration <= 0):
                raise ValueError("Duration must be finite and positive")
            result = report(
                packs[0][1], sha256(args.video) if args.video else None,
                asset_hashes(args.artwork), args.duration,
            )
        else:
            result = compare(
                packs[0][1], packs[1][1],
                sha256(args.previous_video) if args.previous_video else None,
                sha256(args.video) if args.video else None,
                asset_hashes(args.previous_artwork), asset_hashes(args.artwork), args.restored,
                previous_sound=sha256(args.previous_sound) if args.previous_sound else None,
                sound=sha256(args.sound) if args.sound else None,
                previous_captions=asset_hashes(args.previous_captions), captions=asset_hashes(args.captions),
            )
        write_json(args.output, result)
    except (OSError, ValueError, KeyError) as error:
        print(f"Production review: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
