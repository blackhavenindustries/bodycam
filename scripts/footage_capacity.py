"""Inventory local video capacity and exact duplicates without playback or decoding."""

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

import rank_incidents as ranking

WORK = ranking.ROOT / "work" / "incident-ranking"
ORIGINAL = "original.webm"
CACHE_VERSION = 1
HASH = re.compile(r"[0-9a-f]{64}")


def find_probe():
    bundled = ranking.ROOT / "tools" / "ffmpeg"
    candidates = sorted(bundled.glob("ffmpeg-*-essentials_build/bin/ffprobe.exe"), reverse=True)
    candidates += sorted(bundled.glob("*/bin/ffprobe.exe"))
    if candidates:
        return str(candidates[0])
    found = shutil.which("ffprobe")
    if found:
        return found
    raise ValueError("ffprobe was not found under tools/ffmpeg or on PATH")


def positive_seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if math.isfinite(seconds) and seconds > 0 else None


def duration_from_probe(payload):
    streams = payload.get("streams") or []
    videos = [
        stream for stream in streams
        if stream.get("codec_type") == "video"
        and not (stream.get("disposition") or {}).get("attached_pic")
    ]
    if not videos:
        return None
    seconds = [positive_seconds(video.get("duration")) for video in videos]
    available = [value for value in seconds if value is not None]
    return max(available) if available else positive_seconds((payload.get("format") or {}).get("duration"))


def measure(path, ffprobe):
    command = [
        ffprobe, "-v", "error", "-protocol_whitelist", "file",
        "-show_entries", "format=duration:stream=codec_type,duration:stream_disposition=attached_pic",
        "-of", "json", "-i", str(path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=45, check=True)
        return duration_from_probe(json.loads(result.stdout))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def manifest_rows(data):
    if isinstance(data, list):
        for row in data:
            yield from manifest_rows(row)
    elif isinstance(data, dict):
        digest = str(data.get("sha256", "")).lower()
        name = data.get("path") or data.get("relative_path") or data.get("filename") or data.get("name")
        size = data.get("bytes", data.get("size_bytes", data.get("size")))
        if HASH.fullmatch(digest) and isinstance(name, str) and isinstance(size, int) and size > 0:
            details = data.get("details") or data.get("media") or data.get("ffprobe") or {}
            if not isinstance(details, dict):
                details = {}
            duration = positive_seconds(data.get("duration_seconds")) or duration_from_probe(details)
            yield name, size, digest, duration
        for value in data.values():
            if isinstance(value, (dict, list)):
                yield from manifest_rows(value)


def manifest_index(source):
    hints = defaultdict(list)
    for manifest in sorted(source.rglob("*manifest*.json")):
        try:
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            mtime = manifest.stat().st_mtime_ns
        except (OSError, ValueError):
            continue
        for name, size, digest, duration in manifest_rows(data):
            relative = PureWindowsPath(name)
            if relative.drive or relative.root or ".." in relative.parts or not relative.parts:
                continue
            path = manifest.parent.joinpath(*relative.parts)
            key = (path.relative_to(source).as_posix().casefold(), size)
            hints[key].append((digest, duration, mtime))
    return hints


def source_owner(relative, folder_index):
    if relative.as_posix() == ORIGINAL:
        return "unmatched", ORIGINAL
    for parent in relative.parents:
        case = folder_index.get(parent.as_posix().casefold())
        if case:
            return "case", case
    group = relative.parents[-2] if len(relative.parts) > 1 else relative
    if group.as_posix().casefold() == "intake" and len(relative.parts) > 2:
        group = Path(*relative.parts[:2])
    return "unmatched", group.as_posix()


def read_cache(path, source):
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if data.get("version") == CACHE_VERSION and data.get("source") == str(source):
                return data["entries"]
        except (OSError, KeyError, ValueError):
            pass
    return {}


def scan_file(path, name, signature, old, hints, ffprobe):
    if old and old["signature"] == signature:
        return name, old, True
    entry = {
        "signature": signature, "sha256": None, "hash_source": None,
        "duration_seconds": None, "duration_source": None, "errors": [],
    }
    trusted = [hint for hint in hints if hint[2] >= signature[1]]
    digests = {hint[0] for hint in trusted}
    if len(digests) == 1 and old is None:
        entry["sha256"] = next(iter(digests))
        entry["hash_source"] = "manifest"
        durations = [hint[1] for hint in trusted if hint[1] is not None]
        if durations and max(durations) - min(durations) <= 0.05:
            entry["duration_seconds"] = min(durations)
            entry["duration_source"] = "manifest"
    if entry["sha256"] is None:
        try:
            with path.open("rb") as handle:
                entry["sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
            entry["hash_source"] = "measured"
        except OSError:
            entry["errors"].append("Hash unavailable")
    if entry["duration_seconds"] is None:
        entry["duration_seconds"] = measure(path, ffprobe)
        if entry["duration_seconds"] is None:
            entry["errors"].append("No video duration from ffprobe")
        else:
            entry["duration_source"] = "measured"
    try:
        latest = path.stat()
        unchanged = [latest.st_size, latest.st_mtime_ns] == signature
    except OSError:
        unchanged = False
    if not unchanged:
        # Force a fresh read next time when a download or replacement is still in progress.
        entry = {
            "signature": None, "sha256": None, "hash_source": None, "duration_seconds": None,
            "duration_source": None, "errors": ["File changed during scan"],
        }
    return name, entry, False


def summarize(names, owner, entries, digest_groups, path_owners):
    unique = defaultdict(list)
    cross_cases = 0
    mirrors = 0
    for name in names:
        item = entries[name]
        digest = item["sha256"]
        unique[digest or f"unhashed:{name}"].append(item)
        other_paths = digest_groups.get(digest, [])
        if name != ORIGINAL and ORIGINAL in other_paths:
            mirrors += 1
        conflicting = [
            path for path in other_paths if path_owners[path] != owner
            and (path != ORIGINAL and name != ORIGINAL)
        ]
        cross_cases += bool(conflicting)

    durations = []
    duration_conflicts = 0
    for copies in unique.values():
        known = [item["duration_seconds"] for item in copies if item["duration_seconds"] is not None]
        if known:
            durations.append(min(known))
            duration_conflicts += max(known) - min(known) > 0.05
    missing_duration = sum(entries[name]["duration_seconds"] is None for name in names)
    missing_hash = sum(entries[name]["sha256"] is None for name in names)
    notes = []
    if owner == ("unmatched", ORIGINAL):
        notes.append("Shared original remains unassigned, including when exact copies exist.")
    if owner[0] == "unmatched" and owner[1] != ORIGINAL:
        notes.append("Source group has no confirmed case mapping.")
    if cross_cases:
        notes.append("Exact content also appears in another mapped or unmatched source group.")
    if mirrors:
        notes.append("Exact bytes match the shared original. Case identity and reuse eligibility require their own evidence.")
    if missing_duration or missing_hash:
        notes.append("Some durations or hashes were unavailable. Totals may change after measurement.")
    if duration_conflicts:
        notes.append("Some exact copies have conflicting duration metadata. The shorter value was used.")
    if missing_hash:
        notes.append("Unhashed files are counted individually and may repeat other recordings.")
    return {
        "files": len(names),
        "unique_files": len(unique),
        "duplicate_files": len(names) - len(unique),
        "cross_case_duplicate_files": cross_cases,
        "original_mirror_files": mirrors,
        "longest_seconds": round(max(durations), 6) if durations else None,
        "total_unique_seconds": round(sum(durations), 6) if durations else None,
        "unmeasured_files": missing_duration,
        "unhashed_files": missing_hash,
        "ambiguous": bool(owner[0] == "unmatched" or cross_cases or missing_hash or missing_duration or duration_conflicts),
        "content_fingerprint": (hashlib.sha256("\n".join(sorted(unique)).encode("ascii")).hexdigest()
                                if unique and not missing_hash else None),
        "hash_sources": dict(Counter(entries[name]["hash_source"] or "unavailable" for name in names)),
        "duration_sources": dict(Counter(entries[name]["duration_source"] or "unavailable" for name in names)),
        "notes": notes,
    }


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ranking.SOURCE)
    parser.add_argument("--cases", type=Path, default=ranking.RESEARCH / "ranking-cases.json")
    parser.add_argument("--output", type=Path, default=WORK / "capacity.json")
    parser.add_argument("--cache", type=Path, default=WORK / "capacity-private-cache.json")
    parser.add_argument("--ffprobe")
    parser.add_argument("--rescan", action="store_true", help="Hash local bytes and remeasure all video files")
    args = parser.parse_args()
    try:
        source = args.source.resolve()
        if not source.is_dir():
            raise ValueError(f"Source directory does not exist: {source}")
        output, cache = args.output.resolve(), args.cache.resolve()
        if output == cache or output.is_relative_to(source) or cache.is_relative_to(source):
            raise ValueError("Use distinct output and cache paths outside source")
        cases = ranking.load_cases(args.cases)
        folders = ranking.unique_index(cases, "folders")
        ffprobe = args.ffprobe or find_probe()
        known = {} if args.rescan else read_cache(cache, source)
        hints = {} if args.rescan else manifest_index(source)
        jobs = []
        owners = {}
        grouped = defaultdict(list)
        for path in sorted(source.rglob("*")):
            if path.suffix.lower() not in ranking.VIDEO_EXTENSIONS or not path.is_file():
                continue
            before = path.stat()
            if not before.st_size:
                continue
            relative = path.relative_to(source)
            name = relative.as_posix()
            owners[name] = source_owner(relative, folders)
            grouped[owners[name]].append(name)
            signature = [before.st_size, before.st_mtime_ns]
            jobs.append((path, name, signature, known.get(name), hints.get((name.casefold(), before.st_size), []), ffprobe))
        entries = {}
        cached = 0
        with ThreadPoolExecutor(max_workers=3) as pool:
            for name, entry, reused in pool.map(lambda job: scan_file(*job), jobs):
                entries[name] = entry
                cached += reused
        digest_groups = defaultdict(list)
        for name, entry in entries.items():
            if entry["sha256"]:
                digest_groups[entry["sha256"]].append(name)
        summaries = {
            owner: summarize(names, owner, entries, digest_groups, owners)
            for owner, names in grouped.items()
        }
        shared_hash = entries.get(ORIGINAL, {}).get("sha256")
        mirror_owners = {owners[name] for name in digest_groups.get(shared_hash, []) if name != ORIGINAL}
        result = {
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "files": len(entries),
            "cached_files": cached,
            "scanned_files": len(entries) - cached,
            "global_duplicate_files": sum(len(group) - 1 for group in digest_groups.values()),
            "shared_original_mirror_cases": sorted(owner[1] for owner in mirror_owners if owner[0] == "case"),
            "cases": {key: value for (kind, key), value in summaries.items() if kind == "case"},
            "unmatched": [{"group": key, **value} for (kind, key), value in summaries.items() if kind == "unmatched"],
            "notes": [
                "Durations are inventory measurements. Longest is one file, and the total excludes exact SHA-256 repeats within each group.",
                "Different encodes, overlapping camera coverage, usable activity, editorial duration and rights require separate review.",
                "Manifest hashes and durations are reused only with a matching relative path and byte count and a manifest at least as recent as the file.",
                "Unchanged paths reuse cached metadata by size and modification time. Use --rescan to verify local bytes again.",
            ],
        }
        atomic_json(cache, {"version": CACHE_VERSION, "source": str(source), "entries": entries})
        atomic_json(output, result)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"footage capacity error: {exc}\n")
    print(f"{output} · {len(entries)} video files · {cached} cache hits")


if __name__ == "__main__":
    main()
