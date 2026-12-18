"""Report low-audio intervals in a local media file; timestamps are file-relative."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="Local source or rendered media")
    parser.add_argument("--ffmpeg", help="FFmpeg executable (defaults to PATH or tools/ffmpeg)")
    parser.add_argument("--noise-db", type=float, default=-45, help="Silence threshold in dB (default -45)")
    parser.add_argument("--duration", type=float, default=0.8, help="Minimum silence in seconds (default 0.8)")
    args = parser.parse_args()
    if not args.media.is_file():
        parser.error("media file does not exist")
    if args.duration <= 0 or args.noise_db >= 0:
        parser.error("duration must be positive and noise threshold must be negative")
    local = min(Path("tools/ffmpeg").rglob("ffmpeg.exe"), key=lambda path: ("master" in str(path).lower(), str(path)), default=None)
    ffmpeg = args.ffmpeg or shutil.which("ffmpeg") or (str(local) if local else None)
    if not ffmpeg:
        parser.error("FFmpeg not found; pass --ffmpeg")
    command = [ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-i", str(args.media),
               "-map", "0:a:0", "-vn", "-af",
               f"silencedetect=noise={args.noise_db}dB:d={args.duration}", "-f", "null", "-"]
    try:
        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", check=False)
    except OSError as exc:
        parser.exit(1, f"Could not run FFmpeg: {exc}\n")
    if result.returncode:
        parser.exit(1, f"FFmpeg failed ({result.returncode}):\n{result.stderr}")
    starts = re.findall(r"silence_start:\s*([\d.]+)", result.stderr)
    ends = re.findall(r"silence_end:\s*([\d.]+)", result.stderr)
    if len(starts) != len(ends):
        parser.exit(1, "FFmpeg returned incomplete silence intervals; inspect the file manually.\n")
    intervals = [{"start": float(start), "end": float(end)} for start, end in zip(starts, ends)]
    json.dump({"media": str(args.media), "noise_db": args.noise_db,
               "minimum_duration": args.duration, "intervals": intervals}, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
