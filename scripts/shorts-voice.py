"""Synthesize one Shorts opening or ending line with the approved voice."""
import argparse
import wave
from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--text", required=True, help="Complete line to synthesize")
parser.add_argument("--output", type=Path, required=True, help="Output WAV")
parser.add_argument("--position", default="hook", choices=("hook", "ending"), help="Select the approved timing")
args = parser.parse_args()
if not args.text.strip():
    parser.error("--text must not be blank")

engine = Kokoro("tools/kokoro-v1.0.onnx", "tools/voices-v1.0.bin")
audio, rate = engine.create(args.text, voice="am_michael", speed=1.01 if args.position == "hook" else .91, lang="en-us")
if rate != 24000:
    raise ValueError(f"Unexpected sample rate: {rate}")
active = np.flatnonzero(np.abs(audio) > .003)
if not len(active):
    raise ValueError("Synthesis returned no audible speech")
audio = audio[max(0, active[0] - 600):min(len(audio), active[-1] + 1200)]
audio = audio * min(.78 / np.max(np.abs(audio)), 1.5)
args.output.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(args.output), "wb") as output:
    output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
    output.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
print(f"{args.output}: {len(audio) / rate:.2f}s")
