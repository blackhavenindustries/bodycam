import json
import math
import wave
from pathlib import Path

from kokoro_onnx import Kokoro

plans = json.loads(Path("editorial/short-plans.json").read_text(encoding="utf-8-sig"))
base = Path("editorial/shorts")
base.mkdir(exist_ok=True)
engine = Kokoro("tools/kokoro-v1.0.onnx", "tools/voices-v1.0.bin")
platform = ["# Shorts platform copy", "Footage credit for every post: Eustis PD via Wikimedia Commons."]
for plan in plans:
    name = plan["id"]
    audio_path = base / f"{name}.wav"
    audio, rate = engine.create(plan["narration"], voice="am_michael", speed=0.96, lang="en-us")
    with wave.open(str(audio_path), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
    audio_path.with_suffix(".txt").write_text(plan["narration"], encoding="utf-8")
    seconds = math.ceil(len(audio) / rate + 0.5)
    def save(hook, suffix):
        clip = dict(start=plan["start"], duration=plan["duration"], crop_x=plan["crop_x"],
                    label="EUSTIS PD   /   JULY 4, 2022", title=hook, body=plan["sub"])
        for field in ("reframe", "mute"):
            if field in plan:
                clip[field] = plan[field]
        card = dict(label="BODYCAM STUDIO", title=plan["title"], body=plan["body"],
                    duration=seconds, audio=audio_path.as_posix())
        assert 30 <= clip["duration"] + seconds <= 90
        (base / f"{name}{suffix}.json").write_text(
            json.dumps({"vertical": True, "shots": [clip, card]}, indent=2), encoding="utf-8")
    save(plan["hook"], "")
    if plan.get("alternate"):
        save(plan["alternate"], "-alt")
    tag = plan["tags"]
    platform.extend([
        f"## {plan['hook']}", "", f"YouTube Shorts — {plan['title']}",
        f"{plan['body']} {tag} #Shorts", "",
        f"Instagram — {plan['hook']}", f"{plan['narration']} {tag}", "",
        f"TikTok — {plan['hook']}", f"{plan['sub']}. {plan['body']} {tag}", "",
        f"Facebook — {plan['title']}", f"{plan['narration']} {tag}", ""
    ])
    print(f"{name} | {plan['duration'] + seconds}s", flush=True)
Path("editorial/short-platform-copy.md").write_text("\n".join(platform) + "\n", encoding="utf-8")


