"""Build an editable timeline, cut list and chapters from an explicit production plan."""
import argparse
import csv
import json
import math
import wave
from editing_policy import check_documentary
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('plan', type=Path, help='JSON plan containing chapters and shots')
parser.add_argument('--output-dir', type=Path, default=Path('editorial'))
args = parser.parse_args()
plan = json.loads(args.plan.read_text(encoding='utf-8-sig'))
chapters = plan['chapters']
if not chapters:
    raise ValueError('Plan must include chapters')
shots, rows, labels = [], [], []
offset = 0.0
for chapter in chapters:
    name = chapter['title']
    if not name or not chapter['shots']:
        raise ValueError('Each chapter needs a title and shots')
    labels.append(f'{int(offset)//60:02}:{int(offset)%60:02} {name}')
    for item in chapter['shots']:
        shot = dict(item)
        if 'duration' not in shot:
            if 'audio' not in shot:
                raise ValueError('Shot requires duration or narration audio')
            with wave.open(shot['audio'], 'rb') as stream:
                shot['duration'] = math.ceil(stream.getnframes() / stream.getframerate() + .45)
        duration = float(shot['duration'])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError('Shot duration must be finite and positive')
        if 'start' in shot and (not math.isfinite(float(shot['start'])) or shot['start'] < 0):
            raise ValueError('Source start must be finite and nonnegative')
        end = offset + duration
        start = shot.get('start')
        rows.append([name, offset, end, start if start is not None else '',
                     start + duration if start is not None else '', shot.get('audio', '')])
        shots.append(shot)
        offset = end
check_documentary(shots)
args.output_dir.mkdir(parents=True, exist_ok=True)
(args.output_dir / 'documentary.json').write_text(json.dumps({'shots': shots}, indent=2) + '\n', encoding='utf-8')
(args.output_dir / 'chapters.txt').write_text('\n'.join(labels) + '\n', encoding='utf-8')
with (args.output_dir / 'cutlist.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(['chapter', 'timeline_in', 'timeline_out', 'source_in', 'source_out', 'narration'])
    writer.writerows(rows)
print(f'{offset:.1f} seconds, {len(shots)} shots')
