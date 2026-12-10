import json
from pathlib import Path

plans = json.loads(Path("editorial/short-plans.json").read_text(encoding="utf-8-sig"))
base = Path("editorial/shorts")
base.mkdir(exist_ok=True)
platform = ["# Shorts platform copy"]
for plan in plans:
    name = plan["id"]
    shots = plan.get("shots") or [{key: plan[key] for key in ("start", "duration", "crop_x", "reframe", "mute", "masks") if key in plan}]
    if not shots or any("start" not in shot or shot["duration"] <= 0 or shot.get("audio") for shot in shots):
        raise ValueError(f"{name}: each shot must be positive-duration footage with original audio")
    if any(b["start"] < a["start"] + a["duration"] for a, b in zip(shots, shots[1:])):
        raise ValueError(f"{name}: footage must run in chronological order without overlap")
    # A separate closing shot keeps voiceover out of the camera exchange.
    ending = plan.get("ending")
    if ending is not None:
        if not ending.get("audio") or ending.get("duration", 0) <= 0 or "start" not in ending:
            raise ValueError(f"{name}: ending needs moving footage, duration and narration audio")
        if ending["start"] < shots[-1]["start"] + shots[-1]["duration"]:
            if ending.get("label") != "REPLAY":
                raise ValueError(f"{name}: label repeated closing footage REPLAY")
        shots = [*shots, ending]
    seconds = sum(shot["duration"] for shot in shots)
    if not 20 <= seconds <= 40:
        raise ValueError(f"{name}: {seconds}s must be 20–40 seconds; combine related beats rather than padding")
    (base / f"{name}.json").write_text(
        json.dumps({"vertical": True, "shots": shots}, indent=2), encoding="utf-8")
    tag = plan["tags"]
    platform.extend([f"## {plan.get('hook') or plan['title']}", "", f"{plan['title']}",
                     f"{plan['body']} {tag} #Shorts", ""])
    print(f"{name} | {seconds}s", flush=True)
Path("editorial/short-platform-copy.md").write_text("\n".join(platform) + "\n", encoding="utf-8")
