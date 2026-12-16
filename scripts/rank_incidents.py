"""Build a private Bodycam ranking from local paths and curated public evidence."""

import csv
import json
import math
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
RESEARCH = ROOT / "research"
VIDEO_EXTENSIONS = {
    ".3gp", ".asf", ".avi", ".flv", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4",
    ".mpeg", ".mpg", ".mts", ".ogv", ".ts", ".vob", ".webm", ".wmv",
}
BEATS = ("premise", "progression", "escalation")

def load_cases(path):
    cases = {}
    if path.is_file():
        seen = set()
        for case in json.loads(path.read_text(encoding="utf-8-sig")):
            case_id = case["id"]
            if case_id in seen:
                raise ValueError(f"Repeated case ID: {case_id}")
            seen.add(case_id)
            cases[case_id] = {**cases.get(case_id, {}), **case}
    for case in cases.values():
        required = {"id", "name", "folders", "comparison", "status", "hold", "hook", "beats", "evidence"}
        if not required.issubset(case) or not isinstance(case["hold"], bool):
            raise ValueError(f"Invalid case: {case['id']}")
        if any(beat not in BEATS or not isinstance(value, bool)
               for beat, value in case["beats"].items()):
            raise ValueError(f"Invalid editorial beats: {case['id']}")
    return cases


def unique_index(cases, key):
    index = {}
    for case_id, case in cases.items():
        for value in case[key]:
            if key == "folders":
                folder = Path(value)
                if folder.is_absolute() or ".." in folder.parts or not folder.parts:
                    raise ValueError(f"Invalid source folder on {case_id}")
                value = folder.as_posix().casefold()
            if value in index:
                raise ValueError(f"Repeated {key} value on {index[value]} and {case_id}")
            index[value] = case_id
    return index


def inventory(source, folders):
    counts = defaultdict(int)
    unmatched = defaultdict(int)
    for path in sorted(source.rglob("*")):
        if path.suffix.lower() not in VIDEO_EXTENSIONS or not path.is_file() or not path.stat().st_size:
            continue
        relative = path.relative_to(source)
        if relative.as_posix() == "original.webm":
            unmatched[Path("original.webm")] += 1
            continue
        for parent in relative.parents:
            case_id = folders.get(parent.as_posix().casefold())
            if case_id:
                counts[case_id] += 1
                break
        else:
            group = relative.parents[-2] if len(relative.parts) > 1 else relative
            if group.as_posix().casefold() == "intake" and len(relative.parts) > 2:
                group = Path(*relative.parts[:2])
            unmatched[group] += 1
    return counts, unmatched


def youtube_id(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        return None
    if parsed.hostname == "youtu.be":
        value = parsed.path.strip("/").split("/")[0]
    elif parsed.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        parts = parsed.path.strip("/").split("/")
        value = (parts[1] if len(parts) > 1 and parts[0] in {"shorts", "live", "embed"}
                 else parse_qs(parsed.query).get("v", [""])[0])
    else:
        return None
    return value if re.fullmatch(r"[A-Za-z0-9_-]{11}", value) else None


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def load_uploads(paths, comparison_index):
    snapshots = {}
    rejected = defaultdict(int)
    for path in paths:
        if not path.is_file():
            continue
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for line, row in enumerate(csv.DictReader(handle), start=2):
                case_id = comparison_index.get(row["comparison"].strip())
                if row["platform"].casefold() != "youtube":
                    continue
                if case_id is None:
                    rejected["unmapped"] += 1
                    continue
                video_id = youtube_id(row["source_url"])
                try:
                    observed = timestamp(row["date"])
                    excluded = row["notes"].strip().casefold() == "exclude"
                    views = None if excluded else int(row["views"])
                    if not video_id or (not excluded and (views < 0 or not row["channel"].strip())):
                        raise ValueError
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"Invalid YouTube observation in {path.name}:{line}") from exc
                key = (case_id, video_id)
                previous = snapshots.get(key)
                if previous is None or observed >= previous["observed"]:
                    snapshots[key] = {**row, "video_id": video_id, "observed": observed, "views": views}
    uploads = defaultdict(list)
    claims = defaultdict(set)
    for (case_id, video_id), row in snapshots.items():
        if row["views"] is None:
            rejected["excluded"] += 1
        else:
            claims[video_id].add(case_id)
            uploads[case_id].append(row)
    conflicts = [video_id for video_id, cases in claims.items() if len(cases) > 1]
    if conflicts:
        raise ValueError("YouTube uploads claimed by multiple cases: " + ", ".join(sorted(conflicts)))
    return uploads, rejected


def channel_stats(uploads):
    aliases = defaultdict(set)
    channels = defaultdict(list)
    for upload in uploads:
        channel_id = (upload.get("channel_id") or "").strip()
        if channel_id:
            aliases[upload["channel"].strip().casefold()].add(channel_id)
    for upload in uploads:
        name = upload["channel"].strip().casefold()
        known = aliases[name]
        channel_id = (upload.get("channel_id") or "").strip()
        if not channel_id and len(known) == 1:
            channel_id = next(iter(known))
        channels[channel_id or name].append(upload["views"])
    return channels


def calculate(case, uploads):
    channels = channel_stats(uploads)
    values = [upload["views"] for upload in uploads]
    channel_average = mean(mean(values) for values in channels.values()) if len(channels) >= 2 else None
    remaining = sorted(mean(group) for group in channels.values())[:-1]
    floor = mean(remaining) if remaining else None
    points = sum(case["beats"].get(beat, False) for beat in BEATS)
    qualified = sum(
        (upload.get("match_evidence") or "").split("|")[0].strip().lower() in {
            "verified playback", "verified scene match", "verified agency link"}
        for upload in uploads
    )
    peak = max(uploads, key=lambda upload: upload["views"], default=None)
    if len(channels) < 2:
        confidence = "Provisional" if uploads else "No sample"
    elif len(channels) >= 5 and qualified == len(uploads):
        confidence = "Higher"
    else:
        confidence = "Limited"
    return {
        "channels": len(channels),
        "mean": mean(values) if values else None,
        "channel_mean": channel_average,
        "median": median(values) if values else None,
        "peak": peak,
        "peak_share": peak["views"] / sum(values) if sum(values) else None,
        "confidence": confidence,
        "points": points,
        "remaining": floor,
        "score": math.sqrt(channel_average * floor) * (1 + points / 10) if channel_average is not None else None,
    }


def window(uploads):
    dates = sorted({upload["observed"].date().isoformat() for upload in uploads})
    if len(dates) > 1:
        return f"{dates[0]} to {dates[-1]}"
    return dates[0] if dates else "â€”"


def upload_format(row):
    shorts_url = urlsplit(row["source_url"]).path.startswith("/shorts/")
    if row.get("format") or shorts_url:
        return row.get("format") or "Shorts"
    duration = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", row.get("duration", ""))
    if duration:
        h, m, s = (int(x or 0) for x in duration.groups())
        seconds = 3600*h + 60*m + s
        return "over 10 min" if seconds > 600 else "3â€“10 min" if seconds > 180 else "up to 3 min, format unknown"
    return "format unverified"
