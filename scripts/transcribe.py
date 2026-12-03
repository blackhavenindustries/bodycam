import argparse
import json
from dataclasses import asdict
import time
import subprocess

import numpy as np
from pathlib import Path

from faster_whisper import WhisperModel

parser = argparse.ArgumentParser()
parser.add_argument("media", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--model", default="small.en")
parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
parser.add_argument('--beam', type=int, default=3)
args = parser.parse_args()

started = time.perf_counter()
model = WhisperModel(args.model, device=args.device, compute_type="int8_float16" if args.device == "cuda" else "int8",
                     cpu_threads=4, download_root="tools/models")
ffmpeg = next(Path("tools/ffmpeg").rglob("ffmpeg.exe")).resolve()
raw = subprocess.check_output([
    str(ffmpeg), "-v", "error", "-i", str(args.media), "-vn",
    "-ac", "1", "-ar", "16000", "-f", "s16le", "-",
])
audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
segments, info = model.transcribe(audio, language="en", vad_filter=True,
                                  word_timestamps=True, beam_size=args.beam)
with args.output.open("w", encoding="utf-8") as output:
    for segment in segments:
        record = {
            "start": segment.start,
            "end": segment.end,
            "text": segment.text.strip(),
            "words": [asdict(word) for word in segment.words or []],
        }
        output.write(json.dumps(record, ensure_ascii=False) + "\n")
        output.flush()
        print(f"{segment.start:8.2f} {record['text']}", flush=True)
print(f"Media seconds: {info.duration:.2f}. Elapsed seconds: {time.perf_counter()-started:.2f}.")


