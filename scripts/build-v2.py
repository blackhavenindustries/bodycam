"""Create a footage-led revision from a timeline and explicit revision plan."""
import argparse
import csv
import json
import math
import wave
from editing_policy import check_documentary
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('timeline', type=Path)
parser.add_argument('cutlist', type=Path)
parser.add_argument('plan', type=Path, help='JSON with narrated shot replacements and optional skip indices')
parser.add_argument('--output-dir', type=Path, default=Path('editorial'))
args = parser.parse_args()
original = json.loads(args.timeline.read_text(encoding='utf-8-sig'))
with args.cutlist.open(encoding='utf-8-sig', newline='') as f:
    chapters = list(csv.DictReader(f))
plan = json.loads(args.plan.read_text(encoding='utf-8-sig'))
if len(chapters) != len(original['shots']):
    raise ValueError('Cut list and timeline must contain the same number of shots')
replacements = {int(k): v for k, v in plan.get('narrated', {}).items()}
skip = set(plan.get('skip', []))
if any(i < 0 or i >= len(chapters) for i in set(replacements) | skip) or skip & replacements.keys():
    raise ValueError('Invalid or conflicting shot indices')
margin = float(plan.get('mute_margin', .35))
if not math.isfinite(margin) or margin < 0:
    raise ValueError('Mute margin must be finite and nonnegative')
shots, rows = [], []
offset = 0.0

def append(shot, chapter):
    global offset
    length = float(shot['duration'])
    start = shot.get('start')
    if not math.isfinite(length) or length <= 0 or (start is not None and (not math.isfinite(float(start)) or start < 0)):
        raise ValueError('Shot needs positive finite duration and nonnegative source time')
    rows.append((chapter, round(offset, 3), round(offset + length, 3), start,
                 '' if start is None else round(start + length, 3),
                 shot.get('audio', ''), 'narrated context' if shot.get('audio') else 'picture and source audio'))
    shots.append(shot)
    offset += length

for i, (old, chapter) in enumerate(zip(original['shots'], chapters)):
    if i in skip:
        continue
    shot = dict(old)
    if i in replacements:
        shot.update(replacements[i])
        if 'start' not in shot or 'audio' not in shot:
            raise ValueError(f'Replacement {i} needs source start and narration audio')
        rate = float(shot.get('audio_rate', 1.0))
        if not 0.5 <= rate <= 2:
            raise ValueError('Narration rate must be between 0.5 and 2')
        if 'duration' not in replacements[i]:
            with wave.open(shot['audio'], 'rb') as wav:
                shot['duration'] = math.ceil(wav.getnframes() / wav.getframerate() / rate + .35)
        shot.pop('mute', None)
        append(shot, chapter['chapter'])
    elif shot.get('mute'):
        cursor = 0.0
        intervals = sorted(shot['mute'])
        if 'start' not in shot or any(a < 0 or b <= a or b > shot['duration'] for a, b in intervals):
            raise ValueError(f'Invalid mute intervals for shot {i}')
        for first, last in intervals + [[shot['duration'] + margin, shot['duration']]]:
            stop = min(shot['duration'], max(0, first - margin))
            if stop > cursor:
                part = {k: v for k, v in shot.items() if k != 'mute'}
                part.update(start=shot['start'] + cursor, duration=round(stop - cursor, 3))
                append(part, chapter['chapter'])
            cursor = max(cursor, last + margin)
    else:
        append(shot, chapter['chapter'])
check_documentary(shots)
args.output_dir.mkdir(parents=True, exist_ok=True)
(args.output_dir / 'documentary-v2.json').write_text(json.dumps({'shots': shots}, indent=2) + '\n', encoding='utf-8')
with (args.output_dir / 'cutlist-v2.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(('chapter', 'timeline_in', 'timeline_out', 'source_in', 'source_out', 'narration', 'treatment'))
    writer.writerows(rows)
print(f'{len(shots)} shots, {offset:.1f} seconds')
