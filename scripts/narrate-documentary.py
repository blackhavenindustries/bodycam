import re
import time
import wave
from pathlib import Path

from kokoro_onnx import Kokoro

started = time.perf_counter()
output = Path("editorial/narration")
output.mkdir(exist_ok=True)
engine = Kokoro("tools/kokoro-v1.0.onnx", "tools/voices-v1.0.bin")
for index, block in enumerate(re.split(r"(?m)^# ", Path("editorial/narration.md").read_text(encoding="utf-8"))[1:], 1):
    title, text = block.split("\n", 1)
    base = output / f"{index:02}"
    base.with_suffix(".txt").write_text(text.strip() + "\n", encoding="utf-8")
    audio, rate = engine.create(text.strip(), voice="am_michael", speed=0.94, lang="en-us")
    with wave.open(str(base.with_suffix(".wav")), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
    print(f"{index}. {title} | {len(audio)/rate:.2f}s", flush=True)
print(f"Elapsed {time.perf_counter()-started:.2f}s.")
