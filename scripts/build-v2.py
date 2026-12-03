"""Build the footage-led V2 cut from the preserved V1 timeline."""
import csv
import json
import math
import wave
from pathlib import Path

editorial = Path("editorial")
original = json.loads((editorial / "documentary.json").read_text(encoding="utf-8-sig"))
chapters = list(csv.DictReader((editorial / "cutlist.csv").open(encoding="utf-8")))
assert len(chapters) == len(original["shots"])

# Source times are illustrative excerpts from the corresponding event.
narrated_source = {
    0: (25, "A marked cruiser"),
    2: (49, ""),
    5: (402, ""),
    9: (940, ""),
    13: (1390, ""),
    16: (1598, "Florida DUI law in 2022"),
    18: (2390, "Reported breath readings: 0.385 and 0.391"),
    19: (2430, "Court disposition unverified"),
    20: (2570, "Footage: Eustis Police Department via Wikimedia Commons"),
}

shots, rows = [], []
offset = 0

def append(shot, chapter):
    global offset
    length = shot["duration"]
    start = shot.get("start")
    rows.append((chapter, round(offset, 3), round(offset + length, 3), start,
                 None if start is None else round(start + length, 3),
                 shot.get("audio"), "narrated context" if shot.get("audio") else "picture and source audio"))
    shots.append(shot)
    offset += length

for i, (original_shot, chapter) in enumerate(zip(original["shots"], chapters)):
    chapter = chapter["chapter"]
    shot = original_shot.copy()
    if i == 1:
        continue
    if i in narrated_source:
        start, title = narrated_source[i]
        with wave.open(shot["audio"], "rb") as wav:
            duration = math.ceil(wav.getnframes() / wav.getframerate() / 1.1 + .35)
        label = f"EUSTIS PD  /  NARRATED CONTEXT  /  SOURCE {start//60:02}:{start%60:02}"
        if i == 0:
            label = "EUSTIS, FLORIDA  /  JULY 4, 2022"
        body = {
            0: "An Eustis investigation involving an Apopka officer. A citation is an allegation.",
            16: "Florida Statutes § 316.193",
            18: "Grams per 210 liters of breath  /  Source: Spectrum News",
            19: "DUI citation reported by Spectrum News and FOX 35",
        }.get(i, "")
        append(dict(start=start, duration=duration, audio=shot["audio"], audio_rate=1.1,
                    label=label, title=title, body=body), chapter)
    elif "mute" in shot:
        # Omit already redacted material entirely, keeping small margins at both ends.
        cursor = 0
        for first, last in [*shot["mute"], [shot["duration"] + .35, shot["duration"]]]:
            stop = min(shot["duration"], math.floor((first - .35) * 10) / 10)
            if stop > cursor:
                append(dict(start=shot["start"] + cursor, duration=round(stop - cursor, 3)), chapter)
            cursor = math.ceil((last + .35) * 10) / 10
    else:
        append(shot, chapter)

assert 1200 <= offset <= 1500, offset
(editorial / "documentary-v2.json").write_text(json.dumps({"shots": shots}, indent=2) + "\n", encoding="utf-8")
with (editorial / "cutlist-v2.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(("chapter", "timeline_in", "timeline_out", "source_in", "source_out", "narration", "treatment"))
    writer.writerows(rows)
print(f"{len(shots)} shots, {offset:.1f} seconds")

