"""Apply final loudness and optionally burn portrait captions, then validate streams."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from render import FFMPEG

parser = argparse.ArgumentParser()
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--ass", type=Path)
args = parser.parse_args()
started = time.perf_counter()
probe = str(Path(FFMPEG).with_name("ffprobe.exe"))
input_info = json.loads(subprocess.check_output(
    [probe, "-v", "error", "-show_streams", "-of", "json", str(args.input)]))
input_video = next(s for s in input_info["streams"] if s["codec_type"] == "video")
portrait = input_video["height"] > input_video["width"]
target = "I=-16:LRA=11:TP=-1.5"
measure = subprocess.run(
    [FFMPEG, "-nostdin", "-hide_banner", "-i", str(args.input), "-vn", "-af",
     f"loudnorm={target}:print_format=json", "-f", "null", "-"],
    check=True, capture_output=True, text=True,
)
stats = json.loads(re.findall(r"\{[^{}]+\}", measure.stderr)[-1])
audio = (f"loudnorm={target}:measured_I={stats['input_i']}:"
         f"measured_LRA={stats['input_lra']}:measured_TP={stats['input_tp']}:"
         f"measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}:linear=true")
audio += ",alimiter=limit=0.73:attack=5:release=40:level=0:latency=1"
if not portrait:
    audio += ",volume=-1.3dB"
video = ["-c:v", "copy"]
if args.ass:
    relative = args.ass.relative_to(Path.cwd()) if args.ass.is_absolute() else args.ass
    video = ["-vf", f"ass='{relative.as_posix()}'", "-c:v", "h264_nvenc", "-preset", "p5",
             "-tune", "hq", "-cq", "20", "-b:v", "0", "-pix_fmt", "yuv420p"]
args.output.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(
    [FFMPEG, "-nostdin", "-v", "error", "-y", "-i", str(args.input),
     *video, "-af", audio, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags",
     "+faststart", str(args.output)], check=True,
)
info = json.loads(subprocess.check_output(
    [probe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(args.output)]))
v, a = (next(stream for stream in info["streams"] if stream["codec_type"] == kind)
        for kind in ("video", "audio"))
seconds = float(info["format"]["duration"])
dimensions = (1080, 1920) if portrait else (1920, 1080)
assert (v["width"], v["height"]) == dimensions and v["codec_name"] == "h264" and a["codec_name"] == "aac"
assert 30 <= seconds <= 90 if portrait else 1200 <= seconds <= 1500
print(json.dumps(dict(file=args.output.as_posix(), dimensions=dimensions, seconds=seconds,
                      size=int(info["format"]["size"]), input_lufs=stats["input_i"],
                      input_true_peak=stats["input_tp"], elapsed=time.perf_counter()-started)))


