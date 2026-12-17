"""Render a JSON cut list into H.264 with a shared visual and audio treatment."""
import argparse
import json
import subprocess
import shutil
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


FFMPEG = str(sorted(Path("tools/ffmpeg").rglob("ffmpeg.exe"))[0].resolve())
FONT = Path("C:/Windows/Fonts")
SOURCE = "source/original.webm"

def ffmpeg(*args):
    subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", *map(str, args)], check=True)

def font(size, bold=False):
    return ImageFont.truetype(str(FONT / ("arialbd.ttf" if bold else "arial.ttf")), size)

def graphic(path, width, height, label, title="", body="", footer="", overlay=False, layout="", layout_data=None):
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0) if overlay else "#15191f")
    draw = ImageDraw.Draw(image)
    margin = width // 17
    if overlay:
        if label:
            draw.rectangle((0, 0, width, 82), fill=(16, 20, 25, 220))
            draw.text((margin, 29), label, font=font(28, True), fill="#ffd083")
        if title:
            draw.rounded_rectangle((margin-12, height-440, width-margin+12, height-224),
                                   radius=18, fill=(16, 20, 25, 230))
            draw.text((margin+20, height-405), title, font=font(50, True), fill="#fffaf1")
            draw.text((margin+20, height-332), body, font=font(27), fill="#d1d8e0")
    else:
        for x in range(width):
            shade = int(12 * x / width)
            draw.line((x, 0, x, height), fill=(21 + shade, 25 + shade, 31 + shade))
        draw.line((margin, int(height * .80), width - margin, int(height * .80)), fill="#536070", width=2)
        y = int(height * .21)
        draw.rectangle((margin, y - 32, margin + 84, y - 24), fill="#ffd083")
        draw.text((margin, y), label.upper(), fill="#ffd083", font=font(34, True))
        y += 78
        for text, face, color in ((title, font(82, True), "#fffaf1"), (body, font(47), "#d1d8e0")):
            line = ""
            for word in text.split():
                candidate = f"{line} {word}".strip()
                if line and draw.textlength(candidate, font=face) > width - 2 * margin:
                    draw.text((margin, y), line, font=face, fill=color)
                    y += int(face.size * 1.22)
                    line = word
                else:
                    line = candidate
            if line:
                draw.text((margin, y), line, font=face, fill=color)
                y += int(face.size * 1.35)
        if width > height and layout == "law":
            items = (layout_data or {}).get("items")
            if not items or len(items) != 2:
                raise ValueError("law layout needs two explicit layout_data.items")
            box_width = (width - 2 * margin - 30) // 2
            for index, (head, detail) in enumerate(items):
                x = margin + index * (box_width + 30)
                yy = int(height * .57)
                draw.rounded_rectangle((x, yy, x + box_width, yy + 142), 18, fill="#252e39")
                draw.text((x + 28, yy + 24), head, font=font(25, True), fill="#ffd083")
                draw.text((x + 28, yy + 65), detail, font=font(34), fill="#fffaf1")
        if width > height and layout == "results":
            left, top, bar = margin + 150, int(height * .54), width - 2 * margin - 150
            data = layout_data or {}
            values, maximum = data.get("values"), data.get("maximum")
            if not values or maximum is None or maximum <= 0 or any(v[0] < 0 or v[0] > maximum for v in values):
                raise ValueError("results layout needs explicit values and positive maximum")
            for index, (value, color) in enumerate(values):
                yy = top + 66 * index
                draw.text((margin, yy), f"{value:.3f}", font=font(33, True), fill="#fffaf1")
                draw.rounded_rectangle((left, yy, left + int(bar * value / maximum), yy + 36), 8, fill=color)
        draw.text((margin, int(height * .86)), footer, font=font(25), fill="#a2aebb")
    image.save(path)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("timeline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--software", action="store_true")
    parser.add_argument("--reuse-timeline", type=Path)
    parser.add_argument("--reuse-segments", type=Path)
    args = parser.parse_args()
    if bool(args.reuse_timeline) != bool(args.reuse_segments):
        parser.error("Provide --reuse-timeline and --reuse-segments together")
    previous = json.loads(args.reuse_timeline.read_text(encoding="utf-8-sig")) if args.reuse_timeline else {}
    spec = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
    width, height = (1080, 1920) if spec.get("vertical") else (1920, 1080)
    temp = Path("renders") / args.output.stem
    temp.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    codec = ["-c:v", "libx264", "-preset", "fast", "-crf", "20"] if args.software else [
        "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-cq", "20", "-b:v", "0"
    ]
    cutlist = []
    started = time.perf_counter()
    for index, shot in enumerate(spec["shots"]):
        duration = float(shot["duration"])
        if duration <= 0:
            raise ValueError(f"Shot {index} has nonpositive duration")
        frame = temp / f"{index:03}.png"
        segment = temp / f"{index:03}.mp4"
        old = previous.get("shots", [])
        if (args.reuse_segments and shot in old
                and spec.get("vertical") == previous.get("vertical")):
            prior = args.reuse_segments / f"{old.index(shot):03}.mp4"
            if prior.is_file() and prior.stat().st_size:
                shutil.copy2(prior, segment)
                cutlist.append(f"file '{segment.name}'")
                print(f"{index + 1}/{len(spec['shots'])} | reused reviewed segment", flush=True)
                continue
        if "start" in shot:
            start = float(shot["start"])
            label = shot.get("label", spec.get("footage_label", ""))
            graphic(frame, width, height, label, shot.get("title", ""), shot.get("body", ""), overlay=True)
            vf = "scale=1920:1080"
            if spec.get("vertical"):
                x = int(shot.get("crop_x", 656))
                if not 0 <= x <= 1416:
                    raise ValueError(f"Invalid crop for shot {index}")
                vf = f"crop=504:896:{x}:80,scale={width}:{height}"
                if shot.get("reframe") == "wide":
                    vf = ("crop=1920:896:0:80,split[wide][background];"
                          "[background]scale=-2:480,crop=270:480,gblur=sigma=28,"
                          "eq=brightness=-0.18:saturation=0.6,scale=1080:1920[blur];"
                          "[wide]scale=1080:-2[scene];[blur][scene]overlay=0:628")
            for x, y, w, h in shot.get("masks", []):
                vf += f",drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill"
            source_input = ["-ss", start, "-i", SOURCE, "-i", frame]
            enable = ":enable='lt(t,4)'" if spec.get("vertical") and shot.get("title") else ""
            video = f"[0:v]{vf},setsar=1[v];[v][1:v]overlay=0:0{enable}[out]"
        else:
            if "card_image" in shot:
                frame = Path(shot["card_image"]).resolve()
                with Image.open(frame) as card:
                    if card.size != (width, height):
                        raise ValueError(f"Card {frame} must be {width}x{height}")
                    card.verify()
            else:
                graphic(frame, width, height, shot["label"], shot["title"], shot.get("body", ""),
                        shot.get("footer", "BODYCAM STUDIO  /  CASE FILE"), layout=shot.get("layout", ""), layout_data=shot.get("layout_data"))
            bed = ["-i", shot["audio"]] if shot.get("audio") else [
                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"
            ]
            source_input = ["-loop", "1", "-framerate", "30", "-i", frame, *bed]
            video = "[0:v]fade=t=in:d=0.20,setsar=1[out]"
        audio_map = "0:a" if "start" in shot else "1:a"
        if "start" in shot and shot.get("audio"):
            source_input.extend(["-i", shot["audio"]])
            audio_map = "2:a"
        audio_rate = float(shot.get("audio_rate", 1.0))
        if audio_rate <= 0 or (audio_rate != 1.0 and not shot.get("audio")):
            raise ValueError(f"Invalid narration rate for shot {index}")
        audio_filter = f"atempo={audio_rate},highpass=f=75,dynaudnorm=f=250:g=9:p=0.9,apad"
        for mute_start, mute_end in shot.get("mute", []):
            audio_filter = f"volume=enable='between(t,{mute_start},{mute_end})':volume=0,{audio_filter}"
        ffmpeg(*source_input, "-filter_complex_threads", "2", "-filter_complex", video,
               "-map", "[out]", "-map", audio_map, "-t", duration, "-r", "30", *codec,
               "-pix_fmt", "yuv420p", "-af", audio_filter,
               "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", segment)
        cutlist.append(f"file '{segment.name}'")
        print(f"{index + 1}/{len(spec['shots'])} | {duration:.2f}s | {shot.get('label', 'footage')}", flush=True)
    manifest = temp / "concat.txt"
    manifest.write_text("\n".join(cutlist) + "\n", encoding="ascii")
    ffmpeg("-f", "concat", "-safe", "0", "-i", manifest, "-c", "copy",
           "-movflags", "+faststart", args.output)
    # Prepare the reference-review request without contacting an external service.
    from thumbnails import prepare
    prepare(Path(args.output))
    footage = sum(shot["duration"] for shot in spec["shots"] if "start" in shot)
    total = sum(shot["duration"] for shot in spec["shots"])
    print(f"Footage {footage:.2f}s / {total:.2f}s ({footage/total:.1%}). Render {time.perf_counter()-started:.2f}s.")

if __name__ == "__main__":
    main()





