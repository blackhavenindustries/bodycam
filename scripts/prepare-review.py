"""Freeze the local evidence and exports supplied to both Bodycam reviewers."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from incident_source import REPO_ROOT, source_path

IMAGE_TYPES = {".jpeg", ".jpg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".avif", ".gif"}


def artwork_for_review(videos, inventory, root, parser):
    """Studio is authoritative for loaded cuts. Offline cuts use a per-video inventory."""
    cuts, media = {}, {}
    if (root / "analysis/human-review/catalog.json").exists():
        from human_review import catalog
        cuts, media = catalog()
    offline = {}
    if inventory:
        offline = json.loads(inventory.read_text(encoding="utf-8-sig"))
        if not isinstance(offline, dict):
            parser.error("Expected an artwork inventory indexed by project-relative video path.")
    bindings = {}
    for video in videos:
        key = video.resolve().relative_to(root).as_posix()
        cut = next((c for c in cuts.values() if media[c["video"]] == video.resolve()), None)
        if cut:
            cover = media.get(cut.get("cover"))
            gallery = [media[o["url"]] for o in cut["thumbnailOptions"] if not o.get('priorRevision')]
        else:
            entry = offline.get(key, {})
            if not isinstance(entry, dict) or not isinstance(entry.get("gallery", []), list):
                parser.error(f"Invalid artwork inventory for {key}")
            cover = entry.get("cover")
            gallery = entry.get("gallery", [])
        if not cover or not gallery:
            bindings[key] = None
            continue
        def local(path):
            p = Path(path).resolve()
            if not p.is_relative_to(root) or p.suffix.lower() not in IMAGE_TYPES:
                parser.error(f"Invalid artwork path for {key}")
            return p.relative_to(root).as_posix()
        bindings[key] = {"cover": local(cover), "gallery": sorted(local(p) for p in gallery)}
    return bindings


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
    parser.add_argument("--privacy-records", type=Path,
                        help="Validate independent passes or explicit current Studio overrides before Stage 5")
    parser.add_argument("--privacy-draft", type=Path, help="Original private manifest for this review")
    parser.add_argument("--artwork-inventory", type=Path, help="Per-video cover and gallery for offline cuts")
    parser.add_argument("--timelines", nargs="+", type=Path,
                        help="Exact case timelines defining the camera originals")
    parser.add_argument("--cut-id", action="append", default=[],
                        help="Limit Stage 5 assignments to a Studio cut and its bound artwork. Repeat per cut.")
    args = parser.parse_args()
    if args.cut_id and not args.privacy_records:
        parser.error("Select cuts only when checking an existing private draft.")
    if bool(args.privacy_records) != bool(args.privacy_draft):
        parser.error("Supply --privacy-draft and --privacy-records together.")

    videos = [args.documentary, *args.shorts]
    if not args.shorts or len({p.resolve() for p in videos}) != len(videos):
        parser.error("Supply one documentary and at least one distinct Short.")
    if any(video.suffix.lower() != ".mp4" for video in videos):
        parser.error("Each final export must be an MP4.")

    root = Path.cwd().resolve()
    if root == REPO_ROOT and not args.timelines:
        parser.error("Supply --timelines to identify the selected case recordings in the shared workspace.")
    try:
        if args.timelines:
            sources = sorted({source_path(shot) for timeline in args.timelines
                              for shot in json.loads(timeline.read_text(encoding="utf-8-sig"))["shots"]
                              if "start" in shot})
        else:
            sources = [source_path({})]
    except ValueError as exc:
        parser.error(str(exc))
    if not sources:
        parser.error("No incident sources in supplied timelines")
    groups = {
        "source": sources,
        "evidence": [args.brief, args.claims, args.rights],
        "private_logs": [args.mutes, args.redactions],
        "exports": videos,
        "final_transcripts": [video.with_suffix(".srt") for video in videos],
        "packaging": args.packaging,
    }
    if args.timelines:
        groups["timelines"] = args.timelines
    bindings = artwork_for_review(videos, args.artwork_inventory, root, parser)
    packaging = dict.fromkeys(p.resolve() for p in args.packaging)
    for binding in bindings.values():
        if binding:
            for name in [binding["cover"], *binding["gallery"]]:
                packaging[root / name] = None
    groups["packaging"] = list(packaging)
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

    # The review input list is authoritative. A reviewer cannot drop a difficult
    # export or thumbnail by leaving it out of the pass records.
    assets = []
    for role, kind in (("exports", "video"), ("packaging", "artwork")):
        for item in manifest[role]:
            path = root / item["path"]
            if kind == "artwork" and path.suffix.lower() not in IMAGE_TYPES:
                continue
            assets.append({"id": item["path"], "kind": kind, "sha256": item["sha256"],
                           "path": Path(os.path.relpath(path, args.output.resolve().parent)).as_posix()})
    revision = uuid.uuid4().hex
    privacy = {"status": "pending", "instructions": "docs/frame-privacy-review.md",
               "worksheet": "templates/review/privacy-pass.json", "artwork": bindings}
    payload = {"schema_version": 1, "status": "private review only", "files": manifest,
               "revision": revision, "assets": assets, "privacy_review": privacy}
    if args.privacy_records:
        missing = [key for key, binding in bindings.items() if not binding and not args.cut_id]
        if missing:
            parser.error("Missing cover or gallery inventory for " + ", ".join(missing))
        draft = json.loads(args.privacy_draft.read_text(encoding="utf-8-sig"))
        if (draft.get("status") != "private review only" or not draft.get("revision")
                or draft.get("files") != manifest or draft.get("privacy_review") != privacy
                or draft.get("assets") != assets
                or args.privacy_draft.resolve().parent != args.output.resolve().parent):
            parser.error("Draft and current package differ. Freeze a fresh draft and recheck the revision.")
        payload["revision"] = draft["revision"]
        records = args.privacy_records.resolve()
        if not records.is_relative_to(root) or not records.is_file():
            parser.error("Supply the private review records inside the project.")
        digest = hashlib.sha256(records.read_bytes()).hexdigest()
        scope_args = [arg for key in args.cut_id for arg in ("--cut-id", key)]
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("privacy_gate.py")),
                                 "--manifest", str(args.privacy_draft), "--records", str(records), *scope_args], stdout=subprocess.PIPE, text=True, encoding="utf-8")
        if result.returncode or hashlib.sha256(records.read_bytes()).hexdigest() != digest:
            parser.error("Stage 4.5 incomplete. Preserve the private draft and resolve the review holds.")
        checked = json.loads(result.stdout)
        exceptions = checked.get("studio_overrides", {})
        if exceptions:
            privacy["studio_overrides"] = exceptions
        if args.cut_id:
            ids = {row["id"] for row in checked["assets"]}
            privacy["scope"] = args.cut_id
            privacy["artwork"] = {k:v for k,v in bindings.items() if k in ids}
            payload["assets"] = [a for a in assets if a["id"] in ids]
            manifest["exports"] = [e for e in manifest["exports"] if e["path"] in ids]
            selected = {Path(e["path"]).with_suffix("") for e in manifest["exports"]}
            manifest["final_transcripts"] = [f for f in manifest["final_transcripts"]
                                             if Path(f["path"]).with_suffix("") in selected]
            manifest["packaging"] = [f for f in manifest["packaging"] if f["path"] in ids or
                                     (Path(f["path"]).suffix.lower() not in IMAGE_TYPES and
                                      Path(f["path"]).with_suffix("") in selected)]
        privacy.update(status="Studio override applied" if exceptions else "records verified",
                       records=records.relative_to(root).as_posix(),
                       sha256=digest)
        payload["status"] = "ready for Stage 5 review"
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
    if not args.privacy_records and (root / "analysis/human-review/catalog.json").is_file():
        from studio_decisions import register
        register(args.output.resolve())


if __name__ == "__main__":
    main()
