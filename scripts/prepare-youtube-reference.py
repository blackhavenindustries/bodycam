"""Prepare private review evidence for one authorized reference, never production footage."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def tool(name):
    local = ROOT / "tools" / "venv" / "Scripts" / (name + ".exe")
    if local.is_file():
        return str(local)
    bundled = min((ROOT / "tools" / "ffmpeg").rglob(name + ".exe"), key=lambda path: ("master" in str(path).lower(), str(path)), default=None)
    return str(bundled) if bundled else shutil.which(name) or name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--local", type=Path)
    mode.add_argument("--download", action="store_true",
                      help="Only with explicit platform and rights-holder download permission")
    parser.add_argument("--permission", required=True, help="Document the authorization basis")
    args = parser.parse_args()
    if not re.fullmatch(r"https://(?:www\.)?youtube\.com/watch\?v=[\w-]{11}", args.url, re.ASCII):
        parser.error("Use a canonical single YouTube watch URL")
    if args.permission.strip().lower() in {"", "unknown", "pending", "none"}:
        parser.error("Document permission first")
    out = args.directory.resolve()
    if (ROOT / "analysis").resolve() not in out.parents or out.exists():
        parser.error("Use a new private directory under analysis/")
    if args.local and not args.local.is_file():
        parser.error("Missing local reference")
    out.mkdir(parents=True)
    record = dict(url=args.url, permission=args.permission, mode="download" if args.download else "local",
                  status="incomplete", sample_interval_seconds=10)
    manifest = out / "reference.json"
    manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    if args.download:
        subprocess.run([tool("yt-dlp"), "--ignore-config", "--no-playlist", "--no-overwrites",
                        "--abort-on-unavailable-fragments", "--retries", "0", "--fragment-retries", "0",
                        "-f", "best[height<=720]", "-o", "reference-video.%(ext)s", "--", args.url],
                       cwd=out, check=True, timeout=1800)
        media, = out.glob("reference-video.*")
    else:
        media = args.local.resolve()
    with media.open("rb") as stream:
        record.update(media=str(media), sha256=hashlib.file_digest(stream, "sha256").hexdigest())
    info = json.loads(subprocess.check_output([tool("ffprobe"), "-v", "error", "-show_entries",
                                              "stream=codec_type:format=duration", "-of", "json", media]))
    record["duration_seconds"] = float(info["format"]["duration"])
    ff = [tool("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-n", "-i", media]
    subprocess.run(ff + ["-map", "0:v:0", "-vf", "setpts=PTS-STARTPTS,fps=1/10:round=up,scale=640:-2",
                         "-start_number", "0", out / "sample-%05d.jpg"], check=True)
    record["samples"] = {p.name: int(p.stem.split("-")[1]) * 10 for p in sorted(out.glob("sample-*.jpg"))}
    if not record["samples"]:
        raise ValueError("No video samples produced")
    record["has_audio"] = any(s["codec_type"] == "audio" for s in info["streams"])
    if record["has_audio"]:
        subprocess.run(ff + ["-map", "0:a:0", "-ac", "1", "-ar", "16000", out / "audio.wav"], check=True)
    record["status"] = "prepared, comparison pending"
    manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(manifest)


if __name__ == "__main__":
    main()
