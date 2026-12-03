"""Assemble the Eustis project timeline and record its chapter/cut timings."""
import csv
import json
import math
import wave
from pathlib import Path

def card(number, label, title, body, footer="BODYCAM STUDIO  /  CASE FILE"):
    audio = Path(f"editorial/narration/{number:02}.wav")
    with wave.open(str(audio)) as stream:
        duration = math.ceil(stream.getnframes() / stream.getframerate() + 0.45)
    return dict(label=label, title=title, body=body, duration=duration, audio=audio.as_posix(),
                footer=footer, graphics="polished")

def shot(start, stop, mute=None, label=None):
    entry = dict(start=start, duration=stop-start)
    if label:
        entry['label'] = label
    if mute:
        entry["mute"] = [[a-start, b-start] for a, b in mute]
    return entry

chapters = {
    "A marked cruiser": [
        card(1, "CASE FILE  /  JULY 4, 2022", "A marked cruiser",
             "An investigation by Eustis police involving an Apopka officer."),
        dict(label="VIEWER NOTE", title="An investigation on camera",
             body="This film includes an arrest and discussion of medical concerns. A citation is an allegation. The final court outcome remains unverified.",
             duration=8, graphics="polished"),
    ],
    "How the officers got there": [
        card(2, "01  /  BACKGROUND", "Eustis, Florida",
             "U.S. 441  /  Report of reckless driving  /  Around 6 p.m.",
             "SOURCE: SPECTRUM NEWS AND WESH, JULY 2022"),
        shot(0, 107, [(96, 107)]), shot(120, 234, [(189, 196.3)]),
    ],
    "At the roadside": [
        card(3, "02  /  ROADSIDE", "What the camera captures",
             "The arrest report, as described by local outlets, attributes additional observations to police."),
        shot(242, 350, [(290, 298), (324, 332)]), shot(391, 515), shot(738, 853),
    ],
    "The medical response": [
        card(4, "03  /  MEDICAL RESPONSE", "Medical personnel arrive",
             "Police observations and reported symptoms are separate pieces of the chronology."),
        shot(864, 937, [(879, 887)]), shot(949, 1006), shot(1131, 1202),
    ],
    "Roadside exercises and the arrest": [
        card(5, "04  /  INVESTIGATION", "Roadside and breath testing",
             "Local reporting describes declined roadside exercises and later breath measurements."),
        shot(1421, 1480), shot(1506, 1602),
    ],
    "Florida's DUI statute": [
        card(6, "05  /  FLORIDA STATUTES", "Two routes under the 2022 law",
             "Driving or actual physical control, plus impairment or a qualifying alcohol measurement.",
             "FLORIDA SENATE  /  2022 FLORIDA STATUTES § 316.193"),
        shot(2277, 2315, label="EUSTIS PD  /  ARRIVAL SEQUENCE  /  SOURCE 37:57"),
    ],
    "The reported measurements": [
        card(7, "06  /  REPORTED BREATH RESULTS", "0.385 and 0.391",
             "Grams of alcohol per 210 liters of breath, as reported by Spectrum News.",
             "2022 STATUTORY BREATH THRESHOLD: 0.08 GRAMS PER 210 LITERS"),
    ],
    "Citation and court status": [
        card(8, "07  /  CASE STATUS", "DUI citation reported",
             "Original charging instrument and final court disposition remain unverified.",
             "SOURCE: SPECTRUM NEWS AND FOX 35, JULY 2022"),
        card(9, "BODYCAM STUDIO", "Sources and credits",
             "Eustis Police Department footage via Wikimedia Commons. Reporting and statute links accompany the film."),
    ],
}
opening = chapters["A marked cruiser"][0]
opening["start"] = 25
opening["label"] = "BODYCAM STUDIO  /  EUSTIS, FLORIDA  /  JULY 4, 2022"
opening.pop("graphics")
chapters["Florida's DUI statute"][0]["layout"] = "law"
chapters["The reported measurements"][0]["layout"] = "results"
offset = 0
output = Path("editorial")
shots = []
chapter_lines = []
with (output / "cutlist.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.writer(stream)
    writer.writerow(["chapter", "timeline_in", "timeline_out", "source_in", "source_out", "narration"])
    for chapter, entries in chapters.items():
        chapter_lines.append(f"{offset//60:02}:{offset%60:02} {chapter}")
        for entry in entries:
            end = offset + entry["duration"]
            source_end = entry["start"] + entry["duration"] if "start" in entry else ""
            writer.writerow([chapter, offset, end, entry.get("start", ""), source_end, entry.get("audio", "")])
            shots.append(entry)
            offset = end
assert 1200 <= offset <= 1500, f"Runtime {offset} outside deliverable"
(output / "documentary.json").write_text(json.dumps({"shots": shots}, indent=2), encoding="utf-8")
(output / "chapters.txt").write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")
print(f"{offset} seconds, {len(shots)} shots")

