"""Create Gemini thumbnails for an edited export and bind them to Studio."""
import argparse
import io
from contextlib import closing
import hashlib
import json
from pathlib import Path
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
    from render import FFMPEG
    if not 2 <= len(times) <= 5 or len(set(times)) != len(times) or any(
            not math.isfinite(x) or x < 0 for x in times):
        raise ValueError("Supply two to five distinct elapsed edit times in seconds")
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
            subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-n", "-ss", str(t), "-i",
                            str(video), "-frames:v", "1", "-map_metadata", "-1", str(file)], check=True)
        if not file.is_file() or file.resolve().parent != folder.resolve():
            raise ValueError("No local frame at that time")
        rows.append(dict(file=file.relative_to(video.parent).as_posix(), edit_seconds=t,
                         sha256=sha(file), source="", shows=""))
    spec["references"] = rows
    write(plan,spec)
    return f"Review exported stills and fill in {plan}"


def create(video, *, generate=None, draft_only=False, expected=None):
    """Both production and Studio call this hook. Never send an unreviewed draft."""
    video = Path(video).resolve(strict=True)
    plan = video.with_suffix(".thumbnails.json")
    case = video.parent.parent
    if (case.parent != Path("deliverables").resolve() or video.parent.name not in ("Long-form", "Shorts")
            or video.suffix.lower() != ".mp4"):
        if plan.exists():
            raise ValueError("Use the case Long-form or Shorts export directory")
        return "outside case packaging"
    vertical = video.parent.name == "Shorts"
    count = 2 if vertical else 3
    if not plan.exists():
        draft = dict(video_sha256=sha(video), approved_for_gemini=False, brief="",
                     references=[dict(file="", sha256="", edit_seconds=None, source="", shows="") for _ in range(3)],
                     concepts=[""] * count)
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
    spec = read(plan)
    if not isinstance(spec, dict):
        raise ValueError("Legacy source plans are archived. Supply a reviewed export sidecar.")
    if spec.get("approved_for_gemini") is not True:
        return f"Pending reference review in {plan}"
    digest = sha(video)
    if expected is not None and expected != digest:
        raise ValueError("Studio video binding changed")
    catalog = Path("analysis/human-review/catalog.json")
    if catalog.is_file():
        for cut in read(catalog):
            if Path(cut["video"]).resolve() == video and (
                    cut["sha256"] != digest or cut.get("withheld") or cut.get("deferred")):
                raise ValueError("Studio cut is held or mismatched")
    if spec["video_sha256"] != digest:
        raise ValueError("Export changed. Review the new cut and its frames.")
    refs, concepts = spec["references"], spec["concepts"]
    if (not spec["brief"].strip() or not 2 <= len(refs) <= 5 or len(concepts) != count
            or len(set(x.strip().casefold() for x in concepts if x.strip())) != count):
        raise ValueError(f"Expected a verified brief, 2–5 reviewed frames and {count} distinct concepts")
    files = []
    for row in refs:
        path = (plan.parent / row["file"]).resolve(strict=True)
        if (not path.is_relative_to(video.parent) or path.suffix.lower() not in (".png", ".jpg", ".jpeg")
                or not row["source"].strip() or not row["shows"].strip()
                or not isinstance(row["edit_seconds"], (int, float)) or not row["edit_seconds"] >= 0
                or sha(path) != row["sha256"]):
            raise ValueError("Invalid or changed reference frame")
        with Image.open(path) as im:
            if im.format not in ("PNG", "JPEG") or im.getexif() or getattr(im,"n_frames",1)!=1:
                raise ValueError("Use single, metadata-free stills")
            im.load()
        files.append(path)
    if len({r["sha256"] for r in refs}) != len(files):
        raise ValueError("Use distinct reference stills")
    if generate is None:
        from gemini_web import generate
    from gemini_gallery import register
    key = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:20]
    folder = video.parent / "Gemini" / video.stem / key
    if not folder.resolve().is_relative_to(video.parent):
        raise ValueError("Unsafe output directory")
    folder.mkdir(parents=True, exist_ok=True)
    size = (1080,1920) if vertical else (1280,720)
    layout = ("9:16 portrait. Keep text and gestures inside the centered 3:4 crop."
              if vertical else "16:9 landscape. Keep bottom right clear for the time badge.")
    context = " ".join(f"Frame {n}: {r['shows']}" for n,r in enumerate(refs,1))
    with closing(sqlite3.connect(case / ".thumbnail-lock.sqlite", timeout=600)) as lock, lock:
        lock.execute("BEGIN EXCLUSIVE")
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
        results, seen = [], set()
        for letter,concept in zip("ABC",concepts):
            prompt = (f"Generate one full-bleed documentary thumbnail illustration. {layout} "
                      f"Verified case brief: {spec['brief']} {context} Concept: {concept} "
                      "Use reference positions, general builds and clothing. Give everyone visibly different fictional faces. "
                      "Keep separate moments distinct. No invented evidence, outcomes, watermarks or extra text.")
            image = folder / f"{letter}.jpg"
            record = folder / f"{letter}.json"
            if record.exists():
                old = read(record)
                if old["prompt"] != prompt or sha(image) != old["sha256"]:
                    raise ValueError("Saved option changed. Use a new reviewed plan.")
            else:
                raw = folder / f"{letter}-original.png"
                url = generate(case, prompt, clean, raw)
                with Image.open(raw) as im:
                    if abs((im.width / im.height) / (size[0]/size[1]) - 1) > .06:
                        raise ValueError("Gemini returned the wrong aspect ratio")
                    output = ImageOps.fit(im.convert("RGB"), size, Image.Resampling.LANCZOS)
                    output.save(image, quality=96)
                    output.thumbnail((180,320) if vertical else (320,180))
                    output.save(folder / f"{letter}-phone.png")
                if sha(image) in seen:
                    raise ValueError("Gemini repeated an earlier option")
                write(record, dict(prompt=prompt, chat=url, video_sha256=digest,
                                   sha256=sha(image), review="pending", provider="Gemini web"))
            seen.add(sha(image))
            results.append(image)
        if len(seen) != count:
            raise ValueError("Duplicate options")
        cut = register(video, results, digest)
        return f"{count} Gemini options for {cut or 'pending Studio ingest'}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Private edited MP4 with adjacent .thumbnails.json")
    parser.add_argument("--extract", type=float, nargs="+", help="Local reference candidates at edit seconds")
    args = parser.parse_args()
    print(extract(args.video, args.extract) if args.extract else create(args.video))
