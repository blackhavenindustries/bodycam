"""Generate local, sampled visual and audio evidence between archived revisions."""
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

FFMPEG = min((Path(__file__).resolve().parents[1] / "tools/ffmpeg").rglob("ffmpeg.exe"), key=lambda path: ("master" in str(path).lower(), str(path)), default="ffmpeg")
FFPROBE = min((Path(__file__).resolve().parents[1] / "tools/ffmpeg").rglob("ffprobe.exe"), key=lambda path: ("master" in str(path).lower(), str(path)), default="ffprobe")
WIDTH, HEIGHT, RATE = 96, 54, 2000


def run(args):
    return subprocess.run([str(args[0]), *map(str, args[1:])], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def samples(path):
    """Decode one grayscale frame and one audio window per edited second."""
    raw = run([FFMPEG, "-v", "error", "-i", path, "-vf",
               f"tpad=stop_mode=clone:stop_duration=1,fps=1:start_time=0,scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2",
               "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    size = WIDTH * HEIGHT
    if not raw or len(raw) % size:
        raise ValueError(f"Could not decode video frames: {path}")
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, size)
    probe = json.loads(run([FFPROBE, "-v", "error", "-select_streams", "a:0",
                            "-show_entries", "stream=index", "-of", "json", path]))
    audio = None
    if probe.get("streams"):
        pcm = run([FFMPEG, "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1",
                   "-ar", RATE, "-f", "s16le", "-"])
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    return frames, audio


def source_position(shots, time):
    offset = 0.0
    for shot in shots or []:
        duration = float(shot["duration"])
        if offset <= time < offset + duration:
            return None if shot.get("start") is None else (str(shot.get("source", "source/original.webm")).replace("\\", "/").casefold(), float(shot["start"]) + time - offset)
        offset += duration
    return None


def edited_position(shots, source):
    if source is None:
        return None
    source_name, source_time = source
    offset = 0.0
    matches = []
    for shot in shots or []:
        duration = float(shot["duration"])
        if shot.get("start") is not None and str(shot.get("source", "source/original.webm")).replace("\\", "/").casefold() == source_name:
            start = float(shot["start"])
            if start <= source_time < start + duration:
                matches.append(offset + source_time - start)
        offset += duration
    return matches[0] if len(matches) == 1 else None


def correspondence(before, after, frames_before, frame, t):
    source = source_position(after.get("shots"), t)
    match = edited_position(before.get("shots"), source)
    if match is not None and match < len(frames_before):
        return match, "timeline"
    if source is not None and before.get("shots"):
        return None, "unmatched source"
    # Without unambiguous timeline mapping, require a distinctive visual match.
    lo, hi = max(0, t - 30), min(len(frames_before), t + 31)
    # Match a 16-by-9 spatial sample; full-size samples are used for the final difference.
    candidates = frames_before[lo:hi].reshape(-1, HEIGHT, WIDTH)[:, ::6, ::6].astype(np.int16)
    if not len(candidates):
        return None, "unmatched"
    target = frame.reshape(HEIGHT, WIDTH)[::6, ::6].astype(np.int16)
    distances = np.mean(np.abs(candidates - target), axis=(1, 2))
    best = int(np.argmin(distances))
    ordered = np.sort(distances)
    if distances[best] < 5 and (len(ordered) == 1 or ordered[1] - ordered[0] > 2):
        return float(lo + best), "content"
    # Same edited position is useful for a changed frame, but is not a matched scene.
    return (float(t), "edited time") if t < len(frames_before) else (None, "unmatched")


def audio_difference(a, b, before_time, after_time):
    if a is None and b is None:
        return False
    if a is None or b is None or before_time is None:
        return True
    x = a[int(before_time * RATE):int(before_time * RATE) + RATE]
    y = b[int(after_time * RATE):int(after_time * RATE) + RATE]
    length = min(len(x), len(y))
    if not length:
        return len(x) != len(y)
    if abs(len(x) - len(y)) > RATE // 10:
        return True
    x, y = x[:length], y[:length]
    # Audio samples can differ due to encoding; require an audible-scale difference.
    return float(np.sqrt(np.mean((x - y) ** 2))) > 0.025


def frame_image(path, time):
    try:
        data = run([FFMPEG, "-v", "error", "-ss", str(max(0, time)), "-i", path,
                    "-frames:v", "1", "-vf", "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2",
                    "-f", "image2pipe", "-vcodec", "mjpeg", "-"])
    except subprocess.CalledProcessError:
        end = float(run([FFPROBE, "-v", "error", "-select_streams", "v:0",
                         "-show_entries", "stream=duration", "-of", "csv=p=0", path]))
        if time < end - .05:
            raise
        data = b""
    from io import BytesIO
    if not data:
        missing = Image.new("RGB", (640, 360), "#141819")
        ImageDraw.Draw(missing).text((24, 160), "No picture at this time", fill="white")
        return missing
    return Image.open(BytesIO(data)).convert("RGB")


def make_image(before_path, after_path, before_time, after_time, output):
    image = Image.new("RGB", (1280, 392), "#141819")
    if before_time is not None:
        image.paste(frame_image(before_path, before_time), (0, 32))
    image.paste(frame_image(after_path, after_time), (640, 32))
    draw = ImageDraw.Draw(image)
    draw.text((12, 9), f"BEFORE  {before_time:.1f}s" if before_time is not None else "BEFORE  no matching frame", fill="white")
    draw.text((652, 9), f"AFTER  {after_time:.1f}s", fill="white")
    image.save(output, "JPEG", quality=85)


def generate(before, after, objects, output):
    """Return sampled differences; image paths are basenames within output."""
    objects, output = Path(objects), Path(output)
    before_path = objects / before["assets"][before["movie"]]
    after_path = objects / after["assets"][after["movie"]]
    old_frames, old_audio = samples(before_path)
    new_frames, new_audio = samples(after_path)
    old_frames = old_frames[:max(1, math.ceil(float(before["duration"])))]
    new_frames = new_frames[:max(1, math.ceil(float(after["duration"])))]
    duration = float(after["duration"])
    observations = []
    for t, frame in enumerate(new_frames):
        if t >= duration:
            break
        previous, method = correspondence(before, after, old_frames, frame, t)
        visual = previous is None or float(np.mean(np.abs(old_frames[min(int(previous), len(old_frames)-1)].astype(np.int16) - frame.astype(np.int16)))) > 8
        audio = audio_difference(old_audio, new_audio, previous, t)
        if visual or audio:
            labels = []
            if visual:
                labels.append("visual samples differ")
            if audio:
                labels.append("audio samples differ")
            labels.append(f"alignment: {method}")
            text = "; ".join(labels)
            if observations and observations[-1]["end"] == t and observations[-1]["text"] == text and ((previous is None and observations[-1]["before"] is None) or (previous is not None and observations[-1]["before"] is not None and abs(previous - (observations[-1]["before"] + t - observations[-1]["time"])) < 0.25)):
                observations[-1]["end"] = min(t + 1, duration)
            else:
                observations.append(dict(time=float(t), end=min(t + 1, duration), before=previous, text=text))
    output.mkdir(parents=True, exist_ok=True)
    # A long, heavily changed edit can otherwise start thousands of frame-extraction processes.
    if len(observations) > 100:
        observations = [observations[i] for i in np.linspace(0, len(observations)-1, 100, dtype=int)]
        observations[-1]["text"] += "; 100 representative intervals across the edit"
    for index, item in enumerate(observations):
        name = f"proof-{index + 1:04}.jpg"
        make_image(before_path, after_path, item["before"], item["time"], output / name)
        item["image"] = name
    return observations
