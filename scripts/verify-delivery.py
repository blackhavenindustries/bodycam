"""Validate final media structure, decode, loudness, and accompanying captions."""
import argparse
import json
import re
import subprocess
from pathlib import Path
from PIL import Image
from render import FFMPEG

probe = str(Path(FFMPEG).with_name("ffprobe.exe"))
base = Path("deliverables")
parser = argparse.ArgumentParser()
parser.add_argument("--documentary", type=Path, help="Verify one documentary revision")
args = parser.parse_args()
shorts = [] if args.documentary else sorted((base / "shorts").glob("*.mp4"))
assert args.documentary or shorts, "Expected at least one portrait export"

def cue_time(match):
    h, m, s, ms = map(int, match.groups())
    return h * 3600 + m * 60 + s + ms / 1000

timestamp = re.compile(r"(\d\d):(\d\d):(\d\d)[,.](\d\d\d)")
def check_caps(file, seconds):
    outputs = []
    for ext in (".srt", ".vtt"):
        cap = file.with_suffix(ext).read_text(encoding="utf-8")
        cues = [cue_time(x) for x in timestamp.finditer(cap)]
        ordered = list(zip(cues[::2], cues[1::2]))
        assert ordered and all(0 <= a < b <= seconds for a, b in ordered), file
        assert all(one[1] <= two[0] + .002 for one, two in zip(ordered, ordered[1:])), file
        outputs.append(len(ordered))
    assert outputs[0] == outputs[1]
    return outputs[0]

report = []
for file in shorts + [args.documentary or base / "documentary.mp4"]:
    data = json.loads(subprocess.check_output(
        [probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(file)]))
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    audio = next(s for s in data["streams"] if s["codec_type"] == "audio")
    expect = (1080, 1920) if file in shorts else (1920, 1080)
    seconds = float(data["format"]["duration"])
    assert (video["width"], video["height"]) == expect and video["codec_name"] == "h264", file
    assert audio["codec_name"] == "aac" and int(audio["sample_rate"]) == 48000, file
    assert 20 <= seconds <= 40 if file in shorts else 1200 <= seconds <= 1500
    record = dict(file=file.as_posix(), duration_seconds=seconds, width=expect[0], height=expect[1],
                  video_codec=video["codec_name"], audio_codec=audio["codec_name"],
                  captions=check_caps(file, seconds), bytes=file.stat().st_size)
    decode = subprocess.run(
        [FFMPEG, "-nostdin", "-hide_banner", "-nostats", "-xerror", "-i", str(file),
         "-map", "0:v", "-map", "0:a", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"],
        check=True, capture_output=True, text=True)
    lufs = re.findall(r"I:\s*(-?\d+\.\d+) LUFS", decode.stderr)
    peak = re.findall(r"Peak:\s*(-?\d+\.\d+) dBFS", decode.stderr)
    record.update(integrated_lufs=float(lufs[-1]) if lufs else None,
                  true_peak_db=float(peak[-1]) if peak else None, full_decode_passed=True)
    report.append(record)
    print(json.dumps(record), flush=True)
for file in (base / "thumbnails").glob("*.jpg"):
    with Image.open(file) as picture:
        assert picture.size == (1280, 720), file
        picture.verify()
if not args.documentary:
    assert list((base / "thumbnails").glob("*.jpg")), "Expected at least one thumbnail"
report_name = f"{args.documentary.stem}-qa.json" if args.documentary else "export-qa.json"
(Path("logs") / report_name).write_text(json.dumps(report, indent=2), encoding="utf-8")

