"""Render the approved Take E narration preset to a local WAV."""

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text_file", nargs="?", type=Path, help="UTF-8 narration script")
    parser.add_argument("output_file", nargs="?", type=Path, help="Destination WAV")
    parser.add_argument("--text", help="Inline narration text")
    parser.add_argument("--output", type=Path, help="Destination WAV for inline text")
    parser.add_argument("--ffmpeg", help="FFmpeg executable path")
    args = parser.parse_args()

    if args.text is None and args.text_file and args.output_file and args.output is None:
        text = args.text_file.read_text(encoding="utf-8-sig").strip()
        output = args.output_file
        if args.text_file.resolve() == output.resolve():
            parser.error("The narration script and output must be different files.")
    elif args.text is not None and args.output and not (args.text_file or args.output_file):
        text = args.text.strip()
        output = args.output
    else:
        parser.error("Supply TEXT_FILE OUTPUT_FILE or --text SCRIPT --output OUTPUT_FILE.")
    if not text:
        parser.error("The narration script is empty.")
    if output.suffix.lower() != ".wav":
        parser.error("The output path must end in .wav.")
    ffmpeg = args.ffmpeg or next(
        iter(sorted((ROOT / "tools" / "ffmpeg").glob("*/bin/ffmpeg.exe"))),
        shutil.which("ffmpeg"),
    )
    if not ffmpeg:
        parser.error("FFmpeg was not found. Supply its path with --ffmpeg.")

    from supertonic import TTS

    engine = TTS(model="supertonic-3", auto_download=False, intra_op_num_threads=4)
    samples, _ = engine.synthesize(
        text,
        engine.get_voice_style("M3"),
        lang="en",
        speed=1.02,
        total_steps=18,
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        raw_path = Path(directory) / "raw.wav"
        output_path = Path(directory) / "take-e.wav"
        with wave.open(str(raw_path), "wb") as raw:
            raw.setparams((1, 2, engine.sample_rate, 0, "NONE", "not compressed"))
            raw.writeframes((samples.clip(-1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run(
            [
                str(ffmpeg), "-hide_banner", "-loglevel", "error", "-i", str(raw_path),
                "-af", "loudnorm=I=-17:TP=-2:LRA=8",
                "-ar", "44100", "-c:a", "pcm_s16le", str(output_path),
            ],
            check=True,
        )
        output_path.replace(output)
    print(f"Take E (Supertonic 3 M3) saved to {output}")


if __name__ == "__main__":
    main()
