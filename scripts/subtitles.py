"""Map source transcript cues into a cut list and export SRT and WebVTT."""
import argparse
import json
import re
import textwrap
import wave
from pathlib import Path

def timestamp(seconds, separator):
    hours, remainder = divmod(round(seconds * 1000), 3600000)
    minutes, remainder = divmod(remainder, 60000)
    whole, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole:02}{separator}{milliseconds:03}"

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("transcript", type=Path)
    parser.add_argument("timeline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--landscape-ass", action="store_true", help="Also produce landscape ASS for burning")
    parser.add_argument("--corrections", type=Path, help="JSON map of source segment starts to reviewed caption text")
    parser.add_argument("--narration-alignment", type=Path, help="JSON map of narration file paths to timed lines")
    args = parser.parse_args()
    transcript = [json.loads(line) for line in args.transcript.read_text(encoding="utf-8").splitlines()]
    cues = []
    alignment = load(args.narration_alignment) if args.narration_alignment else {}
    corrections = load(args.corrections) if args.corrections else {}
    offset = 0
    timeline = load(args.timeline)
    for shot in timeline["shots"]:
        duration = shot["duration"]
        if "start" in shot and not shot.get("audio"):
            start = shot["start"]
            stop = start + duration
            for segment in transcript:
                words = [word for word in segment.get("words", []) if
                         start <= word["start"] and word["end"] <= stop and not any(
                             word["start"] - start < b and word["end"] - start > a
                             for a, b in shot.get("mute", []))]
                if words:
                    first = max(0, words[0]["start"] - start)
                    last = min(duration, words[-1]["end"] - start)
                    if last > first:
                        # A reviewed whole line cannot be applied to a trimmed or muted fragment.
                        text = "".join(word["word"] for word in words).strip()
                        correction = corrections.get(f"{segment['start']:.2f}")
                        if correction and (len(words) == len(segment["words"]) or correction == "[Unclear speech]"):
                            text = correction
                        cues.append((offset + first, offset + last,
                                     text))
        elif shot.get("audio"):
            rate = float(shot.get("audio_rate", 1))
            if rate <= 0:
                raise ValueError("audio_rate must be positive")
            audio_path = Path(shot["audio"])
            script_path = audio_path.with_suffix(".txt")
            if audio_path.as_posix() in alignment:
                cues.extend((offset + first / rate, offset + min(duration, last / rate), line)
                            for first, last, line in alignment[audio_path.as_posix()]
                            if first / rate < duration)
            elif script_path.exists():
                with wave.open(str(audio_path)) as stream:
                    seconds = stream.getnframes() / stream.getframerate() / rate
                text = script_path.read_text(encoding="utf-8").strip()
                lines = textwrap.wrap(re.sub(r"\s+", " ", text), width=48)
                weighted = sum(len(line) for line in lines)
                position = 0
                for line in lines:
                    first = seconds * position / weighted
                    position += len(line)
                    last = seconds * position / weighted
                    if first < duration:
                        cues.append((offset + first, offset + min(duration, last), line))
        cues.extend((offset + cue[0], offset + cue[1], cue[2]) for cue in shot.get("captions", []))
        offset += duration
    cues.sort(key=lambda cue: cue[0])
    cues = [
        (first, min(cues[i + 1][0] if i + 1 < len(cues) else offset, max(last, first + .65)), text)
        for i, (first, last, text) in enumerate(cues)
    ]
    cues = [(first, last, text) for first, last, text in cues if last - first >= .23]
    if timeline.get("vertical") or args.landscape_ass:
        output = args.output.with_suffix(".ass")
        header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Focus,Arial,56,&H00FFFFFF,&H0083D0FF,&H00171A20,&H80171A20,-1,0,0,0,100,100,0,0,1,5,1,2,105,105,560,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        if not timeline.get("vertical"):
            header = header.replace("PlayResX: 1080", "PlayResX: 1920").replace(
                "PlayResY: 1920", "PlayResY: 1080").replace(
                "105,105,560,1", "160,160,75,1")
        if timeline.get("vertical"):
            # 39 at 1080x1920 scales to 26 pixels at 720x1280.
            header = header.replace("Style: Focus,Arial,56,", "Style: Focus,Arial,39,")
        events = []
        for start, end, text in cues:
            escaped = text.replace("{", "(").replace("}", ")").replace("\\", "/")
            wrapped = textwrap.wrap(escaped, width=38 if timeline.get("vertical") else 60)
            if timeline.get("vertical") and len(wrapped) > 2:
                raise ValueError(f"Vertical caption at {start:.2f}s exceeds two lines; split and retime the reviewed cue")
            lines = r"\N".join(wrapped)
            start_code, end_code = (timestamp(value, ".")[:-1] for value in (start, end))
            events.append(f"Dialogue: 0,{start_code},{end_code},Focus,,0,0,0,,{{\\fad(75,55)}}{lines}")
        output.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    for extension, separator in (("srt", ","), ("vtt", ".")):
        lines = ["WEBVTT", ""] if extension == "vtt" else []
        for index, (start, end, text) in enumerate(cues, 1):
            lines.extend([str(index), f"{timestamp(start, separator)} --> {timestamp(end, separator)}",
                          text, ""])
        args.output.with_suffix(f".{extension}").write_text("\n".join(lines) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()




