"""Render a JSON cut list into H.264 with a shared visual and audio treatment."""
import argparse
import json
import subprocess
import shutil
import tempfile
import time
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from incident_source import REPO_ROOT, SOURCE, source_path


_ffmpeg_dir = REPO_ROOT / "tools" / "ffmpeg"
if not _ffmpeg_dir.exists():
    _ffmpeg_dir = Path("tools/ffmpeg")
FFMPEG = str(sorted(_ffmpeg_dir.rglob("ffmpeg.exe"))[0].resolve())
FONT = Path("C:/Windows/Fonts")

def ffmpeg(*args, cwd=None):
    subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", *map(str, args)], check=True, cwd=cwd)

def validate_srt(path):
    probe = Path(FFMPEG).with_name("ffprobe.exe")
    result = subprocess.check_output([probe, "-v", "error", "-f", "srt", "-i", path,
        "-show_entries", "packet=pts_time,duration_time", "-of", "json"])
    packets = json.loads(result).get("packets", [])
    if not packets or any(float(packet.get("pts_time", -1)) < 0 or
                          float(packet.get("duration_time", 0)) <= 0 for packet in packets):
        raise ValueError(f"SRT must contain timed cues with positive durations: {path}")

def assemble_cut(manifest, output, sidecar, burn_srt, embed_srt, vertical, codec, audio_codec):
    inputs = ["-f", "concat", "-safe", "0", "-i", manifest.resolve()]
    maps = ["-map", "0:v:0", "-map", "0:a:0"]
    if burn_srt:
        style = ("FontName=Segoe UI Semibold,PrimaryColour=&H00FFFFFF,OutlineColour=&H00121212,"
                 "BorderStyle=1,Outline=0.45,Shadow=0,Alignment=2,MarginL=12,MarginR=12,"
                 + ("FontSize=7,MarginV=32" if vertical else "FontSize=13,MarginV=18"))
        with tempfile.TemporaryDirectory(dir=manifest.parent) as staging:
            folder = Path(staging)
            shutil.copyfile(sidecar, folder / "captions.srt")
            fonts = folder / "fonts"
            fonts.mkdir()
            shutil.copyfile(FONT / "seguisb.ttf", fonts / "seguisb.ttf")
            caption_filter = f"subtitles=filename=captions.srt:fontsdir=fonts:force_style='{style}'"
            ffmpeg(*inputs, *maps, "-vf", caption_filter, *codec, "-pix_fmt", "yuv420p",
                   *audio_codec, "-movflags", "+faststart", output.resolve(), cwd=folder)
    else:
        subtitle_codec = []
        if embed_srt:
            inputs.extend(["-i", sidecar])
            maps.extend(["-map", "1:s:0"])
            subtitle_codec = ["-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
                              "-metadata:s:s:0", "title=Draft captions", "-disposition:s:0", "default"]
        ffmpeg(*inputs, *maps, "-c:v", "copy", *audio_codec, *subtitle_codec,
               "-movflags", "+faststart", output)

def font(size, bold=False):
    return ImageFont.truetype(str(FONT / ("arialbd.ttf" if bold else "arial.ttf")), size)

def graphic(path, width, height, label, title="", body="", footer="", overlay=False, layout="", layout_data=None):
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0) if overlay else "#15191f")
    draw = ImageDraw.Draw(image)
    margin = width // 17
    if overlay:
        if label:
            draw.rectangle((0, 0, 58 + draw.textlength(label, font=font(28, True)), 82), fill=(16, 20, 25, 220))
            draw.text((29, 29), label, font=font(28, True), fill="#ffd083")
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

def footage_filter(spec, shot, index=0, preview_time=None):
    """Build the same reframe and mask filter for render and storyboard."""
    vf = "scale=1920:1080"
    if spec.get("vertical"):
        x = int(shot.get("crop_x", 656))
        if not 0 <= x <= 1416:
            raise ValueError(f"Invalid crop for shot {index}")
        vf = f"scale=1920:1080,crop=504:896:{x}:80,scale=1080:1920"
        if shot.get("reframe") == "wide":
            vf = ("scale=1920:1080,crop=1920:896:0:80,split[wide][background];"
                  "[background]scale=-2:480,crop=270:480,gblur=sigma=28,"
                  "eq=brightness=-0.18:saturation=0.6,scale=1080:1920[blur];"
                  "[wide]scale=1080:-2[scene];[blur][scene]overlay=0:628")
    for x, y, w, h in shot.get("masks", []):
        vf += f",drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill"
    width, height = (1080, 1920) if spec.get("vertical") else (1920, 1080)
    for start, stop, x, y, w, h in shot.get("privacy_boxes", []):
        if not 0 <= start < stop <= float(shot["duration"]) + 1e-6:
            raise ValueError(f"Invalid privacy interval on shot {index + 1}")
        left, top = max(0, math.floor(x)), max(0, math.floor(y))
        right, bottom = min(width, math.ceil(x+w)), min(height, math.ceil(y+h))
        if left >= right or top >= bottom:
            raise ValueError(f"Empty privacy region on shot {index + 1}")
        if preview_time is not None and not start <= preview_time <= stop:
            continue
        vf += f",drawbox=x={left}:y={top}:w={right-left}:h={bottom-top}:color=black:t=fill"
        if preview_time is None:
            # Include the adjacent input frame on each edge before CFR conversion.
            vf += f":enable='between(t,{max(0,start-1/30-1e-6):.7f},{stop+1/30+1e-6:.7f})'"
    return vf


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("timeline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--software", action="store_true")
    parser.add_argument("--reuse-timeline", type=Path)
    parser.add_argument("--reuse-segments", type=Path)
    parser.add_argument("--approval", type=Path, help="Approved storyboard record for motion shots")
    parser.add_argument("--preview-unapproved", action="store_true", help="Render a private unapproved preview")
    parser.add_argument("--no-burn-srt", action="store_true", help="Keep the SRT out of the picture")
    parser.add_argument("--workers", type=int, default=1, help="Independent render workers (1-4)")
    args = parser.parse_args()
    if not 1 <= args.workers <= 4:
        parser.error("--workers must be between 1 and 4")
    if bool(args.reuse_timeline) != bool(args.reuse_segments):
        parser.error("Provide --reuse-timeline and --reuse-segments together")
    previous = json.loads(args.reuse_timeline.read_text(encoding="utf-8-sig")) if args.reuse_timeline else {}
    spec = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
    sidecar = args.output.with_suffix(".srt")
    embed_srt = bool(spec.get("embed_srt"))
    burn_srt = not args.no_burn_srt and spec.get("burn_srt", True)
    if (embed_srt or (burn_srt and spec.get("burn_srt"))) and not sidecar.is_file():
        parser.error(f"Requested captions require an SRT beside the output: {sidecar}")
    burn_srt = burn_srt and sidecar.is_file()
    if burn_srt or embed_srt:
        validate_srt(sidecar)
    if any(shot.get("motion") or shot.get("css_overlay") for shot in spec["shots"]):
        from storyboard import fingerprint
        if args.preview_unapproved:
            if not args.output.stem.startswith("PRIVATE-UNAPPROVED"):
                raise ValueError("Unapproved preview filename must start PRIVATE-UNAPPROVED")
            print("PRIVATE UNAPPROVED PREVIEW: no storyboard approval recorded", flush=True)
        elif not args.approval or json.loads(args.approval.read_text(encoding="utf-8"))["fingerprint"] != fingerprint(args.timeline):
            raise ValueError("Motion shots require an approved storyboard matching the timeline and assets")
    width, height = (1080, 1920) if spec.get("vertical") else (1920, 1080)
    temp = Path("renders") / args.output.stem
    temp.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    codec = ["-c:v", "libx264", "-preset", "fast", "-crf", "20"] if args.software else [
        "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-cq", "20", "-b:v", "0"
    ]
    started = time.perf_counter()
    pcm = bool(spec.get("continuous_audio"))
    extension = "mov" if pcm else "mp4"
    def render_shot(index, shot):
        duration = float(shot["duration"])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"Shot {index} has nonpositive duration")
        frame = temp / f"{index:03}.png"
        segment = temp / f"{index:03}.{extension}"
        old = previous.get("shots", [])
        if (args.reuse_segments and not pcm and "source" not in shot and not shot.get("motion") and not shot.get("css_overlay") and shot in old
                and spec.get("vertical") == previous.get("vertical")):
            prior = args.reuse_segments / f"{old.index(shot):03}.mp4"
            if prior.is_file() and prior.stat().st_size:
                shutil.copy2(prior, segment)
                print(f"{index + 1}/{len(spec['shots'])} | reused reviewed segment", flush=True)
                return
        motion = shot.get("motion")
        css = shot.get("css_overlay")
        if css:
            css_duration = float(shot.get("css_overlay_seconds", duration))
            if motion or shot.get("card_image") or not 0 < css_duration <= duration:
                raise ValueError("Invalid CSS duration or competing graphics")
            probe = Path(FFMPEG).with_name("ffprobe.exe")
            stream = json.loads(subprocess.check_output([probe, "-v", "error", "-select_streams",
                "v:0", "-show_entries", "stream=width,height,pix_fmt,duration", "-of", "json", css]))["streams"][0]
            if (stream["width"] * height != stream["height"] * width or
                    not stream["pix_fmt"].startswith(("yuva", "rgba", "gbrap")) or
                    abs(float(stream["duration"]) - css_duration) > .05):
                raise ValueError("CSS overlay must match shot aspect, duration and contain alpha")
        if motion:
            from motion import make_frame, OVERLAYS, animation_profile
            profile = animation_profile(motion)
            kind = motion.get("type")
            if kind in OVERLAYS and "start" not in shot:
                raise ValueError("lower_third/time require footage")
        motion_input = None
        if motion and kind in {"timeline", "summary"}:
            items = motion.get("items", [])
            times = [0] + [profile["reveal_start"] + i * profile["reveal_interval"] for i in range(len(items))]
            if len(items) and times[-1] + .4 > duration:
                raise ValueError(f"Shot {index} is too short to show all revealed items")
            sequence = temp / f"{index:03}-reveal.txt"
            lines = []
            for count, start_time in enumerate(times):
                stage = temp / f"{index:03}-stage-{count}.png"
                make_frame(stage, width, height, motion, overlay="start" in shot, item_count=count)
                end_time = times[count + 1] if count + 1 < len(times) else duration + .1
                lines.extend([f"file '{stage.name}'", f"duration {end_time - start_time:.4f}"])
            lines.append(f"file '{stage.name}'")
            sequence.write_text("\n".join(lines) + "\n", encoding="ascii")
            motion_input = ["-f", "concat", "-safe", "0", "-i", sequence]
        if "start" in shot:
            start = float(shot["start"])
            label = shot.get("label", spec.get("footage_label", ""))
            if motion:
                make_frame(frame, width, height, motion, overlay=True)
            else:
                graphic(frame, width, height, label, shot.get("title", ""), shot.get("body", ""), overlay=True)
            vf = footage_filter(spec, shot, index)
            overlay_input = (motion_input or ["-loop", "1", "-framerate", "30", "-i", frame]) if motion else ["-i", frame]
            source_input = ["-ss", start, "-i", source_path(shot), *overlay_input]
            enable = ":enable='lt(t,4)'" if spec.get("vertical") and shot.get("title") else ""
            if css:
                source_input = ["-ss", start, "-i", source_path(shot), "-i", css]
                video = (f"[0:v]{vf},setsar=1[v];[1:v]scale={width}:{height},format=rgba,setsar=1[g];"
                         "[v][g]overlay=0:0:eof_action=pass[out]")
            elif motion:
                video = f"[0:v]{vf},setsar=1[v];[1:v]fps=30,format=rgba,fade=t=in:st=0:d={profile['fade']}:alpha=1[g];[v][g]overlay=0:0:shortest=1[out]"
            else:
                video = f"[0:v]{vf},setsar=1[v];[v][1:v]overlay=0:0{enable}[out]"
        else:
            if css:
                motion_input = ["-i", css]
            elif motion:
                make_frame(frame, width, height, motion)
            elif "card_image" in shot:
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
            source_input = [*(motion_input or ["-loop", "1", "-framerate", "30", "-i", frame]), *bed]
            if css:
                video = (f"color=c=0x111820:s={width}x{height}:r=30[bg];"
                         f"[0:v]scale={width}:{height},format=rgba,setsar=1[g];"
                         "[bg][g]overlay=0:0:eof_action=pass[out]")
            elif motion:
                from motion import focus_point
                focus_x, focus_y = focus_point(width, height, motion)
                zoom = (f"zoompan=z='min(zoom+{profile['zoom_step']},1.04)':"
                        f"x='max(0,min(iw-iw/zoom,{focus_x}-iw/zoom/2))':"
                        f"y='max(0,min(ih-ih/zoom,{focus_y}-ih/zoom/2))':"
                        f"d=1:s={width}x{height}:fps=30,fade=t=in:d=0.20,setsar=1[out]")
                if kind == "map" and "point" in motion:
                    video = ("color=c=black@0:s=100x100:r=30,format=rgba,"
                             "geq=r=255:g=208:b=131:"
                             "a='if(between(hypot(X-50,Y-50),20+12*abs(sin(T*3)),23+12*abs(sin(T*3))),200,0)'[pulse];"
                             f"[0:v][pulse]overlay={focus_x-50}:{focus_y-50}:shortest=1[marked];"
                             f"[marked]{zoom}")
                else:
                    video = f"[0:v]{zoom}"
                if kind in {"timeline", "summary"}:
                    video = "[0:v]fps=30,setsar=1[out]"
            else:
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
        if "peak_limit" in spec:
            ceiling = float(spec["peak_limit"])
            if not .0625 <= ceiling <= 1:
                raise ValueError("Invalid peak ceiling")
            audio_filter += f",aresample=192000,alimiter=limit={ceiling}:level=false:latency=true,aresample=48000"
        if shot.get("mute") and spec.get("redaction_cue"):
            # Replace protected samples after dynamics as well as muting upstream.
            # Use the same cue in each channel and leave the rest of each gap silent.
            spans = shot["mute"]
            protected = "+".join(f"between(t,{a},{b})" for a, b in spans)
            tones = "+".join(f"between(t,{a},{min(a+.12,b)})" for a, b in spans)
            audio_filter += (f",aeval=exprs='if({protected},"
                             f"0.025*sin(2*PI*1000*t)*({tones}),val(ch))':c=same")
        graph = temp / f"{index:03}-graph.txt"
        graph.write_text(video, encoding="utf8")
        ffmpeg(*source_input, "-filter_complex_threads", "2", "-/filter_complex", graph,
               "-map", "[out]", "-map", audio_map, "-t", duration, "-r", "30", *codec,
               "-pix_fmt", "yuv420p", "-af", audio_filter,
               "-ar", "48000", "-ac", "2", *(["-c:a", "pcm_s16le"] if pcm else ["-c:a", "aac", "-b:a", "192k"]), segment)
        print(f"{index + 1}/{len(spec['shots'])} | {duration:.2f}s | {shot.get('label', 'footage')}", flush=True)
    progress = temp / "progress.json"
    state = {"total": len(spec["shots"]), "completed": [], "status": "rendering"}
    def save_progress():
        staging = progress.with_suffix(".tmp")
        staging.write_text(json.dumps(state, indent=2), encoding="utf-8")
        staging.replace(progress)
    save_progress()
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(render_shot, index, shot): index for index, shot in enumerate(spec["shots"])}
            for future in as_completed(futures):
                future.result()
                state["completed"].append(futures[future])
                state["completed"].sort()
                save_progress()
    except Exception:
        state["status"] = "failed"
        save_progress()
        raise
    cutlist = [f"file '{index:03}.{extension}'" for index in range(len(spec["shots"]))]
    manifest = temp / "concat.txt"
    manifest.write_text("\n".join(cutlist) + "\n", encoding="ascii")
    try:
        audio_codec = ["-c:a", "aac", "-b:a", "192k"] if pcm else ["-c:a", "copy"]
        assemble_cut(manifest, args.output, sidecar, burn_srt, embed_srt,
                     spec.get("vertical"), codec, audio_codec)
    except Exception:
        state["status"] = "failed"
        save_progress()
        raise
    state["status"] = "complete"
    save_progress()
    # Prepare the reference-review request without contacting an external service.
    from thumbnails import prepare
    prepare(Path(args.output))
    footage = sum(shot["duration"] for shot in spec["shots"] if "start" in shot)
    total = sum(shot["duration"] for shot in spec["shots"])
    print(f"Footage {footage:.2f}s / {total:.2f}s ({footage/total:.1%}). Render {time.perf_counter()-started:.2f}s.")

if __name__ == "__main__":
    main()





