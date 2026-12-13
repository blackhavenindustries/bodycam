"""Freeze the local evidence and exports supplied to both Bodycam reviewers."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documentary", type=Path, required=True)
    parser.add_argument("--shorts", type=Path, nargs="+", required=True)
    parser.add_argument("--brief", type=Path, required=True)
    parser.add_argument("--claims", type=Path, required=True)
    parser.add_argument("--rights", type=Path, required=True)
    parser.add_argument("--mutes", type=Path, required=True)
    parser.add_argument("--redactions", type=Path, required=True)
    parser.add_argument("--packaging", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    videos = [args.documentary, *args.shorts]
    if not args.shorts or len({p.resolve() for p in videos}) != len(videos):
        parser.error("Supply one documentary and at least one distinct Short.")
    if any(video.suffix.lower() != ".mp4" for video in videos):
        parser.error("Each final export must be an MP4.")

    groups = {
        "source": [Path("source/original.webm")],
        "evidence": [args.brief, args.claims, args.rights],
        "private_logs": [args.mutes, args.redactions],
        "exports": videos,
        "final_transcripts": [video.with_suffix(".srt") for video in videos],
        "packaging": args.packaging,
    }
    root = Path.cwd().resolve()
    manifest = {}
    for role, paths in groups.items():
        manifest[role] = []
        for path in paths:
            path = path.resolve()
            if not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
                parser.error(f"{role}: expected a nonempty local project file: {path}")
            with path.open("rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest()
            manifest[role].append({"path": path.relative_to(root).as_posix(), "sha256": digest})

    payload = {"schema_version": 1, "status": "ready for review", "files": manifest}
    # Freeze the assignments, keeping subsequent findings outside the signed inputs.
    payload["youtube_story_review"] = {
        "instructions": "templates/review/fact-checker.md",
        "worksheet": "templates/review/story-comparison.csv",
        "assignments": [
            {**export, "status": "pending"} for export in manifest["exports"]
        ],
    }
    payload["written_story_review"] = {
        "instructions": "templates/review/fact-checker.md",
        "worksheet": "templates/review/written-story-comparison.csv",
        "assignments": [
            {**export, "status": "pending"} for export in manifest["exports"]
        ],
    }
    payload["full_story_review"] = {
        "instructions": "templates/review/fact-checker.md#full-story-review",
        "worksheet": "templates/review/full-story-review.csv",
        "assignments": [
            {**export, "status": "pending"} for export in manifest["exports"]
        ],
    }
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(payload, file, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
