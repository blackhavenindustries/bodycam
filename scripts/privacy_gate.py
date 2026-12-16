"""Check Stage 4.5 records or exact Studio exceptions against the release inventory."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image


CHECKS = {"faces", "plates", "reflections", "tracking", "alternate_replay", "source_context"}
OPTIONAL_CHECKS = {"tracking", "alternate_replay"}
SHA256 = re.compile(r"[0-9a-f]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_object(path):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"{path} has a duplicate JSON key {key!r}")
            result[key] = value
        return result

    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    require(isinstance(data, dict), f"{path} must contain a JSON object")
    return data


def file_path(base, value):
    require(isinstance(value, str) and value.strip(), "Expected a local file path")
    require("://" not in value and not value.startswith(("//", "\\\\")), "Expected a local file path")
    path = (base / value).resolve(strict=True)
    require(path.is_file(), f"{path} is not a file")
    return path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def find_ffprobe():
    directory = Path(__file__).resolve().parents[1] / "tools" / "ffmpeg"
    for name in ("ffprobe.exe", "ffprobe"):
        bundled = sorted(directory.glob(f"*/bin/{name}"))
        if bundled:
            return str(bundled[0])
    return shutil.which("ffprobe") or "ffprobe"


def native_media(path, kind, ffprobe):
    if kind == "artwork":
        with Image.open(path) as artwork:
            require(getattr(artwork, "n_frames", 1) == 1, "Artwork must contain exactly one frame")
            artwork.verify()
        with Image.open(path) as artwork:
            artwork.load()
            return (*artwork.size, 1)

    probe = subprocess.run(
        [ffprobe, "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v",
         "-count_frames", "-show_frames",
         "-show_entries", "stream=width,height,nb_read_frames:frame=width,height",
         "-of", "json", str(path)],
        capture_output=True, encoding="utf-8", errors="replace", check=False,
    )
    require(probe.returncode == 0 and not probe.stderr.strip(), f"FFprobe decode failed for {path}")
    data = json.loads(probe.stdout)
    streams = data.get("streams", [])
    frames = data.get("frames", [])
    require(len(streams) == 1 and frames, "Expected exactly one decodable video stream")
    stream = streams[0]
    width, height = stream.get("width"), stream.get("height")
    require(isinstance(width, int) and width > 0 and isinstance(height, int) and height > 0,
            "Video stream has invalid native dimensions")
    require(stream.get("nb_read_frames") == str(len(frames)), "FFprobe frame counts disagree")
    require(all((frame.get("width"), frame.get("height")) == (width, height) for frame in frames),
            "Decoded frames do not all have the same native dimensions")
    return width, height, len(frames)


def check_coverage(review, width, height, frames):
    require(type(review.get("width")) is int and review["width"] == width
            and type(review.get("height")) is int and review["height"] == height,
            f"Expected review at native dimensions {width}x{height}")
    coverage = review.get("coverage")
    require(isinstance(coverage, list) and coverage, "Missing native frame coverage")
    next_frame = 0
    for interval in coverage:
        require(isinstance(interval, dict), "Invalid frame range")
        first, last = interval.get("first_frame"), interval.get("last_frame")
        require(type(first) is int and type(last) is int and first == next_frame and first <= last < frames,
                f"Invalid or noncontiguous frame coverage at native frame {next_frame}")
        next_frame = last + 1
    require(next_frame == frames, f"Frame coverage stops before native frame {frames - 1}")


def review_evidence(review, records_dir, excluded_paths):
    reviewer = review.get("reviewer")
    require(isinstance(reviewer, str) and reviewer.strip(), "Missing reviewer identity")
    require(review.get("open_findings") == [], "Review has open or undocumented findings")
    checks = review.get("checks")
    require(isinstance(checks, dict) and set(checks) == CHECKS, "Incomplete privacy checks")
    for key, value in checks.items():
        require(value == "clear" or (key in OPTIONAL_CHECKS and value == "not_applicable"),
                f"Privacy check {key} did not clear")
    evidence = file_path(records_dir, review.get("evidence_path"))
    require(evidence not in excluded_paths, "Evidence must be a separate private note")
    notes = evidence.read_text(encoding="utf-8-sig").strip()
    require(notes and re.search(r"\w", notes), "Evidence note is empty")
    return " ".join(reviewer.split()).casefold(), evidence, " ".join(notes.split()).casefold()


def artwork_bindings(manifest, inventory):
    privacy = manifest.get("privacy_review", {})
    require(isinstance(privacy, dict), "Invalid privacy review configuration")
    bindings = privacy.get("artwork", {})
    require(isinstance(bindings, dict), "Invalid artwork bindings")
    bound = {}
    for video_id, entry in bindings.items():
        require(video_id in inventory and inventory[video_id][1] == "video",
                f"{video_id}: artwork binding must identify an inventoried video")
        if entry is None:
            continue
        require(isinstance(entry, dict) and isinstance(entry.get("gallery"), list) and entry["gallery"],
                f"{video_id}: invalid artwork binding")
        artwork = [entry.get("cover"), *entry["gallery"]]
        require(all(isinstance(item, str) and item in inventory and inventory[item][1] == "artwork"
                    for item in artwork), f"{video_id}: bound artwork absent from manifest")
        bound[video_id] = set(artwork)
    return bound


def review_scope(manifest_path, manifest, inventory, selected_cut_ids):
    if not selected_cut_ids and "privacy_review" not in manifest:
        return set(inventory), {}, set()

    from studio_decisions import cut_ids, overrides

    artwork = artwork_bindings(manifest, inventory)
    videos = {asset_id for asset_id, (_, kind, _) in inventory.items() if kind == "video"}
    scope = set(inventory)
    if selected_cut_ids:
        mapped = cut_ids(manifest)
        videos = {asset_id for asset_id in videos if mapped.get(asset_id) in selected_cut_ids}
        require({mapped[asset_id] for asset_id in videos} == set(selected_cut_ids),
                "Requested Studio cut absent from the manifest")
        require(videos <= artwork.keys(), "Requested Studio cut has no cover and gallery binding")
        scope = videos.union(*(artwork[video_id] for video_id in videos))

    decisions = overrides(manifest_path, manifest)
    applied = {video_id: decision for video_id, decision in decisions.items() if video_id in videos}
    require(applied.keys() <= artwork.keys(), "Studio exception has no cover and gallery binding")
    waived = set().union(*(artwork[video_id] for video_id in applied))
    # Shared artwork still needs ordinary records when any evaluated owner needs them.
    waived.difference_update(*(artwork.get(video_id, set()) for video_id in videos - applied.keys()))
    return scope, applied, waived | applied.keys()


def validate(manifest_path, records_path, ffprobe, cut_ids=()):
    manifest_path, records_path = manifest_path.resolve(), records_path.resolve()
    manifest, records = read_object(manifest_path), read_object(records_path)
    revision = manifest.get("revision")
    require(isinstance(revision, str) and revision.strip() and records.get("revision") == revision,
            "Review records must identify the exact manifest revision")
    assets, reviews = manifest.get("assets"), records.get("reviews")
    require(isinstance(assets, list) and assets, "Manifest has no required release assets")
    require(isinstance(reviews, list), "Missing review history")
    histories, seen_paths, inventory = {}, set(), {}
    for asset in assets:
        require(isinstance(asset, dict), "Invalid manifest asset")
        asset_id, kind, expected = asset.get("id"), asset.get("kind"), asset.get("sha256")
        require(isinstance(asset_id, str) and asset_id.strip() and asset_id not in inventory,
                "Missing or duplicate manifest asset ID")
        require(kind in ("video", "artwork"), f"{asset_id}: invalid asset kind")
        require(isinstance(expected, str) and SHA256.fullmatch(expected), f"{asset_id}: invalid SHA-256")
        path = file_path(manifest_path.parent, asset.get("path"))
        require(path not in seen_paths, f"{asset_id}: duplicate manifest asset path")
        seen_paths.add(path)
        inventory[asset_id] = (path, kind, expected)
        histories[asset_id] = []

    scope, studio_overrides, waived = review_scope(manifest_path, manifest, inventory, cut_ids)
    for review in reviews:
        require(isinstance(review, dict), "Invalid review record")
        asset_id = review.get("asset_id")
        require(isinstance(asset_id, str) and asset_id in histories, "Review asset absent from manifest")
        require(review.get("status") in ("clean", "failed"), f"{asset_id}: invalid review status")
        reviewed_at = review.get("reviewed_at")
        require(isinstance(reviewed_at, str), f"{asset_id}: missing review time")
        time = datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
        require(time.utcoffset() is not None, f"{asset_id}: review time needs a timezone")
        history = histories[asset_id]
        require(not history or history[-1][0] < time, f"{asset_id}: review history is not chronological")
        history.append((time, review))

    report = []
    excluded_paths = seen_paths | {manifest_path, records_path}
    for asset_id, (path, kind, expected) in inventory.items():
        if asset_id not in scope:
            continue
        try:
            require(digest(path) == expected, "Release bytes differ from the manifest SHA-256")
            pair = [review for _, review in histories[asset_id][-2:]]
            if asset_id not in waived:
                require(len(pair) == 2 and all(review["status"] == "clean" for review in pair),
                        "The last two reviews must be consecutive clean passes")
                require(all(review.get("sha256") == expected for review in pair),
                        "Both reviews must match the current asset SHA-256")
                require(pair[1].get("fresh_context") is True, "Second reviewer must record a fresh context")
                first, second = [review_evidence(review, records_path.parent, excluded_paths) for review in pair]
                require(first[0] != second[0], "The two reviewers must have distinct identities")
                require(first[1] != second[1] and first[2] != second[2],
                        "Each reviewer must supply a distinct evidence note")
            width, height, frames = native_media(path, kind, ffprobe)
            if asset_id not in waived:
                for review in pair:
                    check_coverage(review, width, height, frames)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise ValueError(f"{asset_id}: {error}") from error
        report.append({"id": asset_id, "sha256": expected, "width": width, "height": height,
                       "decoded_frames": frames, "privacy_records_verified": asset_id not in waived})

    for asset_id, (path, _, expected) in inventory.items():
        if asset_id in scope:
            require(digest(path) == expected, f"{asset_id}: release bytes changed during verification")
    if studio_overrides:
        from studio_decisions import overrides

        current = overrides(manifest_path, manifest)
        require(all(current.get(asset_id) == decision for asset_id, decision in studio_overrides.items()),
                "Studio exception changed during verification")
    return {"revision": revision, "privacy_records_verified": not studio_overrides,
            "studio_overrides": studio_overrides, "assets": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True, help="Independent release asset inventory")
    parser.add_argument("--records", type=Path, required=True, help="Private Stage 4.5 review records")
    parser.add_argument("--ffprobe", default=find_ffprobe())
    parser.add_argument("--cut-id", action="append", default=[],
                        help="Evaluate this Studio cut and its bound artwork. May be repeated.")
    args = parser.parse_args()
    try:
        result = validate(args.manifest, args.records, args.ffprobe, cut_ids=args.cut_id)
    except (OSError, ValueError) as error:
        print(f"Stage 4.5 hold: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
