"""Check protected source-audio intervals against one or more edit timelines."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intervals", type=Path, help="Approved mute-table rows with source_in and source_out")
    parser.add_argument("timelines", type=Path, nargs="+")
    args = parser.parse_args()
    with args.intervals.open(encoding="utf-8-sig", newline="") as file:
        intervals = [
            (entry["id"], float(entry["source_in"]), float(entry["source_out"]))
            for entry in csv.DictReader(file)
        ]
    if any(not 0 <= first < last for _, first, last in intervals):
        parser.error("Protected intervals must have nonnegative source times and positive duration.")

    misses = []
    epsilon = 1e-6
    for path in args.timelines:
        timeline = json.loads(path.read_text(encoding="utf-8-sig"))
        for index, shot in enumerate(timeline["shots"]):
            if "start" not in shot or shot.get("audio"):
                continue
            source = float(shot["start"])
            duration = float(shot["duration"])
            mutes = sorted(shot.get("mute", []))
            for name, first, last in intervals:
                cursor = max(0, first - source)
                end = min(duration, last - source)
                if cursor + epsilon >= end:
                    continue
                for mute_start, mute_end in mutes:
                    if mute_start > cursor + epsilon:
                        break
                    cursor = max(cursor, mute_end)
                    if cursor + epsilon >= end:
                        break
                if cursor + epsilon < end:
                    misses.append(f"{path} shot {index + 1}: {name} not fully muted or cut")
    if misses:
        raise SystemExit("\n".join(misses))
    print(f"Checked {len(intervals)} protected intervals across {len(args.timelines)} timelines.")


if __name__ == "__main__":
    main()
