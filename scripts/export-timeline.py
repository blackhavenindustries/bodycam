import argparse
import json
from pathlib import Path

import opentimelineio as otio

parser = argparse.ArgumentParser()
parser.add_argument("timeline", type=Path)
parser.add_argument("segments", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
project = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
timeline = otio.schema.Timeline(args.timeline.stem)
def time_range(start, duration):
    return otio.opentime.TimeRange(otio.opentime.RationalTime(start * 30, 30),
                                   otio.opentime.RationalTime(duration * 30, 30))
for kind in (otio.schema.TrackKind.Video, otio.schema.TrackKind.Audio):
    track = otio.schema.Track(name=kind, kind=kind)
    for index, shot in enumerate(project["shots"]):
        path = (args.segments / f"{index:03}.mp4").resolve()
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(path)
        source = otio.schema.ExternalReference(target_url=path.as_uri(),
                                               available_range=time_range(0, shot["duration"]))
        clip = otio.schema.Clip(name=shot.get("title", f"Source {shot.get('start', 0):.0f}s"),
                                media_reference=source, source_range=time_range(0, shot["duration"]),
                                metadata={"bodycam": shot})
        track.append(clip)
    timeline.tracks.append(track)
otio.adapters.write_to_file(timeline, str(args.output))
roundtrip = otio.adapters.read_from_file(str(args.output))
assert len(roundtrip.tracks[0]) == len(project["shots"])
assert abs(roundtrip.duration().to_seconds() - sum(shot["duration"] for shot in project["shots"])) < .001

