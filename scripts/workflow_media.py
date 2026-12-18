"""Local structural and media comparison for the registered cut and its predecessor."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import shutil
import wave

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "analysis/human-review"
BIN = min((ROOT/"tools/ffmpeg").rglob("ffmpeg.exe"),
          key=lambda p: ("master" in str(p).lower(), str(p)), default=None)
SILENCE = re.compile(r"silence_end: ([\d.]+)\s+\| silence_duration: ([\d.]+)")


def local_path(value):
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Media path must be inside the private workspace")
    return path


def run(executable, *args):
    return subprocess.run([str(BIN.with_name(executable+".exe") if BIN else shutil.which(executable) or executable), *map(str, args)],
                          capture_output=True, check=True, timeout=3600)


def intervals(stderr):
    return [(round(float(end) - float(duration), 3), float(end))
            for end, duration in SILENCE.findall(stderr)]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(path):
    metadata = json.loads(run("ffprobe", "-v", "error", "-show_format",
                              "-show_streams", "-of", "json", path).stdout)
    audio = run("ffmpeg", "-nostdin", "-hide_banner", "-xerror", "-i", path,
                "-map", "0:a:0", "-af",
                "aresample=8000,silencedetect=noise=-50dB:d=0.8",
                "-ac", 1, "-c:a", "pcm_s16le", "-f", "s16le", "-")
    video = run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path,
                "-an", "-vf", "fps=1,scale=64:36,format=gray",
                "-threads", 1, "-c:v", "rawvideo", "-f", "rawvideo", "-")
    return {"duration": float(metadata["format"]["duration"]),
            "silences": intervals(audio.stderr.decode(errors="replace")),
            "audio": hashes(audio.stdout, 16000), "video": hashes(video.stdout, 2304)}


def hashes(raw, size):
    return [hashlib.sha256(raw[i:i+size]).hexdigest() for i in range(0, len(raw), size)]


def changed_runs(current, previous):
    changed = [i for i in range(max(len(current), len(previous)))
               if current[i:i+1] != previous[i:i+1]]
    runs = []
    for i in changed:
        if runs and runs[-1][1] == i:
            runs[-1][1] += 1
        else:
            runs.append([i, i + 1])
    return runs


def file_delta(current, previous, label):
    if not current or not current.is_file() or not previous.is_file():
        return f"{label} comparison unavailable."
    return label + (" unchanged." if digest(current) == digest(previous) else " changed.")


def voiced(shot):
    treatment = (shot.get("audio_treatment") or "").lower()
    return bool(shot.get("narration") or "voice over" in treatment or "narration" in treatment)


def narration_signature(folder):
    timelines = list(folder.glob("*.timeline.json"))
    if len(timelines) != 1:
        return None
    timeline = json.loads(timelines[0].read_text(encoding="utf-8-sig"))
    return [tuple(shot.get(key) for key in ("narration", "audio", "audio_rate", "narration_output_duration"))
            for shot in timeline.get("shots", []) if voiced(shot)]


def bed_seconds(shot, fps):
    if shot.get("output_frame_in") is not None and shot.get("output_frame_out") is not None and fps:
        return (shot["output_frame_out"] - shot["output_frame_in"]) / fps
    duration = shot.get("duration")
    speed = shot.get("speed", 1)
    return duration / speed if isinstance(duration, (int, float)) and speed else None


def pacing(cut):
    path = local_path(cut["video"])
    manifests = list(path.parent.glob("*.timeline.json"))
    takes = []
    if len(manifests) == 1:
        timeline = json.loads(manifests[0].read_text(encoding="utf-8-sig"))
        for index, shot in enumerate(timeline.get("shots", []), start=1):
            audio = shot.get("audio")
            if not voiced(shot) or not isinstance(audio, str) or Path(audio).suffix.lower() != ".wav":
                continue
            row = {"shot": index, "take": Path(audio).name,
                   "audio_rate": shot.get("audio_rate"), "picture_speed": shot.get("speed", 1),
                   "bed_seconds": bed_seconds(shot, timeline.get("output_fps")),
                   "planned_voice_seconds": shot.get("narration_output_duration"),
                   "take_in_seconds": shot.get("narration_source_start", 0),
                   "lead_in_seconds": shot.get("narration_lead_seconds", 0)}
            if shot.get("output_frame_in") is not None and timeline.get("output_fps"):
                row["edit_time"] = shot["output_frame_in"] / timeline["output_fps"]
            try:
                with wave.open(str(local_path(audio)), "rb") as stream:
                    row["wav_seconds"] = round(stream.getnframes() / stream.getframerate(), 3)
            except (ValueError, OSError, wave.Error, EOFError):
                row["wav_seconds"] = None
            if row["bed_seconds"] is not None and row["planned_voice_seconds"] is not None:
                row["bed_minus_planned_voice"] = round(row["bed_seconds"] -
                    row["planned_voice_seconds"] - (row["lead_in_seconds"] or 0), 3)
            if row["bed_seconds"] is not None and row["wav_seconds"] is not None:
                row["bed_minus_full_take"] = round(row["bed_seconds"] - row["wav_seconds"], 3)
            takes.append(row)
    candidates = [{"edit_start": row["start"], "edit_end": row["end"],
                   "speed": row.get("speed", 1)}
                  for row in cut.get("spans", []) if row.get("source") and row["end"] - row["start"] >= 20]
    return {"wav_takes": takes, "extended_span_threshold_seconds": 20,
            "extended_spans_for_editorial_review": candidates}


CAPTION_TIME = r"(?:\d+:)?\d{2}:\d{2}[.,]\d{3}"
CAPTION_RANGE = re.compile(rf"^({CAPTION_TIME})\s+-->\s+({CAPTION_TIME})(?:\s+.*)?$")


def caption_seconds(value):
    result = 0
    for component in value.replace(",", ".").split(":"):
        result = result * 60 + float(component)
    return round(result, 3)


def caption_cues(text):
    cues = []
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = block.splitlines()
        for index, line in enumerate(lines):
            match = CAPTION_RANGE.fullmatch(line.strip())
            if match:
                start, end = map(caption_seconds, match.groups())
                content = " ".join(line.strip() for line in lines[index + 1:] if line.strip())
                cues.append({"start": start, "end": end, "text": content})
                break
    return sorted(cues, key=lambda cue: (cue["start"], cue["end"]))


def span_location(span, at_end=False):
    if not span.get("source"):
        return None
    source_time = span["offset"]
    if at_end:
        source_time += (span["end"] - span["start"]) * span.get("speed", 1)
    return {"source": Path(span["source"]).name, "time": round(source_time, 3)}


def story_register(cut, cues):
    spans = cut.get("spans", [])
    transitions = []
    for before, after in zip(spans, spans[1:]):
        boundary = after["start"]
        source_from, source_to = span_location(before, True), span_location(after)
        jump = (round(source_to["time"] - source_from["time"], 3)
                if source_from and source_to and before.get("source") == after.get("source") else None)
        preceding = [cue for cue in cues if cue["start"] < boundary and cue["end"] >= boundary - 8][-2:]
        following = [cue for cue in cues if boundary <= cue["start"] <= boundary + 8][:2]
        transitions.append({"edit_time": boundary, "before_edit_end": before["end"],
                            "source_from": source_from, "source_to": source_to, "source_jump_seconds": jump,
                            "preceding_cues": preceding, "following_cues": following,
                            "review": {"trigger": "", "action": "", "consequence": "", "status": "pending"}})

    exchanges = []
    for question, response in zip(cues, cues[1:]):
        if question["text"].rstrip().endswith("?") and response["start"] - question["end"] <= 8:
            exchanges.append({"edit_time": question["start"], "question_cue": question,
                              "next_cue": response, "review": {"exchange_complete": None, "status": "pending"}})

    closing_start = max(0, cut["duration"] - 60)
    closing = {"edit_start": closing_start, "edit_end": cut["duration"],
               "source_spans": [{"edit_start": max(closing_start, row["start"]), "edit_end": row["end"],
                                 "source_from": span_location(dict(row, offset=row.get("offset", 0) +
                                     (max(closing_start, row["start"]) - row["start"]) * row.get("speed", 1))),
                                 "source_to": span_location(row, True)}
                                for row in spans if row["end"] > closing_start],
               "cues": [cue for cue in cues if cue["end"] > closing_start],
               "review": {"aftermath": "", "disposition": "", "evidence": "", "status": "pending"}}
    return {"transitions": transitions, "exchange_candidates": exchanges, "closing_coverage": closing}


def supplement(cut, report):
    if any(report.get(key) != cut[key] for key in ("revision", "sha256")) or report.get("cut") != cut["id"]:
        raise ValueError("Existing report does not match registered cut")
    audit = pacing(cut)
    report["pacing"] = audit
    previous = local_path(cut["previous"]) if cut.get("previous") else None
    if previous and "comparison" in report:
        current_manifest = narration_signature(local_path(cut["video"]).parent)
        previous_manifest = narration_signature(previous.parent)
        if current_manifest is not None and previous_manifest is not None and (current_manifest or previous_manifest):
            report["comparison"]["narration"] = ("Narration shot references or timings " +
                ("unchanged." if current_manifest == previous_manifest else "changed."))
    takes = audit["wav_takes"]
    wavs = sum(take["wav_seconds"] is not None for take in takes)
    explicit = sum(take["audio_rate"] == 1 for take in takes)
    compared = sum("bed_minus_planned_voice" in take for take in takes)
    for n, summary, evidence in (
        (16, "Narration at natural speed", f"{wavs}/{len(takes)} local WAV takes measured. "
         f"{explicit} take rows specify 1.0× audio. Missing rate is unverified and the rendered cadence needs playback."),
        (17, "Narration fit and visual handoff", f"{compared} beds compared with planned voice duration and lead-in. "
         "Raw WAV length may include unused material. Timing and image relevance need playback."),
        (18, "Extended mapped spans", f"{len(audit['extended_spans_for_editorial_review'])} spans last at least 20 seconds. "
         "Review the marked edit intervals for repetition or waiting. Length alone does not establish low action.")):
        report["findings"][str(n)] = dict(summary=summary, evidence=evidence, status="pending")
    captions = local_path(cut["captions"]) if cut.get("captions") else None
    cues = caption_cues(captions.read_text(encoding="utf-8-sig")) if captions and captions.is_file() else []
    register = story_register(cut, cues)
    existing = report.get("story_review", {})
    def retain(review_rows, prior_rows):
        def identity(row):
            return json.dumps({key: value for key, value in row.items() if key != "review"}, sort_keys=True)
        previous = {identity(row): row.get("review") for row in prior_rows}
        for row in review_rows:
            if verified := previous.get(identity(row)):
                row["review"].update(verified)
    for key in ("transitions", "exchange_candidates"):
        retain(register[key], existing.get(key, []))
    if existing.get("closing_coverage"):
        retain([register["closing_coverage"]], [existing["closing_coverage"]])
    report["story_review"] = register
    for n, summary, evidence in (
        (10, "Story transitions", f"{len(register['transitions'])} mapped boundaries with source locations and nearby cues."),
        (11, "Triggers for actions", "Fill in observed or documented trigger, action and consequence for relevant transitions."),
        (12, "Closing coverage", "The final minute's source map and cues are listed. Confirm aftermath and disposition against evidence."),
        (13, "Complete exchanges", f"{len(register['exchange_candidates'])} question cues with a nearby next cue. "
         "Review in playback for response, context and reaction. Check uncaptured exchanges during full playback.")):
        report["findings"][str(n)] = dict(summary=summary, evidence=evidence, status="pending")
    return report


def source_coverage(cut):
    ranges = defaultdict(list)
    for row in cut.get("spans", []):
        if row.get("source"):
            start = row["offset"]
            ranges[str(local_path(row["source"]))].append(
                (start, start + (row["end"] - row["start"]) * row.get("speed", 1)))
    result = []
    for path, times in ranges.items():
        merged = []
        for start, end in sorted(times):
            if merged and merged[-1][1] >= start:
                merged[-1][1] = max(end, merged[-1][1])
            else:
                merged.append([start, end])
        source = Path(path)
        audio = {"source": source.name, "seconds": round(sum(b-a for a,b in merged), 3),
                 "source_intervals": merged, "probe": "missing"}
        if source.is_file():
            try:
                streams = json.loads(run("ffprobe", "-v", "error", "-show_streams",
                                         "-of", "json", source).stdout)["streams"]
                if any(s["codec_type"] == "audio" for s in streams):
                    run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-ss", merged[0][0],
                        "-i", source, "-map", "0:a:0", "-t", 3, "-f", "null", "-")
                    audio["probe"] = "audio decoded at first mapped interval"
                else:
                    audio["probe"] = "no embedded audio stream"
            except (subprocess.SubprocessError, ValueError):
                audio["probe"] = "decode or probe failed"
        result.append(audio)
    return result


def audit(cut):
    result = {k: cut[k] for k in ("id", "revision", "sha256")}
    result["cut"] = result.pop("id")
    findings = result["findings"] = {}
    def add(n, summary, evidence, status="pending"):
        findings[str(n)] = dict(summary=summary, evidence=evidence, status=status)

    path = local_path(cut["video"])
    if digest(path) != cut["sha256"]:
        raise ValueError("Registered hash does not match the export")
    current = inspect(path)
    previous = local_path(cut["previous"]) if cut.get("previous") else None
    prior = inspect(previous) if previous and previous.is_file() else None
    coverage = source_coverage(cut)
    result["source_coverage"] = coverage
    add(7, "Mapped source coverage and audio availability",
        f"{len(coverage)} referenced source files. Coverage merges overlapping spans within a file. Full inventory and overlapping camera events require editorial review.")
    for n, title in ((10, "Cause and effect"), (11, "Trigger for actions"),
                     (12, "Meaningful aftermath"), (13, "Complete conversations")):
        add(n, title, "Review the source intervals and complete synchronized playback before accepting the edit.")
    result["silence_threshold"] = {"seconds": 0.8, "dB": -50}
    result["current_silences"] = current["silences"]
    add(15, "Classify low-level audio intervals",
        f"{len(current['silences'])} intervals flagged. Check intentional pauses, source redactions and missing audio in context.")
    for n, title in ((16, "Natural narration speed"), (17, "Picture and narration alignment"),
                     (18, "Unnecessary waiting")):
        add(n, title, "Use the registered speed map, quiet intervals and synchronized playback to assess the edit.")
    add(20, "Current export decodes with embedded audio",
        "FFmpeg decoded the full export audio. Referenced original audio probes are included separately.", "verified")
    add(21, "Full export audio decoding completed",
        "Listening for intelligibility, clipped syllables and transitions still requires playback.")
    if prior:
        result["previous"] = {"file": previous.name, "sha256": digest(previous),
                              "duration": prior["duration"], "silences": prior["silences"]}
        current_captions = local_path(cut["captions"]) if cut.get("captions") else None
        prior_captions = previous.with_suffix(current_captions.suffix if current_captions else ".srt")
        narration = narration_signature(path.parent)
        prior_narration = narration_signature(previous.parent)
        result["comparison"] = {
            "duration_change_seconds": round(current["duration"] - prior["duration"], 3),
            "picture_changed_ranges": changed_runs(current["video"], prior["video"]),
            "audio_changed_ranges": changed_runs(current["audio"], prior["audio"]),
            "captions": file_delta(current_captions, prior_captions, "Caption sidecar"),
            "source_map": file_delta(path.with_suffix(".source-map.csv"),
                                     previous.with_suffix(".source-map.csv"), "Source-map sidecar"),
            "narration": ("Narration shot references or timings " +
                          ("unchanged." if narration == prior_narration else "changed.")
                          if narration and prior_narration else "Narration manifest comparison unavailable."),
            "method": "Time-aligned one-second audio hashes and one downsampled grayscale video frame per second. Insertions and deletions shift later comparisons."
        }
        add(77, "Media changes identified against registered predecessor",
            "See the comparison ranges, duration change and caption-sidecar result.", "verified")
        add(78, "Media regression review locations identified",
            "Check the changed ranges, quiet intervals and previously corrected items. Matching samples do not establish privacy, factual accuracy or dialogue integrity.")
    else:
        for n in (77, 78):
            add(n, "Previous comparison unavailable", "No readable registered predecessor.", "blocked")
    return supplement(cut, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", help="Registered case prefix")
    parser.add_argument("--supplement", action="store_true", help="Add pacing evidence to existing matching reports")
    args = parser.parse_args()
    cuts = json.loads((REVIEW / "catalog.json").read_text(encoding="utf-8-sig"))
    matches = [cut for cut in cuts if cut["id"].startswith(args.case + "-")]
    if not matches:
        parser.error("No registered cuts found for this case")
    output = REVIEW / "workflow-media"
    output.mkdir(exist_ok=True)
    failed = False
    for cut in matches:
        path = output / (cut["id"] + ".json")
        try:
            report = (supplement(cut, json.loads(path.read_text(encoding="utf-8")))
                      if args.supplement else audit(cut))
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(f"{cut['id']}: {error}", flush=True)
            failed = True
            continue
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
        print(f"{cut['id']} {cut['revision']}: {len(report['current_silences'])} quiet intervals", flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
