"""Build isolated GitHub uploader queues. Never attach a browser or send media."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
from zoneinfo import ZoneInfo

from tiktok_uploader import upload as tiktok
import rumble_adapter

from visible_hashtags import append_missing_hashtags

CHICAGO = ZoneInfo("America/Chicago")


def tiktok_entry(row, instant):
    caption = append_missing_hashtags(row["description"], row["hashtags"])
    cover = row["cover"]["path"]
    if not tiktok._check_valid_cover_path(cover):
        raise ValueError("Unsupported TikTok cover")
    if instant.second or instant.microsecond or not tiktok._check_valid_schedule(instant):
        raise ValueError("TikTok-Uploader requires 5-minute slots 20 minutes to 10 days ahead")
    # Upstream treats naive datetime as host local, and re-localizes aware UTC.
    local = instant.astimezone().replace(tzinfo=None)
    if local.astimezone(timezone.utc) != instant.astimezone(timezone.utc):
        raise ValueError("Ambiguous local TikTok time")
    entry, = tiktok._convert_videos_dict([dict(path=row["video"]["path"], description=caption.strip(),
                                             cover=cover, schedule=local)])
    entry["schedule"] = local.isoformat()
    return entry


def build(source):
    manifest = json.loads(source.read_text(encoding="utf-8-sig"))
    if manifest.get("producer") != "Bodycam local release preparation" or not manifest.get("series"):
        raise ValueError("Expected a Bodycam series manifest")
    queues = {"tiktok": [], "rumble": []}
    seen = set()
    for row in manifest["destinations"]:
        platform = row["destination"]
        if platform not in queues:
            continue
        key = platform, row["part"]
        if key in seen or row.get("issues") or row.get("status") != "ready_for_manual_review":
            raise ValueError(f"Duplicate or unready entry: {key}")
        seen.add(key)
        for asset in ("video", "cover", "subtitle"):
            path = Path(row[asset]["path"])
            if not path.is_absolute() or not path.is_file() or path.stat().st_size != row[asset]["bytes"]:
                raise ValueError(f"Missing or changed asset: {path}")
        instant = datetime.fromisoformat(row["scheduled_at"])
        if instant.utcoffset() is None or instant <= datetime.now(timezone.utc):
            raise ValueError(f"Missing offset or elapsed time: {key}")
        if platform == "tiktok":
            item = tiktok_entry(row, instant)
        else:
            item = rumble_adapter.prepare(dict(row, scheduled_at=instant.astimezone(CHICAGO).isoformat()))
        queues[platform].append(item)
    if not all(queues.values()) or {p for d,p in seen if d=="rumble"} != {p for d,p in seen if d=="tiktok"}:
        raise ValueError("Expected a matching TikTok and Rumble entry for every part")
    for queue, field in [(queues["tiktok"], "path"), (queues["rumble"], "local_file_path")]:
        if len({Path(item[field]).resolve() for item in queue}) != len(queue):
            raise ValueError("Duplicate video in uploader queue")
    return queues


def export(source):
    queues = build(source)
    rumble_adapter.verify_roundtrip(queues["rumble"])
    folder = source.parent / "uploader-queues"
    files = {"queue_data.json": queues["rumble"], "tiktok-videos.json": queues["tiktok"]}
    if folder.exists():
        for name, items in files.items():
            path = folder / name
            if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != items:
                raise ValueError(f"Existing queue differs. Preserve it before regenerating: {path}")
    else:
        with tempfile.TemporaryDirectory(dir=source.parent) as stage:
            pending = Path(stage) / folder.name
            pending.mkdir()
            for name, items in files.items():
                content = json.dumps(items, ensure_ascii=False, indent=2) + "\n"
                (pending / name).write_text(content, encoding="utf-8")
            pending.rename(folder)
    for platform, items in queues.items():
        print(f"{platform}: {len(items)} local entries in {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        export(args.manifest.resolve(strict=True))
    except (ValueError, KeyError, OSError, RuntimeError, TypeError) as exc:
        parser.exit(1, f"Queue preparation failed: {exc}\n")
