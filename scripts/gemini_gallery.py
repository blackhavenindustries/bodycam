"""Register local Gemini artwork for the exact export that supplied its stills."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3

import human_review
from studio_server import ART, MOVIE, fingerprint, media_path, review_directory, write_catalog


def register(video: Path, images: list[Path], sha256: str, *, guard=None) -> str | None:
    """Activate an approved batch, or append imported artwork without starting generation."""
    root = Path.cwd().resolve()
    video = video.resolve(strict=True)
    movie = media_path(video.relative_to(root).as_posix(), MOVIE, "video")
    if Path(movie).parts[0] == "source":
        raise ValueError("Gemini artwork requires an edited export")
    actual, video_stamp = fingerprint(video)
    if actual != sha256:
        raise ValueError("Video SHA-256 differs from the Gemini artwork binding")
    if not images:
        raise ValueError("Gemini artwork batch is empty")

    batch = {}
    for image in images:
        image = image.resolve(strict=True)
        relative = media_path(image.relative_to(root).as_posix(), ART, "Gemini artwork")
        if Path(relative).parts[0] == "source":
            raise ValueError("Gemini artwork must be saved with the private production files")
        digest, stamp = fingerprint(image)
        batch[relative] = dict(sha256=digest, stamp=stamp)

    home = review_directory()
    catalog = home / "catalog.json"
    gallery = home / human_review.GEMINI_GALLERY
    if gallery.resolve() != gallery:
        raise ValueError("Gemini gallery index redirects outside its expected path")
    with closing(sqlite3.connect(home / "catalog-write.sqlite", timeout=5)) as lock, lock:
        lock.execute("BEGIN EXCLUSIVE")
        cuts = json.loads(catalog.read_text(encoding="utf-8-sig")) if catalog.exists() else []
        matches = [cut for cut in cuts if Path(cut["video"]).resolve() == video
                   and cut["sha256"] == sha256
                   and cut.get("videoStamp", video_stamp) == video_stamp]
        if len(matches) > 1:
            raise ValueError("More than one Studio cut matches this exact export")
        if str(video.stat().st_mtime_ns) != video_stamp:
            raise ValueError("Video changed during Gemini artwork registration")
        entries = json.loads(gallery.read_text(encoding="utf-8")) if gallery.exists() else {}
        exports = entries.setdefault(movie, {})
        entry = exports.get(sha256, {"images": {}})
        previous = entry["images"]
        for relative, item in batch.items():
            if relative in previous and item["sha256"] != previous[relative]["sha256"]:
                raise ValueError("Previously registered artwork changed. Use a new filename.")
            if str(Path(relative).stat().st_mtime_ns) != item["stamp"]:
                raise ValueError("Gemini artwork changed during registration")
        if guard is not None:
            if not matches:
                raise ValueError("The approved cut is no longer in Studio")
            guard()
        active = batch if guard is not None else {**previous, **batch}
        updated = dict(videoStamp=video_stamp, images=active)
        history = list(entry.get("history", []))
        if previous and previous != active:
            history.append(previous)
        if history:
            updated["history"] = history
        if exports.get(sha256) != updated:
            # A new set with the same number of images also needs a new artwork review.
            if matches and "playbackBinding" in matches[0]:
                matches[0].pop("playbackBinding")
                write_catalog(catalog, cuts)
            exports[sha256] = updated
            write_catalog(gallery, entries)
    return matches[0]["id"] if matches else None
