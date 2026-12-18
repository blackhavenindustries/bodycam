"""Audit audience-facing elements of the active private Studio exports."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageOps

import human_review
from performance_review import reviews
from studio_publishing import publishing


def finding(summary, evidence, status="pending"):
    return {"summary": summary, "evidence": evidence, "status": status}


def subtitle_audit(text, duration):
    stamp = r"((?:\d+:)?\d{2}:\d{2}[.,]\d{3})"
    timing = re.compile(r"^" + stamp + r"\s*-->\s*" + stamp + r"(?:\s.*)?$")

    def seconds(value):
        result = 0
        for part in value.replace(",", ".").split(":"):
            result = result * 60 + float(part)
        return result

    cues = []
    malformed = 0
    for block in re.split(r"\n\s*\n", text):
        lines = block.splitlines()
        for index, line in enumerate(lines):
            if "-->" not in line:
                continue
            match = timing.fullmatch(line.strip())
            if not match:
                malformed += 1
                continue
            start, end = map(seconds, match.groups())
            spoken = re.sub(r"<[^>]+>", "", " ".join(lines[index+1:]))
            words = re.findall(r"\w+", spoken.casefold())
            cues.append((start, end, words))
            break
    bad = [index for index, (start, end, words) in enumerate(cues, 1)
           if start < 0 or end <= start or end > duration + 0.05 or not words]
    overlaps = [index for index in range(1, len(cues)) if cues[index][0] < cues[index-1][1] - 0.001]
    repeats = []
    for index in range(1, len(cues)):
        previous, current = cues[index-1], cues[index]
        if current[0] - previous[1] > 3:
            continue
        left, right = previous[2], current[2]
        limit = min(len(left), len(right))
        if any(left[-size:] == right[:size] for size in range(3, limit + 1)):
            repeats.append(index + 1)
    return {"cueCount": len(cues), "malformed": malformed, "boundaryFlags": bad,
            "overlapStartsAfterCue": overlaps, "repeatCandidates": repeats,
            "finalCueEnd": cues[-1][1] if cues else None,
            "secondsAfterFinalCue": round(duration - cues[-1][1], 3) if cues else None}


def defect_counts(cuts, history):
    groups = defaultdict(set)
    for row in history:
        cut = cuts.get(row["cut"])
        topic = (row.get("topic") or "").strip().lower()
        if (cut and row["action"] == "fix" and row.get("issue") not in (None, "__cut__")
                and topic not in ("", "reviewer flag", "review issue")):
            groups[topic].add((cut["project"], row["cut"]))
    return {topic: {"cuts": len(entries), "cases": len({case for case, _ in entries})}
            for topic, entries in sorted(groups.items()) if len(entries) > 1}


def preview(ffmpeg, video, destination, duration):
    times = [0.25, min(2, duration / 2), max(0, duration - 1)]
    command = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y"]
    for time in times:
        command.extend(["-ss", str(time), "-i", str(video)])
    filters = ";".join(
        f"[{index}:v]scale=180:320:force_original_aspect_ratio=decrease,"
        f"pad=180:320:(ow-iw)/2:(oh-ih)/2,setsar=1[p{index}]" for index in range(3)
    )
    filters += ";[p0][p1][p2]hstack=inputs=3"
    subprocess.run(command + ["-filter_complex", filters, "-frames:v", "1", "-update", "1",
                              str(destination)], check=True, capture_output=True)
    return times


def artwork_preview(artwork, assets, destination):
    sizes = [(192, 108), (108, 192), (120, 160)]
    canvas = Image.new("RGB", (sum(w for w, _ in sizes), 192 * len(artwork)), "#181818")
    dimensions = []
    for row, entry in enumerate(artwork):
        with Image.open(assets[entry["url"]]) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            dimensions.append(f"{image.width}×{image.height}")
            left = 0
            for size in sizes:
                canvas.paste(ImageOps.fit(image, size), (left, 192 * row))
                left += size[0]
    canvas.save(destination, quality=90)
    return dimensions


def audit(cut, assets, note, out, ffmpeg, performance, defects):
    cut_id, revision, digest = (cut[key] for key in ("id", "revision", "sha256"))
    video = assets[cut["video"]]
    human_review.check_revision(cut, assets)
    with video.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
            raise ValueError("Actual video differs from registered SHA-256")
    is_short = "-short-" in cut_id
    exact_note = note if (note.get("revision"), note.get("sha256")) == (revision, digest) else {}
    hook = exact_note.get("hookSeconds", 0)
    exact_hook = is_short and hook >= 3
    reviewed_payoff = exact_hook and exact_note.get("payoffReviewed") is True
    size_evidence = "Private mobile preview at opening, 2 s and 1 s before end"
    preview_file = out / (cut_id + "-" + digest + ".jpg")
    preview(ffmpeg, video, preview_file, cut["duration"])
    captions = assets.get(cut.get("captions"))
    cues = subtitle_audit(captions.read_text(encoding="utf-8-sig") if captions else "", cut["duration"])
    takeaway = exact_note.get("payoff", "Review the story payoff on the active export")
    artwork = [entry for entry in cut.get("thumbnailOptions", []) if entry.get("origin") == "gemini"]
    target = 2 if is_short else 3
    artwork_file = out / (cut_id + "-" + digest + "-artwork.jpg")
    dimensions = artwork_preview(artwork, assets, artwork_file) if artwork else []
    platforms = publishing(human_review.HOME, cut, assets)["platforms"]
    draft_fields = {
        name: {field: bool(fields.get(field, "").strip()) for field in (
            "title", "description", "pinned", "references", "hashtags", "time", "timezone")}
        for name, fields in platforms.items()
    }
    performance_format = "short-form" if is_short else "long-form"
    comparisons = [row for row in performance.get("comparisons", []) if row["format"] == performance_format]
    result = {
        "38": finding("Hook sets up the reviewed payoff" if reviewed_payoff else "Hook-to-payoff review pending",
                      takeaway, "verified" if reviewed_payoff else "pending"),
        "39": finding("Standalone Short story reviewed" if reviewed_payoff else
                      "Standalone Short story review pending" if is_short else "Standalone Short rule does not apply to the documentary",
                      "Coordinator’s exact-revision Shorts review", "verified" if reviewed_payoff else "pending"),
        "40": finding("Spoken hook boundary measured" if exact_hook else "Narration overlap review pending",
                      f"{hook:.2f} s. {exact_note.get('handoff', '')}" if exact_hook else "No exact hook measurement applied",
                      "pending"),
        "41": finding(takeaway, "Exact-revision Retention Critic and coordinator handoff",
                      "verified" if reviewed_payoff else "pending"),
        "42": finding(exact_note.get("cta", "Contextual CTA review pending"),
                      "End-frame preview and any applicable coordinator handoff"),
        "43": finding("Mobile framing samples ready", size_evidence),
        "44": finding(f"{cues['cueCount']} caption cues audited",
                      f"{cues['malformed']} malformed times, {len(cues['boundaryFlags'])} invalid or empty cues, "
                      f"{len(cues['overlapStartsAfterCue'])} adjacent timing conflicts, "
                      f"{len(cues['repeatCandidates'])} repeated-line candidates. "
                      f"Final cue end {cues['finalCueEnd']} s. Dialogue and intended final cue require listening.",
                      "pending" if cues["cueCount"] and not (cues["malformed"] or cues["boundaryFlags"]) else "blocked"),
        "58": finding("Artwork factual consistency review pending", "Check geometry, lighting, wardrobe and action against this cut."),
        "59": finding(f"{len(artwork)} of {target} generated options present", "Active Studio gallery",
                      "verified" if len(artwork) >= target else "blocked"),
        "62": finding("Artwork crop samples ready" if artwork else "Artwork pending",
                      ", ".join(dimensions) + ". Preview columns simulate center crops at 16:9, 9:16 and 3:4. Platform crop sign-off pending."),
        "66": finding("Publishing draft copy inventoried",
                      ", ".join(name + (" has a description" if fields["description"] else " is missing a description")
                                for name, fields in draft_fields.items()) + ". Editorial review pending."),
        "67": finding("Comparable performance data available" if comparisons else "No comparable performance data",
                      "Private performance manifest and format-matched cohorts", "pending"),
        "80": finding("Performance lesson availability checked", f"{len(performance.get('playbook_recommendations', []))} recommendations in private performance report.",
                      "pending"),
        "81": finding("Recurring defects counted", json.dumps(defects, ensure_ascii=False), "verified"),
    }
    options_hash = hashlib.sha256(json.dumps(cut.get("thumbnailOptions", []), sort_keys=True).encode()).hexdigest()
    return {"cut": cut_id, "revision": revision, "sha256": digest, "artworkSignature": options_hash,
            "captionAudit": cues, "publishingFieldsPresent": draft_fields,
            "preview": preview_file.name, "artworkPreview": artwork_file.name if artwork else None,
            "findings": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    parser.add_argument("--review-input", type=Path, help="Private JSON keyed by cut with exact revision and hash")
    args = parser.parse_args()
    cuts, assets = human_review.catalog()
    out = human_review.HOME / "workflow-audience"
    out.mkdir(parents=True, exist_ok=True)
    notes = json.loads(args.review_input.read_text(encoding="utf-8-sig")) if args.review_input else {}
    manifest = human_review.HOME / "performance-review.json"
    performance = reviews(json.loads(manifest.read_text(encoding="utf-8-sig")),
                          datetime.now(timezone.utc)) if manifest.is_file() else {}
    defects = defect_counts(cuts, human_review.review_history(cuts))
    for cut_id, cut in cuts.items():
        if cut_id.startswith(args.case + "-"):
            report = audit(cut, assets, notes.get(cut_id, {}), out, args.ffmpeg, performance, defects)
            path = out / (cut_id + ".json")
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(path)
            print(cut_id, report["revision"])


if __name__ == "__main__":
    main()
