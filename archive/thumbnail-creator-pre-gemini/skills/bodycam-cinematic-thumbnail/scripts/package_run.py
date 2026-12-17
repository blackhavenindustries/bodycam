"""Validate selected ImageGen renders and assemble the private package."""

import hashlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageOps

from gallery import write_gallery


def _generated_roots() -> set[Path]:
    roots = {Path.home() / ".codex" / "generated_images"}
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        roots.add(Path(codex_home).expanduser() / "generated_images")
    return {root.resolve() for root in roots}


def _read_render(value: str, roots: set[Path]) -> tuple[bytes, Image.Image, str]:
    source = Path(value)
    if not source.is_absolute() or source.suffix.lower() != ".png":
        raise ValueError("Select an explicit absolute path to a generated PNG.")
    source = source.resolve(strict=True)
    if not any(source.is_relative_to(root) for root in roots) or not source.is_file():
        raise ValueError("Selected PNG is outside the local generated_images directory.")
    data = source.read_bytes()
    with Image.open(io.BytesIO(data)) as image:
        if image.format != "PNG" or image.n_frames != 1:
            raise ValueError("Selected render must be a single-frame PNG.")
        image.verify()
    with Image.open(io.BytesIO(data)) as image:
        oriented = ImageOps.exif_transpose(image)
        width, height = oriented.size
        if width < 1280 or height < 720 or abs(width * 9 / (height * 16) - 1) > .01:
            raise ValueError(f"Expected a render at least 1280 × 720 within 1% of 16:9, got {width} × {height}.")
        rgba = oriented.convert("RGBA")
        pixels = Image.new("RGB", rgba.size, "#18191b")
        pixels.paste(rgba, mask=rgba.getchannel("A"))
    digest = hashlib.sha256(f"{width}x{height}:".encode("ascii"))
    digest.update(pixels.tobytes())
    return data, pixels, digest.hexdigest()


def _save_preview(pixels: Image.Image, path: Path) -> None:
    preview = ImageOps.fit(pixels, (1280, 720), method=Image.Resampling.LANCZOS)
    for quality in (95, 85, 70, 50):
        preview.save(path, format="JPEG", quality=quality, optimize=True)
        if path.stat().st_size < 2_000_000:
            return
    raise ValueError("Could not encode preview below 2 MB.")


def _save_phone_proof(stage: Path, items: list, pick: str) -> None:
    margin, header, slot_height = 12, 36, 213
    rows = (len(items) + 1) // 2
    proof = Image.new("RGB", (640 + 3 * margin, header + rows * slot_height), "#18191b")
    draw = ImageDraw.Draw(proof)
    draw.text((margin, 12), "PRIVATE REVIEW  /  AI DRAMATIZATION", fill="#ffd64d")
    for index, item in enumerate(items):
        x = margin + (index % 2) * (320 + margin)
        y = header + (index // 2) * slot_height
        label = f'Option {item["id"]}'
        if item["id"] == pick:
            label += "  /  Suggested pick"
        draw.text((x, y), label, fill="#f5f3ec")
        with Image.open(stage / item["preview"]) as image:
            proof.paste(image.resize((320, 180), Image.Resampling.LANCZOS), (x, y + 18))
    proof.save(stage / "phone-proof.jpg", format="JPEG", quality=92, optimize=True)


def finish(run: Path, brief: dict, jobs: list, refs: list[Path], decisions: dict, dest: Path) -> None:
    """Package an explicit visually reviewed decision for every prepared job."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Output already exists: {dest}")
    records = decisions["items"]
    selected = {row["id"]: row for row in records}
    job_ids = {job["id"] for job in jobs}
    if not jobs or selected.keys() != job_ids or len(records) != len(job_ids):
        raise ValueError("Provide exactly one decision per prepared job.")
    pick = decisions["pick"]
    if pick not in job_ids:
        raise ValueError("The suggested pick must match a prepared job id.")

    roots = _generated_roots()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".thumbnail-package-", dir=dest.parent) as temporary:
        stage = Path(temporary) / "package"
        (stage / "references").mkdir(parents=True)
        references = []
        for index, source in enumerate(refs, start=1):
            reference = f"references/{index:02d}.jpeg"
            data = source.read_bytes()
            with Image.open(io.BytesIO(data)) as image:
                if image.format != "JPEG":
                    raise ValueError(f"Reference {index} is not a JPEG.")
                image.load()
            (stage / reference).write_bytes(data)
            references.append({"file": reference, "sha256": hashlib.sha256(data).hexdigest()})

        items = []
        fingerprints = set()
        prompts = ["# Generation prompts", "", "Private review · AI dramatization", ""]
        for job, plan in zip(jobs, brief["items"], strict=True):
            item_id = job["id"]
            decision = selected[item_id]
            review = decision["review"]
            if not isinstance(review, str) or not review.strip():
                raise ValueError(f"Option {item_id} requires a visual review.")
            data, pixels, fingerprint = _read_render(decision["file"], roots)
            if fingerprint in fingerprints:
                raise ValueError(f"Option {item_id} duplicates another option's pixels.")
            fingerprints.add(fingerprint)
            original = f"{item_id}.png"
            preview = f"{item_id}.jpg"
            (stage / original).write_bytes(data)
            _save_preview(pixels, stage / preview)
            reference = references[plan["ref"] - 1]["file"]
            items.append({
                "id": item_id,
                "headline": plan["headline"],
                "evidence": plan["evidence"],
                "scene": plan["scene"],
                "image": original,
                "preview": preview,
                "reference": reference,
                "review": review.strip(),
                "width": pixels.width,
                "height": pixels.height,
                "sha256": hashlib.sha256(data).hexdigest(),
                "preview_sha256": hashlib.sha256((stage / preview).read_bytes()).hexdigest(),
            })
            prompt = job["prompt"]
            for source, packaged in zip(refs, references, strict=True):
                for spelling in {str(source), source.as_posix()}:
                    prompt = prompt.replace(spelling, packaged["file"])
            prompts.extend([f"## Option {item_id}", "", f"Matching reference: `{reference}`", "", prompt, ""])
            correction = decision.get("correction")
            if correction:
                prompts.extend(["### Correction prompt", "", correction, ""])

        _save_phone_proof(stage, items, pick)
        manifest = {
            **{key: brief[key] for key in ("case_id", "title", "duration", "evidence_base", "competitors", "angles")},
            "schema_version": 1,
            "run_id": run.name,
            "status": "private-unapproved",
            "ai_dramatization": True,
            "pick": pick,
            "items": items,
            "references": references,
            "phone_proof": "phone-proof.jpg",
            "phone_proof_sha256": hashlib.sha256((stage / "phone-proof.jpg").read_bytes()).hexdigest(),
            "prompts": "prompts.md",
        }
        (stage / "prompts.md").write_text("\n".join(prompts), encoding="utf-8")
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        write_gallery(stage, manifest)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Output already exists: {dest}")
        stage.rename(dest)
