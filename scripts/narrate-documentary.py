import re
import time
import wave
from pathlib import Path

import subprocess
import sys

started = time.perf_counter()
output = Path("editorial/narration")
output.mkdir(exist_ok=True)

for index, block in enumerate(re.split(r"(?m)^# ", Path("editorial/narration.md").read_text(encoding="utf-8"))[1:], 1):
    title, text = block.split("\n", 1)
    base = output / f"{index:02}"
    base.with_suffix(".txt").write_text(text.strip() + "\n", encoding="utf-8")
    subprocess.run([sys.executable, str(Path(__file__).with_name("narrate.py")),
                    str(base.with_suffix(".txt")), str(base.with_suffix(".wav"))], check=True)
    with wave.open(str(base.with_suffix(".wav")), "rb") as stream:
        duration = stream.getnframes() / stream.getframerate()
    print(f"{index}. {title} | {duration:.2f}s", flush=True)
print(f"Elapsed {time.perf_counter()-started:.2f}s.")
