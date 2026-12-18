"""Create Gemini thumbnails for an edited export and bind them to Studio."""
import argparse
import io
from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import math
from PIL import Image, ImageOps


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def prepare(video):
    return create(video, draft_only=True)


def extract(video, times):
    """Export edit-time candidates locally for inspection. Never approves a frame."""
    bundled = sorted(Path("tools/ffmpeg").rglob("ffmpeg.exe"))
    ffmpeg = str(bundled[0].resolve()) if bundled else shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Install FFmpeg on PATH or under tools/ffmpeg before extracting stills")
    if not 2 <= len(times) <= 45 or len(set(times)) != len(times) or any(
            not math.isfinite(x) or x < 0 for x in times):
        raise ValueError("Supply two to 45 distinct elapsed edit times in seconds")
    prepare(video)
    plan = video.with_suffix(".thumbnails.json")
    spec = read(plan)
    if plan.is_symlink() or spec["approved_for_gemini"] is not False or spec["video_sha256"] != sha(video):
        raise ValueError("Extract only for an unapproved draft matching this edit")
    folder = video.parent / "Gemini" / video.stem / "review" / spec["video_sha256"]
    if not folder.resolve().is_relative_to(video.parent.resolve()):
        raise ValueError("Unsafe reference directory")
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for t in times:
        file = folder / f"edit-{t}.png"
        if not file.exists():
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-n", "-ss", str(t), "-i",
                            str(video), "-frames:v", "1", "-map_metadata", "-1", str(file)], check=True)
        if not file.is_file() or file.resolve().parent != folder.resolve():
            raise ValueError("No local frame at that time")
        rows.append(dict(file=file.relative_to(video.parent).as_posix(), edit_seconds=t,
                         sha256=sha(file), source="", shows=""))
    spec["references"] = rows
    write(plan,spec)
    return f"Review exported stills and fill in {plan}"


def case_export(video):
    root = Path("deliverables").resolve()
    if not video.is_relative_to(root) or video.suffix.lower() != ".mp4":
        return None
    parts = video.relative_to(root).parts
    if len(parts) >= 3 and parts[1] in ("Long-form", "Shorts"):
        return root / parts[0], parts[1] == "Shorts"


def is_case_export(video):
    return case_export(video) is not None


def create(video, *, generate=None, review=None, draft_only=False, expected=None, approval_token=None):
    """Both production and Studio call this hook. Never send an unreviewed draft."""
    video = Path(video).resolve(strict=True)
    plan = video.with_suffix(".thumbnails.json")
    package = case_export(video)
    if not package:
        if plan.exists():
            raise ValueError("Use the case Long-form or Shorts export directory")
        return "outside case packaging"
    if not draft_only:
        from thumbnail_jobs import ApprovalError, approval
        token = approval(video, expected, approval_token)
        digest = token[2]
    case, vertical = package
    count = 2 if vertical else 3
    minimum, maximum = (3, 4) if vertical else (6, 9)
    if not plan.exists():
        draft = dict(video_sha256=sha(video) if draft_only else digest, approved_for_gemini=False, brief="",
                     references=[dict(file="", sha256="", edit_seconds=None, source="", shows="") for _ in range(3)],
                     concepts=[dict(headline="", scene="", refs=[1, 2, 3], tags=[])
                               for _ in range(minimum)])
        try:
            with plan.open("x", encoding="utf-8") as f:
                json.dump(draft, f, indent=2)
        except FileExistsError:
            pass
        return f"Awaiting reviewed brief and frames in {plan}"
    if draft_only:
        return "Existing reference plan retained"
    if plan.is_symlink():
        raise ValueError("Use a local thumbnail plan")
    plan_data = plan.read_bytes()
    plan_digest = hashlib.sha256(plan_data).hexdigest()
    spec = json.loads(plan_data.decode("utf-8-sig"))
    if not isinstance(spec, dict):
        raise ValueError("Legacy source plans are archived. Supply a reviewed export sidecar.")
    if spec.get("approved_for_gemini") is not True:
        return f"Pending reference review in {plan}"
    if spec["video_sha256"] != digest:
        raise ValueError("Export changed. Review the new cut and its frames.")
    refs, concepts = spec.get("references"), spec.get("concepts")
    if not isinstance(refs, list) or len(refs) < 3 or any(
            not isinstance(row, dict) or not row.get("file") for row in refs):
        return f"Pending reviewed references in {plan}"
    if isinstance(concepts, list) and any(isinstance(item, str) for item in concepts):
        return f"Pending reference and concept re-review for legacy plan {plan}"
    validate_concepts(spec["brief"], refs, concepts, minimum, maximum)
    files = []
    for row in refs:
        try:
            path = (plan.parent / row["file"]).resolve(strict=True)
        except FileNotFoundError:
            return f"Pending missing reviewed reference in {plan}"
        if (not path.is_relative_to(video.parent) or path.suffix.lower() not in (".png", ".jpg", ".jpeg")
                or not row["source"].strip() or not row["shows"].strip()
                or not isinstance(row["edit_seconds"], (int, float)) or isinstance(row["edit_seconds"], bool)
                or not math.isfinite(row["edit_seconds"]) or row["edit_seconds"] < 0
                or sha(path) != row["sha256"]):
            raise ValueError("Invalid or changed reference frame")
        with Image.open(path) as im:
            if im.format not in ("PNG", "JPEG") or im.getexif() or getattr(im,"n_frames",1)!=1:
                raise ValueError("Use single, metadata-free stills")
            im.load()
        files.append(path)
    if len({r["sha256"] for r in refs}) != len(files):
        raise ValueError("Use distinct reference stills")
    if sha(video) != digest:
        raise ApprovalError("Export changed. Review the new cut in Studio.")

    def ensure_approved():
        approval(video, digest, token)
        if plan.is_symlink() or sha(plan) != plan_digest:
            raise ValueError("Thumbnail plan changed during generation. Review before resuming.")

    if generate is None:
        from gemini_web import generate
    if review is None:
        from gemini_web import review
    from gemini_gallery import register
    import thumbnail_preferences
    key = hashlib.sha256(json.dumps({"pipeline": 3, "plan": spec}, sort_keys=True).encode()).hexdigest()[:20]
    folder = video.parent / "Gemini" / video.stem / key
    if not folder.resolve().is_relative_to(video.parent):
        raise ValueError("Unsafe output directory")
    size = (1080,1920) if vertical else (1280,720)
    layout = ("9:16 portrait. Use a black text shadow. Keep text and gestures inside the centered 3:4 crop."
              if vertical else "16:9 landscape. Place the headline at lower left with a black shadow. "
              "Keep bottom right clear for the time badge.")
    with closing(sqlite3.connect(case / ".thumbnail-lock.sqlite", timeout=600)) as lock, lock:
        lock.execute("BEGIN EXCLUSIVE")
        ensure_approved()
        folder.mkdir(parents=True, exist_ok=True)
        # Only neutral names and stripped pixels leave the case folder.
        clean = []
        for i,(file,row) in enumerate(zip(files,refs),1):
            data = file.read_bytes()
            if hashlib.sha256(data).hexdigest()!=row["sha256"]:
                raise ValueError("Reference changed before submission")
            dest = folder / f"ref{i}.png"
            with Image.open(io.BytesIO(data)) as im:
                pixels = im.convert("RGB")
                pixels.info.clear()
                pixels.save(dest)
            clean.append(dest)
        candidates = []
        for letter, concept in zip("ABCDEFGHI", concepts):
            concept = {**concept, "headline": concept["headline"].upper()}
            selected = [clean[index - 1] for index in concept["refs"]]
            context = " ".join(f"Still {position}: {refs[index - 1]['shows']}."
                               for position, index in enumerate(concept["refs"], 1))
            prompt = (
                f"Generate one full-bleed photorealistic documentary thumbnail. {layout} "
                f"Verified case context: {spec['brief']} Reviewed stills: {context} "
                f"Depict this specific moment and composition: {concept['scene']} "
                f"Render this exact headline: {concept['headline']!r}. "
                "Use bold, highly legible white and yellow text that reads at phone size. "
                "Use natural photographic detail, expressive subjects and clean contrast. "
                "Preserve the referenced interaction, positions, clothing and general builds. "
                "Give everyone visibly different fictional faces. Keep separate moments distinct. "
                "No illustration, cartoon styling, invented evidence, identities, outcomes, watermarks or other text."
            )
            candidate = evaluate_concept(
                case, folder, letter, concept, selected, prompt, digest, size, vertical,
                candidates, generate, review, ensure_approved,
            )
            if candidate is not None:
                candidates.append(candidate)
        if len(candidates) < count:
            raise ValueError(f"Only {len(candidates)} of {count} required Gemini finalists passed review")
        selection = folder / "finalists.json"
        if selection.exists():
            saved = read(selection)
            by_name = {item["image"].name: item for item in candidates}
            if (not isinstance(saved, list) or len(saved) != count
                    or any(not isinstance(name, str) or name not in by_name for name in saved)
                    or len(set(saved)) != count):
                raise ValueError("Saved Gemini finalists do not match the reviewed candidates")
            finalists = [by_name[name] for name in saved]
        else:
            ranked = sorted(candidates, key=lambda item: (
                -(item["score"] + thumbnail_preferences.bonus(item["tags"])), item["image"].name
            ))
            finalists = ranked[:count]
            write(selection, [item["image"].name for item in finalists])
        images = [item["image"] for item in finalists]
        if sha(video) != digest:
            raise ValueError("Export changed during thumbnail generation")
        cut = register(video, images, digest, guard=ensure_approved)
        thumbnail_preferences.record(video, digest, images, [item["tags"] for item in finalists])
        return f"{count} Gemini options for {cut or 'pending Studio ingest'}"


def validate_concepts(brief, refs, concepts, minimum, maximum):
    from thumbnail_preferences import TAGS

    if (not isinstance(brief, str) or not brief.strip() or not isinstance(refs, list)
            or len(refs) < 3 or not isinstance(concepts, list)
            or not minimum <= len(concepts) <= maximum):
        raise ValueError(f"Expected a verified brief, reviewed frames and {minimum}–{maximum} concepts")
    scenes = set()
    headlines = set()
    for concept in concepts:
        if not isinstance(concept, dict):
            raise ValueError("Expected structured thumbnail concepts")
        headline, scene = concept.get("headline"), concept.get("scene")
        indices, tags = concept.get("refs"), concept.get("tags")
        if (not isinstance(headline, str) or not 2 <= len(headline.split()) <= 5
                or not isinstance(scene, str) or not scene.strip()
                or not isinstance(indices, list) or not 3 <= len(indices) <= 5
                or any(type(i) is not int or not 1 <= i <= len(refs) for i in indices)
                or len(set(indices)) != len(indices) or not isinstance(tags, list)
                or not tags or any(not isinstance(tag, str) or tag not in TAGS for tag in tags)):
            raise ValueError("Each concept needs a 2–5 word headline, scene, 3–5 distinct reference indices and tags")
        scenes.add(" ".join(scene.casefold().split()))
        headlines.add(" ".join(headline.casefold().split()))
    if len(scenes) != len(concepts) or len(headlines) != len(concepts):
        raise ValueError("Use distinct scenes and headlines for thumbnail concepts")


def signature(image):
    small = image.resize((16, 16), Image.Resampling.LANCZOS)
    pixels = small.tobytes()
    grid = tuple(zip(pixels[::3], pixels[1::3], pixels[2::3]))
    grayscale = small.convert("L").tobytes()
    edges = tuple(grayscale[i] > grayscale[i + 1] for i in range(255) if i % 16 != 15)
    return grid, edges


def near_duplicate(first, second):
    colors_a, edges_a = first
    colors_b, edges_b = second
    color_difference = sum(abs(a - b) for x, y in zip(colors_a, colors_b) for a, b in zip(x, y))
    edge_difference = sum(a != b for a, b in zip(edges_a, edges_b))
    return color_difference <= 9 * 3 * len(colors_a) and edge_difference <= len(edges_a) * .12


def evaluate_concept(case, folder, letter, concept, refs, prompt, digest, size, vertical,
                     candidates, generate, review, ensure_approved):
    fixes = []
    for attempt in range(1, 4):
        stem = f"{letter}-{attempt}"
        raw = folder / f"{stem}-original.png"
        provenance = folder / f"{stem}-generation.json"
        image = folder / f"{stem}.jpg"
        record = folder / f"{stem}.json"
        attempt_prompt = prompt
        if fixes:
            attempt_prompt += " Correct the prior version: " + " ".join(fixes)
        binding = dict(prompt=attempt_prompt, video_sha256=digest,
                       references=[dict(file=ref.name, sha256=sha(ref)) for ref in refs])
        if provenance.exists():
            original = read(provenance)
            if any(original.get(k) != v for k, v in binding.items()) or sha(raw) != original["raw_sha256"]:
                raise ValueError("Saved Gemini original changed. Use a new reviewed plan.")
        else:
            ensure_approved()
            url = generate(case, attempt_prompt, refs, raw)
            original = dict(**binding, chat=url, raw_sha256=sha(raw), provider="Gemini web")
            write(provenance, original)
        output = None
        if record.exists():
            verdict = read(record)
            if verdict["generation"] != original or (verdict["sha256"] and sha(image) != verdict["sha256"]):
                raise ValueError("Saved Gemini review or artwork changed. Use a new reviewed plan.")
            if verdict["sha256"]:
                with Image.open(image) as stored:
                    output = stored.convert("RGB")
        else:
            score = 0
            try:
                with Image.open(raw) as source:
                    if abs((source.width / source.height) / (size[0] / size[1]) - 1) > .06:
                        issues = ["Use the exact requested aspect ratio."]
                    else:
                        output = ImageOps.fit(source.convert("RGB"), size, Image.Resampling.LANCZOS)
            except OSError:
                issues = ["Return a valid, fully decodable image."]
            if output is not None:
                output.info.clear()
                output.save(image, quality=96)
                phone = output.copy()
                phone.thumbnail((180, 320) if vertical else (320, 180))
                phone.save(folder / f"{stem}-phone.png")
                if vertical:
                    ImageOps.fit(output, (180, 240)).save(folder / f"{stem}-crop.png")
                with Image.open(image) as stored:
                    output = stored.convert("RGB")
                if any(near_duplicate(signature(output), item["signature"]) for item in candidates):
                    issues = ["Use a visually distinct composition and framing."]
                else:
                    ensure_approved()
                    result = review(case, attempt_prompt, refs, image, concept["headline"], vertical)
                    score, issues = result["score"], result["issues"]
                    if (type(score) not in (int, float) or not 0 <= score <= 100
                            or not isinstance(issues, list)
                            or any(not isinstance(issue, str) or not issue.strip() for issue in issues)):
                        raise ValueError("Invalid Gemini review result")
                    if score < 75 and not issues:
                        issues = ["Improve photographic realism, scene fidelity and headline legibility."]
            verdict = dict(generation=original, score=score, issues=issues,
                           sha256=sha(image) if output is not None else None, tags=concept["tags"])
            write(record, verdict)
        if not verdict["issues"] and verdict["score"] >= 75:
            return dict(image=image, signature=signature(output), score=verdict["score"], tags=concept["tags"])
        fixes = verdict["issues"]
    return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Private edited MP4 with adjacent .thumbnails.json")
    parser.add_argument("--extract", type=float, nargs="+", help="Local reference candidates at edit seconds")
    args = parser.parse_args()
    from thumbnail_recovery import run
    if args.extract:
        print(extract(args.video, args.extract))
    else:
        from thumbnail_jobs import ApprovalError

        try:
            print(run(args.video))
        except ApprovalError as error:
            parser.exit(2, f"thumbnails: {error}\n")
