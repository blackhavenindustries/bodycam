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
    seconds = sum(shot["duration"] for shot in shots)
    if not 20 <= seconds <= 35:
        raise ValueError(f"{name}: {seconds}s must be 20–35 seconds; combine related beats rather than padding")
    (base / f"{name}.json").write_text(
        json.dumps({"vertical": True, "shots": shots}, indent=2), encoding="utf-8")
    tag = plan["tags"]
    platform.extend([f"## {plan['hook']}", "", f"{plan['title']}",
                     f"{plan['body']} {tag} #Shorts", ""])
    print(f"{name} | {seconds}s", flush=True)
Path("editorial/short-platform-copy.md").write_text("\n".join(platform) + "\n", encoding="utf-8")
