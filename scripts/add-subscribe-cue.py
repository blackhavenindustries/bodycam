"""Overlay the reusable Like & subscribe animation at one or more edit times."""

import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
CUE = ROOT / "templates/cues/like-and-subscribe.mov"


def timestamp(value):
    try:
        parts = value.split(":")
        if not 1 <= len(parts) <= 3:
            raise ValueError
        components = [int(p) for p in parts[:-1]] + [float(parts[-1])]
        if any(not math.isfinite(n) or n < 0 for n in components):
            raise ValueError
        if any(n >= 60 for n in components[1:]):
            raise ValueError
        return round(sum(n * 60**i for i, n in enumerate(reversed(components))) * 1000)
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError("Use nonnegative seconds, MM:SS or HH:MM:SS.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="New video file, e.g. review.mp4")
    parser.add_argument("--at", nargs="+", required=True, type=timestamp, metavar="TIME")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("The output already exists. Choose a new output filename.")
    bundled = next((ROOT / "tools/ffmpeg").rglob("ffmpeg.exe"), None)
    ffmpeg = shutil.which("ffmpeg") or bundled
    if not ffmpeg:
        parser.error("Install FFmpeg or provide the project's bundled tools/ffmpeg.")
    ffmpeg = Path(ffmpeg)
    ffprobe = ffmpeg.with_name("ffprobe" + ffmpeg.suffix)
    info = json.loads(subprocess.check_output([
        ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", args.source
    ]))
    picture = next(s for s in info["streams"] if s["codec_type"] == "video"
                   and not s.get("disposition", {}).get("attached_pic"))
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    duration = float(picture.get("duration") or info["format"]["duration"])
    starts = sorted(set(args.at))
    if starts[-1] >= duration * 1000:
        parser.error("Every cue must start before the picture ends.")

    # Scale the original 720p design proportionally at other frame sizes.
    ratio = min(picture["width"] / 1280, picture["height"] / 720)
    width = max(1, round(244 * ratio))
    height = max(1, round(53 * ratio))
    inset = round(30 * ratio)
    count = len(starts)
    visual = "".join(f"[v{i}]" for i in range(count))
    sounds = "".join(f"[s{i}]" for i in range(count))
    graph = [
        f"[1:v]scale={width}:{height},format=rgba,split={count}{visual}",
        f"[1:a]asplit={count}{sounds}",
    ]
    previous = f"[0:{picture['index']}]"
    for i, start in enumerate(starts):
        graph.extend([
            f"[v{i}]settb=AVTB,setpts=PTS-STARTPTS+{start}*1000[mark{i}]",
            f"{previous}[mark{i}]overlay={inset}:{inset}:eof_action=pass:repeatlast=0[stage{i}]",
            f"[s{i}]adelay={start}:all=1[tone{i}]",
        ])
        previous = f"[stage{i}]"
    if audio:
        bed = "[0:a:0]"
    else:
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={duration}[silent]")
        bed = "[silent]"
    tones = "".join(f"[tone{i}]" for i in range(count))
    graph.append(f"{bed}{tones}amix=inputs={count+1}:duration=first:normalize=0[mix]")

    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as temp:
        target = Path(temp) / args.output.name
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               "-i", args.source, "-i", CUE, "-filter_complex", ";".join(graph),
               "-map", previous, "-map", "[mix]"]
        for stream in audio[1:]:
            cmd += ["-map", f"0:{stream['index']}"]
        cmd += ["-map", "0:s?", "-map_metadata", "0", "-map_chapters", "0",
                "-c", "copy", "-c:v:0", "libx264", "-preset", "fast", "-crf", "18",
                "-c:a:0", "aac", "-b:a:0", "192k"]
        if audio:
            cmd += ["-map_metadata:s:a:0", "0:s:a:0"]
        if target.suffix.lower() in {".mov", ".mp4", ".m4v"}:
            cmd += ["-movflags", "+faststart"]
        subprocess.run(cmd + [target], check=True)
        target.rename(args.output)


if __name__ == "__main__":
    main()
