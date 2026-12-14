import argparse
import time
from pathlib import Path

import wave
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("text", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--voice", default="take-e")
args = parser.parse_args()
if args.voice == "take-e":
    root = Path(__file__).resolve().parents[1]
    python = root / "tools/supertonic-env/Scripts/python.exe"
    if not python.is_file():
        parser.error("Set up Take E using .agents/skills/bodycam-narration/SKILL.md")
    raise SystemExit(subprocess.call([str(python), str(root / "scripts/narrate_take_e.py"),
                                      str(args.text), str(args.output)]))

from kokoro_onnx import Kokoro
started = time.perf_counter()
engine = Kokoro("tools/kokoro-v1.0.onnx", "tools/voices-v1.0.bin")
audio, rate = engine.create(args.text.read_text(encoding="utf-8"), voice=args.voice,
                            speed=0.96, lang="en-us")
with wave.open(str(args.output), "wb") as output:
    output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
    output.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
print(f"{args.voice}: {len(audio)/rate:.2f} audio seconds, {time.perf_counter()-started:.2f} elapsed seconds")

