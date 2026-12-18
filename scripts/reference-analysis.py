#!/usr/bin/env python3
"""Measure a local reference edit and preserve reviewer observations separately."""

import argparse
import csv
import io
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import math

from PIL import Image, ImageChops, ImageDraw, ImageStat
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELDS = (
    "opening_first_30_seconds",
    "camera_switches",
    "cards",
    "captions",
    "sound_and_music",
    "replays",
    "ending",
    "transitions",
    "framing",
    "color",
    "pacing",
)


def executable(name):
    found = shutil.which(name)
    local = min((ROOT / "tools" / "ffmpeg").rglob(name + ".exe"), key=lambda path: ("master" in str(path).lower(), str(path)), default=None)
    if not found and not local:
        raise ValueError(f"{name} not found on PATH or under tools/ffmpeg")
    return found or str(local)


def run(command):
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise ValueError(f"Command failed: {result.stderr[-2000:]}")
    return result


def measure(media):
    probe = json.loads(
        run(
            [
                executable("ffprobe"),
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(media),
            ]
        ).stdout
    )
    video = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    if not video:
        raise ValueError("Reference has no video stream")
    duration = float(probe["format"]["duration"])
    if duration <= 0:
        raise ValueError("Reference duration must be positive")
    # Scene changes are candidates, not verified cuts or camera changes.
    result = run(
        [
            executable("ffmpeg"),
            "-nostdin",
            "-hide_banner",
            "-i",
            str(media),
            "-map",
            "0:v:0",
            "-vf",
            "scale=320:-2,select='gt(scene,0.3)',showinfo",
            "-fps_mode",
            "vfr",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    cuts = sorted(
        {
            float(t)
            for t in re.findall(r"pts_time:([\d.]+)", result.stderr)
            if 0 < float(t) < duration
        }
    )
    boundaries = [0.0, *cuts, duration]
    return {
        "reference_file": str(media.resolve()),
        "duration_seconds": duration,
        "width": video.get("width"),
        "height": video.get("height"),
        "frame_rate": video.get("avg_frame_rate"),
        "audio_present": any(s["codec_type"] == "audio" for s in probe["streams"]),
        "candidate_scene_changes_seconds": cuts,
        "candidate_shot_durations_seconds": [
            round(b - a, 3) for a, b in zip(boundaries, boundaries[1:])
        ],
        "scene_detection": "FFmpeg scene threshold 0.3; candidates require visual review and can miss cuts or flag motion.",
    }


def sample_cues(media, output, duration, audio_present):
    # Limit review artifacts and pair comparisons for long reference videos.
    interval = max(1, math.ceil(duration / 120))
    with tempfile.TemporaryDirectory() as temp:
        pattern = str(Path(temp) / "frame-%04d.jpg")
        run(
            [
                executable("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(media),
                "-map",
                "0:v:0",
                "-vf",
                f"fps=1:start_time=0:round=down,select='lt(t,30)+gte(t,{max(0,
                                                                         duration - 30)})+not(mod(n,{interval}))',scale=320:-2",
                "-fps_mode",
                "vfr",
                "-frame_pts",
                "1",
                "-q:v",
                "3",
                pattern,
            ]
        )
        frames = sorted(
            Path(temp).glob("frame-*.jpg"),
            key=lambda path: int(path.stem.split("-")[-1]),
        )
        frame_times = [int(path.stem.split("-")[-1]) for path in frames]
        samples = []
        thumbs = []
        for i, path in enumerate(frames):
            image = Image.open(path).convert("RGB")
            small = image.resize((32, 18))
            mean = ImageStat.Stat(small).mean
            gray = small.convert("L")
            diff = (
                None
                if not thumbs
                else round(
                    ImageStat.Stat(ImageChops.difference(gray, thumbs[-1])).mean[0], 2
                )
            )
            samples.append(
                {
                    "approx_seconds": frame_times[i],
                    "mean_rgb": [round(x) for x in mean],
                    "difference_from_previous": diff,
                }
            )
            thumbs.append(gray)
        pairs = []
        for i, a in enumerate(thumbs):
            for j in range(i + 1, len(thumbs)):
                if frame_times[j] - frame_times[i] < 10:
                    continue
                difference = ImageStat.Stat(ImageChops.difference(a, thumbs[j])).mean[0]
                if difference <= 3:
                    pairs.append(
                        {
                            "times_seconds": [frame_times[i], frame_times[j]],
                            "grayscale_difference": round(difference, 2),
                        }
                    )
        pairs.sort(key=lambda p: p["grayscale_difference"])
        ocr_samples = []
        tesseract = shutil.which("tesseract") or (
            str(Path("C:/Program Files/Tesseract-OCR/tesseract.exe"))
            if Path("C:/Program Files/Tesseract-OCR/tesseract.exe").exists()
            else None
        )
        if tesseract:
            # At most 48 frames; OCR confidence applies to recognized text, not captions.
            stride = max(1, math.ceil(len(frames) / 48))
            for i in range(0, len(frames), stride):
                result = subprocess.run(
                    [tesseract, str(frames[i]), "stdout", "--psm", "11", "tsv"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if result.returncode:
                    raise ValueError(f"Tesseract failed: {result.stderr[-500:]}")
                rows = list(csv.DictReader(io.StringIO(result.stdout), delimiter="\t"))
                words = [
                    r
                    for r in rows
                    if r.get("text", "").strip() and float(r.get("conf", -1)) >= 50
                ]
                if words:
                    height = Image.open(frames[i]).height
                    boxes = [
                        {
                            "x": int(r["left"]),
                            "y": int(r["top"]),
                            "width": int(r["width"]),
                            "height": int(r["height"]),
                            "ocr_confidence": round(float(r["conf"]), 1),
                        }
                        for r in words
                    ]
                    ocr_samples.append(
                        {
                            "approx_seconds": frame_times[i],
                            "frame_size": [320, height],
                            "word_boxes": boxes,
                            "lower_third_word_count": sum(
                                b["y"] + b["height"] / 2 >= height * 2 / 3
                                for b in boxes
                            ),
                        }
                    )
        sheets = []
        for page in range(0, len(frames), 30):
            group = frames[page : page + 30]
            sheet = Image.new("RGB", (960, math.ceil(len(group) / 3) * 205), "#202020")
            draw = ImageDraw.Draw(sheet)
            for n, path in enumerate(group):
                picture = Image.open(path).convert("RGB")
                picture.thumbnail((310, 175))
                x, y = (n % 3) * 320, (n // 3) * 205
                sheet.paste(picture, (x, y))
                draw.text((x + 4, y + 178), f"~{frame_times[page + n]}s", fill="white")
            name = f"contact-sheet-{page // 30 + 1:02d}.jpg"
            sheet.save(output / name, quality=85)
            sheets.append(name)
    quiet = []
    levels = []
    if audio_present:
        audio = run(
            [
                executable("ffmpeg"),
                "-nostdin",
                "-hide_banner",
                "-i",
                str(media),
                "-map",
                "0:a:0",
                "-af",
                "aresample=48000,asetnsamples=n=48000:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
                "-vn",
                "-f",
                "null",
                "-",
            ]
        ).stderr
        times = re.findall(
            r"pts_time:([\d.]+).*?lavfi.astats.Overall.RMS_level=(-?inf|-?[\d.]+)",
            audio,
            re.S,
        )
        for t, value in times:
            db = None if value == "-inf" else float(value)
            levels.append({"start_seconds": round(float(t), 3), "rms_dbfs": db})
        quiet = [
            x["start_seconds"]
            for x in levels
            if x["rms_dbfs"] is None or x["rms_dbfs"] <= -40
        ]
    changes = []
    for i in range(1, len(levels)):
        previous = (
            levels[i - 1]["rms_dbfs"] if levels[i - 1]["rms_dbfs"] is not None else -100
        )
        current = levels[i]["rms_dbfs"] if levels[i]["rms_dbfs"] is not None else -100
        if abs(current - previous) >= 10:
            changes.append(
                {
                    "start_seconds": levels[i]["start_seconds"],
                    "delta_db": round(current - previous, 1),
                }
            )
    static = [
        samples[i]["approx_seconds"]
        for i in range(1, len(samples))
        if samples[i]["difference_from_previous"] <= 2
    ]
    return {
        "middle_sample_interval_seconds": interval,
        "samples": samples,
        "text_detection": {
            "status": (
                "sampled OCR" if tesseract else "unavailable: Tesseract not found"
            ),
            "frames_examined": len(range(0, len(frames), stride)) if tesseract else 0,
            "frames_with_text": ocr_samples,
            "confidence_note": "OCR word confidence is not confidence that text is a caption or card; font, color and intent require review.",
        },
        "static_frame_candidates_seconds": static,
        "near_repeat_candidates": pairs[:100],
        "contact_sheets": sheets,
        "quiet_audio_window_starts_seconds": quiet,
        "audio_level_changes": changes,
        "audio_window_seconds": 1,
        "audio_cues_status": (
            "measured first audio stream" if audio_present else "no audio stream"
        ),
        "opening": {
            "range_seconds": [0, min(30, duration)],
            "sample_times_seconds": [
                x["approx_seconds"] for x in samples if x["approx_seconds"] < 30
            ],
        },
        "ending": {
            "range_seconds": [max(0, duration - 30), duration],
            "sample_times_seconds": [
                x["approx_seconds"]
                for x in samples
                if x["approx_seconds"] >= duration - 30
            ],
        },
    }


def scene_card_cues(media, duration, cuts):
    """Check text and persistence just after each candidate transition."""
    tesseract = shutil.which("tesseract") or (
        str(Path("C:/Program Files/Tesseract-OCR/tesseract.exe"))
        if Path("C:/Program Files/Tesseract-OCR/tesseract.exe").exists()
        else None
    )
    if not tesseract:
        return {
            "status": "unavailable: Tesseract not found",
            "scenes": None,
            "candidate_count": None,
        }
    boundaries = [0.0] + sorted(cuts) + [duration]
    scenes = []
    with tempfile.TemporaryDirectory() as temp:
        for start, end in zip(boundaries, boundaries[1:]):
            if end - start < 2.5:
                continue
            times = [start + 0.5, start + 2.0]
            frames = []
            for index, time in enumerate(times):
                path = Path(temp) / f"{index}.png"
                run(
                    [
                        executable("ffmpeg"),
                        "-nostdin",
                        "-v",
                        "error",
                        "-ss",
                        str(time),
                        "-i",
                        str(media),
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=640:-2",
                        "-y",
                        str(path),
                    ]
                )
                with Image.open(path) as im:
                    frames.append(im.convert("RGB").copy())
            diff = round(
                ImageStat.Stat(
                    ImageChops.difference(
                        frames[0].convert("L").resize((64, 36)),
                        frames[1].convert("L").resize((64, 36)),
                    )
                ).mean[0],
                2,
            )
            ocr = run(
                [tesseract, str(Path(temp) / "1.png"), "stdout", "--psm", "11", "tsv"]
            )
            rows = csv.DictReader(io.StringIO(ocr.stdout), delimiter="\t")
            words = [
                row
                for row in rows
                if row.get("text", "").strip() and float(row.get("conf", -1)) >= 50
            ]
            candidate = diff <= 2 and len(words) >= 2
            scenes.append(
                {
                    "scene_start_seconds": round(start, 3),
                    "scene_end_seconds": round(end, 3),
                    "sample_times_seconds": [round(t, 3) for t in times],
                    "grayscale_difference": diff,
                    "ocr_words": len(words),
                    "card_candidate": candidate,
                }
            )
    return {
        "status": "low-confidence candidates; review required",
        "scenes": scenes,
        "candidate_count": sum(scene["card_candidate"] for scene in scenes),
        "basis": "One check per candidate-cut-bounded scene: two frames 1.5 seconds apart, grayscale difference <= 2/255 and at least two OCR words. Static footage and overlays can resemble cards; animation and missed cuts can hide cards.",
    }


def group_replay_pairs(pairs, interval):
    """Cluster sampled frame pairs by both source and repeated-time proximity."""
    groups = []
    gap = max(2, interval * 2)
    for pair in sorted(pairs, key=lambda x: x["times_seconds"]):
        a, b = pair["times_seconds"]
        matching = [
            group
            for group in groups
            if any(abs(a - x) <= gap and abs(b - y) <= gap for x, y in group)
        ]
        if matching:
            merged = [(a, b)]
            for group in matching:
                merged.extend(group)
                groups.remove(group)
            groups.append(merged)
        else:
            groups.append([(a, b)])
    return [
        {
            "first_range_seconds": [min(a for a, b in group), max(a for a, b in group)],
            "second_range_seconds": [
                min(b for a, b in group),
                max(b for a, b in group),
            ],
            "sample_pair_count": len(group),
        }
        for group in groups
    ]


def local_speech_cues(media, duration, audio_present):
    if not audio_present:
        return {
            "status": "no audio stream",
            "speech_intervals_seconds": [],
            "speech_ratio": None,
        }
    python = ROOT / "tools" / "venv" / "Scripts" / "python.exe"
    if not python.exists():
        return {
            "status": "unavailable: local VAD environment not installed",
            "speech_intervals_seconds": None,
            "speech_ratio": None,
        }
    with tempfile.TemporaryDirectory() as temp:
        wav = Path(temp) / "audio.wav"
        run(
            [
                executable("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(media),
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(wav),
            ]
        )
        result = run(
            [str(python), str(ROOT / "scripts" / "reference-vad.py"), str(wav)]
        )
        vad_result = json.loads(result.stdout)
        intervals = vad_result["speech_intervals"]
    total = sum(end - start for start, end in intervals)
    return {
        "status": "Silero VAD candidate speech, threshold 0.5; not narration detection",
        "speech_intervals_seconds": intervals,
        "tonal_windows": vad_result["tonal_windows"],
        "speech_ratio": round(total / duration, 4),
        "first_speech_seconds": intervals[0][0] if intervals else None,
        "confidence": "model threshold 0.5, uncalibrated for this reference; review required",
    }


def temporal_summaries(measurements, speech):
    duration = measurements["duration_seconds"]
    cues = measurements["review_cues"]
    sections = {}
    for name, start, end in (
        ("opening", 0, min(30, duration)),
        ("ending", max(0, duration - 30), duration),
    ):
        speech_intervals = speech.get("speech_intervals_seconds")
        sections[name] = {
            "range_seconds": [start, end],
            "candidate_scene_changes_seconds": [
                t
                for t in measurements["candidate_scene_changes_seconds"]
                if start <= t < end
            ],
            "candidate_speech_seconds": (
                None
                if speech_intervals is None
                else round(
                    sum(
                        max(0, min(end, b) - max(start, a)) for a, b in speech_intervals
                    ),
                    2,
                )
            ),
            "ocr_text_sample_times_seconds": [
                x["approx_seconds"]
                for x in cues["text_detection"]["frames_with_text"]
                if start <= x["approx_seconds"] < end
            ],
            "quiet_window_starts_seconds": [
                t for t in cues["quiet_audio_window_starts_seconds"] if start <= t < end
            ],
        }
    return sections


def heuristic_candidates(measurements, speech):
    cues = measurements["review_cues"]
    samples = {x["approx_seconds"]: x for x in cues["samples"]}
    captions, cards = [], []
    for item in cues["text_detection"]["frames_with_text"]:
        t, boxes = item["approx_seconds"], item["word_boxes"]
        sample = samples[t]
        if item["lower_third_word_count"] >= 2:
            captions.append(
                {
                    "time_seconds": t,
                    "lower_third_words": item["lower_third_word_count"],
                    "median_word_height_pixels_at_320_width": sorted(
                        x["height"] for x in boxes
                    )[len(boxes) // 2],
                    "frame_mean_rgb": sample["mean_rgb"],
                }
            )
        if (
            sample["difference_from_previous"] is not None
            and sample["difference_from_previous"] <= 2
        ):
            cards.append(t)
    card_runs = []
    for time in cards:
        if card_runs and time - card_runs[-1][-1] <= 10:
            card_runs[-1].append(time)
        else:
            card_runs.append([time])
    return {
        "narration_candidates": {
            "intervals_seconds": speech.get("speech_intervals_seconds"),
            "candidate_ratio": speech.get("speech_ratio"),
            "first_candidate_seconds": speech.get("first_speech_seconds"),
            "confidence": "low",
            "basis": "All detected speech is a broad narration search pool; dialogue and music can be included and narration missed. This ratio is not a narration estimate without identity review.",
        },
        "camera_switch_candidates": {
            "times_seconds": measurements["candidate_scene_changes_seconds"],
            "confidence": "low",
            "basis": "scene cuts only; action, camera shake and fades may trigger; same-camera edits may occur",
        },
        "caption_style_candidates": {
            "samples": captions,
            "confidence": "low",
            "basis": "OCR with at least two lower-third words; positions and height are text-box measurements, RGB is whole-frame mean, not caption color or font",
        },
        "card_candidates": {
            "sample_times_seconds": cards,
            "sample_count": len(cards),
            "estimated_candidate_runs": len(card_runs),
            "candidate_run_sample_ranges_seconds": [
                [run[0], run[-1]] for run in card_runs
            ],
            "confidence": "low",
            "basis": "OCR text on a sample similar to its previous sample; samples within 10 seconds are grouped as one estimated run; gaps, motion and overlays can merge, split or miss cards",
        },
        "replay_candidates": {
            "sample_pairs": cues["near_repeat_candidates"],
            "grouped_candidate_events": group_replay_pairs(
                cues["near_repeat_candidates"], cues["middle_sample_interval_seconds"]
            ),
            "grouped_candidate_event_count": len(
                group_replay_pairs(
                    cues["near_repeat_candidates"],
                    cues["middle_sample_interval_seconds"],
                )
            ),
            "confidence": "low",
            "basis": "near-identical low-resolution grayscale frames at least 10 seconds apart; grouped by proximity of both timestamps; static scenes are common false positives, and top-100 pair truncation can omit events",
        },
        "music_sound_candidates": {
            "tonal_windows": speech.get("tonal_windows"),
            "audio_level_changes": cues["audio_level_changes"],
            "confidence": "low",
            "basis": "tonal windows have one FFT bin holding at least 15% of spectral energy; alarms, tones and speech can qualify, and music can be missed; level changes identify sound changes only",
        },
    }


def contextual_visual_candidates(measurements):
    cards = measurements["scene_card_cues"].get("scenes")
    if cards is None:
        return {
            "status": "unavailable: card cues missing",
            "camera_switch_leads": None,
            "replay_events_excluding_cards": None,
        }
    card_scenes = [
        (x["scene_start_seconds"], x["scene_end_seconds"])
        for x in cards
        if x["card_candidate"]
    ]

    def near_card_boundary(time):
        return any(
            abs(time - a) <= 0.05 or abs(time - b) <= 0.05 for a, b in card_scenes
        )

    cuts = [
        round(t, 3)
        for t in measurements["candidate_scene_changes_seconds"]
        if not near_card_boundary(t)
    ]
    groups = measurements["heuristic_candidates"]["replay_candidates"][
        "grouped_candidate_events"
    ]

    def within_card(span):
        return any(a <= span[0] <= span[1] < b for a, b in card_scenes)

    remaining = [
        g
        for g in groups
        if not within_card(g["first_range_seconds"])
        and not within_card(g["second_range_seconds"])
    ]
    return {
        "status": "low-confidence leads after excluding candidate card scenes",
        "camera_switch_leads": cuts,
        "replay_events_excluding_cards": remaining,
        "basis": "Cuts bordering candidate cards are excluded from camera-switch leads; similar-frame groups touching a candidate card are excluded from replay leads. Real changes and replays involving cards may be lost, while same-camera cuts and static footage may remain.",
    }


def supplementary_cues(measurements):
    cues = measurements["review_cues"]
    samples = []
    for frame in cues["text_detection"]["frames_with_text"]:
        width, height = frame["frame_size"]
        lower = [
            b for b in frame["word_boxes"] if b["y"] + b["height"] / 2 >= height * 2 / 3
        ]
        if len(lower) >= 2:
            samples.append(
                {
                    "time_seconds": frame["approx_seconds"],
                    "left_fraction": round(min(b["x"] for b in lower) / width, 3),
                    "right_fraction": round(
                        max(b["x"] + b["width"] for b in lower) / width, 3
                    ),
                    "top_fraction": round(min(b["y"] for b in lower) / height, 3),
                    "bottom_fraction": round(
                        max(b["y"] + b["height"] for b in lower) / height, 3
                    ),
                    "word_count": len(lower),
                }
            )
    tonal = measurements["speech_cues"].get("tonal_windows")
    runs = []
    if tonal is not None:
        for window in tonal:
            t = window["start_seconds"]
            if runs and t <= runs[-1][1]:
                runs[-1][1] = t + 1
            else:
                runs.append([t, t + 1])
    return {
        "caption_layout_samples": samples,
        "caption_basis": "Normalized OCR text bounding rectangles in lower third; not verified captions, font, text color or continuous coverage.",
        "tonal_runs_seconds": None if tonal is None else runs,
        "tonal_basis": "Contiguous one-second tonal cues; tones, alarms and speech may qualify and music may be missed. Not a music classifier.",
    }


def card_speech_narration_candidates(measurements, speech):
    scenes = measurements["scene_card_cues"].get("scenes")
    intervals = speech.get("speech_intervals_seconds")
    if scenes is None or intervals is None:
        return {
            "status": "unavailable",
            "intervals_seconds": None,
            "candidate_ratio": None,
        }
    spans = []
    for scene in scenes:
        if not scene["card_candidate"]:
            continue
        for start, end in intervals:
            a, b = max(start, scene["scene_start_seconds"]), min(
                end, scene["scene_end_seconds"]
            )
            if a < b:
                spans.append([round(a, 3), round(b, 3)])
    seconds = sum(b - a for a, b in spans)
    return {
        "status": "low-confidence narration leads",
        "intervals_seconds": spans,
        "first_candidate_seconds": spans[0][0] if spans else None,
        "candidate_seconds": round(seconds, 3),
        "candidate_ratio": round(seconds / measurements["duration_seconds"], 4),
        "basis": "Speech activity overlapping static-text card candidates. Dialogue may play over a card; narration over footage or moving graphics is missed. This is a search heuristic, not verified narration or an upper/lower bound.",
    }


def match_voice_references(media, references, duration, speech):
    if not references:
        return {"status": "not requested", "matches": []}
    python = ROOT / "tools" / "venv" / "Scripts" / "python.exe"
    if not python.exists():
        raise ValueError("Voice matching requires tools/venv Python and NumPy")
    for reference in references:
        if not reference.is_file():
            raise ValueError(f"Voice reference does not exist: {reference}")
    with tempfile.TemporaryDirectory() as temp:
        mix = Path(temp) / "mix.wav"

        def decode(source, target):
            run(
                [
                    executable("ffmpeg"),
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(source),
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "4000",
                    "-c:a",
                    "pcm_s16le",
                    str(target),
                ]
            )

        decode(media, mix)
        decoded = []
        for i, reference in enumerate(references):
            target = Path(temp) / f"voice-{i}.wav"
            decode(reference, target)
            decoded.append(target)
        matches = json.loads(
            run(
                [
                    str(python),
                    str(ROOT / "scripts" / "reference-match-voice.py"),
                    str(mix),
                    *map(str, decoded),
                ]
            ).stdout
        )
    for match, reference in zip(matches, references):
        match["file"] = str(reference.resolve())
    intervals = sorted(
        (m["start_seconds"], m["end_seconds"])
        for m in matches
        if m["status"] == "candidate match"
    )
    union = []
    for a, b in intervals:
        if union and a <= union[-1][1]:
            union[-1][1] = max(union[-1][1], b)
        else:
            union.append([a, b])
    seconds = sum(b - a for a, b in union)
    speech_segments = speech.get("speech_intervals_seconds")
    speech_seconds = (
        None
        if speech_segments is None
        else sum(
            max(0, min(b, d) - max(a, c)) for a, b in union for c, d in speech_segments
        )
    )
    return {
        "status": "candidate matches require listening verification",
        "matches": matches,
        "matched_reference_intervals_seconds": union,
        "matched_reference_duration_seconds": round(seconds, 3),
        "matched_reference_duration_ratio": round(seconds / duration, 4),
        "speech_activity_within_matches_seconds": (
            None if speech_seconds is None else round(speech_seconds, 3)
        ),
        "speech_activity_within_matches_ratio": (
            None if speech_seconds is None else round(speech_seconds / duration, 4)
        ),
        "basis": "Normalized waveform correlation of provided exact recordings, downsampled to 4 kHz; anchor correlation >= 0.6 and full-reference correlation >= 0.08 are a candidate, not proof. Includes only supplied recordings; VAD activity is an estimate and reference intervals include pauses.",
    }


def speaker_reference_cues(media, references):
    if not references:
        return {"status": "not requested", "windows": None}
    python = ROOT / "tools" / "venv" / "Scripts" / "python.exe"
    if not python.exists():
        raise ValueError("Speaker matching requires tools/venv Python and NumPy")
    for reference in references:
        if not reference.is_file():
            raise ValueError(f"Speaker reference does not exist: {reference}")
    with tempfile.TemporaryDirectory() as temp:

        def decode(source, target):
            run(
                [
                    executable("ffmpeg"),
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(source),
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "4000",
                    "-c:a",
                    "pcm_s16le",
                    str(target),
                ]
            )

        mix = Path(temp) / "mix.wav"
        decode(media, mix)
        decoded = []
        for i, reference in enumerate(references):
            target = Path(temp) / f"reference-{i}.wav"
            decode(reference, target)
            decoded.append(target)
        values = json.loads(
            run(
                [
                    str(python),
                    str(ROOT / "scripts" / "reference-speaker.py"),
                    str(mix),
                    *map(str, decoded),
                ]
            ).stdout
        )
    candidates = [x for x in values["windows"] if x["distance"] < 3]
    return {
        "status": "experimental low-confidence speaker leads; not identity verification",
        "reference_files": [str(x.resolve()) for x in references],
        "reference_windows": values["reference_windows"],
        "window_seconds": 2,
        "distance_threshold": 3,
        "windows": values["windows"],
        "candidate_windows": candidates,
        "basis": "Nearest distance between low-resolution cepstral mean and variance in two-second windows and supplied voice references. Heuristic threshold tuned to one reference edit, not calibrated across speakers or noise; dialogue, music and silence can cause false matches or misses.",
    }


def template(reference_sha256=None):
    return {
        "reference_sha256": reference_sha256,
        "narration_review_complete": False,
        "narration_intervals_seconds": [],
        "verified_corrections": {},
        "observations": {field: [] for field in FIELDS},
    }


def summarize(annotations, duration):
    complete = annotations.get("narration_review_complete")
    if not isinstance(complete, bool):
        raise ValueError("narration_review_complete must be true or false")
    intervals = annotations.get("narration_intervals_seconds")
    if not isinstance(intervals, list):
        raise ValueError("narration_intervals_seconds must be a list")
    parsed = []
    for item in intervals:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in item)
        ):
            raise ValueError("Each narration interval must be [start, end] in seconds")
        start, end = item
        if not 0 <= start < end <= duration:
            raise ValueError(
                "Narration intervals must be within the reference duration"
            )
        parsed.append((start, end))
    parsed.sort()
    merged = []
    for start, end in parsed:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    total = sum(end - start for start, end in merged)
    return {
        "first_narration_seconds": merged[0][0] if complete and merged else None,
        "narration_seconds": round(total, 3) if complete else None,
        "narration_ratio": round(total / duration, 4) if complete else None,
        "narration_status": "reviewed" if complete else "not reviewed; values withheld",
        "observations": annotations.get("observations", {}),
    }


def final_metrics(annotations, duration, narration):
    corrections = annotations.get("verified_corrections", {})
    if not isinstance(corrections, dict):
        raise ValueError("verified_corrections must be an object")
    metrics = {
        "narration": {
            "status": narration["narration_status"],
            "first_seconds": narration["first_narration_seconds"],
            "seconds": narration["narration_seconds"],
            "ratio": narration["narration_ratio"],
        }
    }
    allowed = {
        "camera_switches": "times",
        "shot_boundaries": "times",
        "cards": "intervals",
        "captions": "intervals",
        "music": "intervals",
        "replays": "intervals",
    }
    if set(corrections) - set(allowed):
        raise ValueError("Unknown verified correction category")
    for name, kind in allowed.items():
        item = corrections.get(name)
        if item is None:
            metrics[name] = {"status": "not reviewed"}
            continue
        if (
            not isinstance(item, dict)
            or item.get("reviewed") is not True
            or not isinstance(item.get("evidence"), str)
            or not item["evidence"].strip()
        ):
            raise ValueError(f"{name}: require reviewed=true and nonempty evidence")
        values = item.get(kind)
        if not isinstance(values, list):
            raise ValueError(f"{name}: {kind} must be a list")
        if kind == "times":
            if any(
                isinstance(t, bool)
                or not isinstance(t, (int, float))
                or not 0 < t < duration
                for t in values
            ) or values != sorted(set(values)):
                raise ValueError(
                    f"{name}: times must be unique, increasing and strictly inside duration"
                )
            result = {
                "status": "reviewed",
                "evidence": item["evidence"],
                "times_seconds": values,
                "count": len(values),
            }
            if name == "shot_boundaries":
                boundaries = [0, *values, duration]
                result["shot_durations_seconds"] = [
                    round(b - a, 3) for a, b in zip(boundaries, boundaries[1:])
                ]
                result["average_shot_seconds"] = round(duration / (len(values) + 1), 3)
        else:
            previous_end = 0
            for pair in values:
                if (
                    not isinstance(pair, list)
                    or len(pair) != 2
                    or any(
                        isinstance(x, bool) or not isinstance(x, (int, float))
                        for x in pair
                    )
                    or not previous_end <= pair[0] < pair[1] <= duration
                ):
                    raise ValueError(
                        f"{name}: intervals must be ordered, nonoverlapping and inside duration"
                    )
                previous_end = pair[1]
            seconds = sum(end - start for start, end in values)
            result = {
                "status": "reviewed",
                "evidence": item["evidence"],
                "intervals_seconds": values,
                "count": len(values),
                "seconds": round(seconds, 3),
                "ratio": round(seconds / duration, 4),
            }
        metrics[name] = result
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "reference", type=Path, help="Local reference video; never uploaded"
    )
    parser.add_argument("output", type=Path, help="Output directory")
    parser.add_argument(
        "--voice-reference",
        type=Path,
        action="append",
        default=[],
        help="Local known narration recording; repeat for multiple recordings",
    )
    parser.add_argument(
        "--speaker-reference",
        type=Path,
        action="append",
        default=[],
        help="Local reference of narrator voice; repeat as needed",
    )
    args = parser.parse_args()
    try:
        if not args.reference.is_file():
            raise ValueError("Reference must be an existing local file")
        args.output.mkdir(parents=True, exist_ok=True)
        annotation_path = args.output / "annotations.json"
        digest = hashlib.sha256()
        with args.reference.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        reference_sha256 = digest.hexdigest()
        annotations = (
            json.loads(annotation_path.read_text(encoding="utf-8"))
            if annotation_path.exists()
            else template(reference_sha256)
        )
        if annotations.get("reference_sha256") != reference_sha256:
            raise ValueError(
                "Annotations reference SHA-256 is missing or does not match this file; use a new output directory or verify and explicitly add its hash to legacy annotations"
            )
        measurements = measure(args.reference)
        durations = measurements["candidate_shot_durations_seconds"]
        measurements["candidate_average_shot_seconds"] = round(
            measurements["duration_seconds"] / len(durations), 3
        )
        measurements["reference_sha256"] = reference_sha256
        summary = summarize(annotations, measurements["duration_seconds"])
        verified = final_metrics(annotations, measurements["duration_seconds"], summary)
        measurements["review_cues"] = sample_cues(
            args.reference,
            args.output,
            measurements["duration_seconds"],
            measurements["audio_present"],
        )
        measurements["scene_card_cues"] = scene_card_cues(
            args.reference,
            measurements["duration_seconds"],
            measurements["candidate_scene_changes_seconds"],
        )
        measurements["speech_cues"] = local_speech_cues(
            args.reference,
            measurements["duration_seconds"],
            measurements["audio_present"],
        )
        measurements["speaker_reference_cues"] = speaker_reference_cues(
            args.reference, args.speaker_reference
        )
        measurements["matched_voice_references"] = match_voice_references(
            args.reference,
            args.voice_reference,
            measurements["duration_seconds"],
            measurements["speech_cues"],
        )
        measurements["heuristic_candidates"] = heuristic_candidates(
            measurements, measurements["speech_cues"]
        )
        measurements["supplementary_cues"] = supplementary_cues(measurements)
        measurements["contextual_visual_candidates"] = contextual_visual_candidates(
            measurements
        )
        measurements["card_speech_narration_candidates"] = (
            card_speech_narration_candidates(measurements, measurements["speech_cues"])
        )
        measurements["temporal_summaries"] = temporal_summaries(
            measurements, measurements["speech_cues"]
        )
        if not annotation_path.exists():
            annotation_path.write_text(
                json.dumps(annotations, indent=2) + "\n", encoding="utf-8"
            )
        (args.output / "analysis.json").write_text(
            json.dumps(
                {
                    "measurements": measurements,
                    "review": summary,
                    "final_metrics": verified,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        from reference_report import render_report

        (args.output / "editorial-report.md").write_text(
            render_report(measurements, summary, verified), encoding="utf-8"
        )
        print(
            f"Saved {args.output / 'analysis.json'}; reviewer annotations: {annotation_path}"
        )
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
