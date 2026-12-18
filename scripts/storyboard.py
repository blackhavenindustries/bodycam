"""Create a visual shot contact sheet and record explicit approval of its inputs."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from render import FFMPEG, SOURCE, font, graphic, footage_filter, source_path
from motion import make_frame, item_count_at


def fingerprint(path):
    h = hashlib.sha256()
    h.update(path.read_bytes())
    spec = json.loads(path.read_text(encoding='utf-8-sig'))
    paths = set()
    paths.update(str(source_path(shot)) for shot in spec['shots'] if 'start' in shot)
    for shot in spec['shots']:
        paths.update(
            name for name in [
                shot.get('card_image'),
                shot.get('css_overlay'),
                shot.get('audio'),
                (shot.get('motion') or {}).get('image')] if name)
    for name in sorted(paths):
        p = Path(name)
        h.update(str(p).encode())
        with p.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('timeline', type=Path)
    parser.add_argument('output', type=Path, help='Storyboard PNG')
    parser.add_argument('--approve', action='store_true', help='Record approval after inspecting the PNG')
    args = parser.parse_args()
    approval = args.output.with_suffix('.approval.json')
    digest = fingerprint(args.timeline)
    if args.approve:
        metadata = args.output.with_suffix('.storyboard.json')
        recorded = json.loads(metadata.read_text(encoding='utf-8'))
        if recorded['fingerprint'] != digest or recorded['image_sha256'] != hashlib.sha256(
                args.output.read_bytes()).hexdigest():
            raise ValueError(
                'Timeline, graphic asset, or storyboard changed; regenerate and inspect before approving')
        approval.write_text(json.dumps(
            {'fingerprint': digest, 'storyboard': str(args.output)}, indent=2), encoding='utf-8')
        print(f'Approval recorded: {approval}')
        return
    spec = json.loads(args.timeline.read_text(encoding='utf-8-sig'))
    shots = spec['shots']
    w, h = (1080, 1920) if spec.get('vertical') else (1920, 1080)
    thumb_w, thumb_h = (180, 320) if spec.get('vertical') else (320, 180)
    cols = 3
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * (thumb_w + 24) + 24, rows * (thumb_h + 75) + 24), '#111820')
    draw = ImageDraw.Draw(sheet)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix('.frame.png')
    offset = 0
    for i, shot in enumerate(shots):
        x = 24 + (i % cols) * (thumb_w + 24)
        y = 24 + (i // cols) * (thumb_h + 75)
        motion = shot.get('motion')
        if 'start' in shot:
            tmp.unlink(missing_ok=True)
            sample = float(shot.get('css_overlay_seconds', shot['duration'])) / 2
            filter_graph = f"[0:v]{footage_filter(spec, shot, i, sample)},setsar=1[out]"
            subprocess.run([FFMPEG, '-nostdin', '-v', 'error', '-y', '-ss',
                            str(float(shot['start']) + sample),
                            '-i', str(source_path(shot)), '-filter_complex', filter_graph, '-map', '[out]',
                            '-frames:v', '1', str(tmp)], check=True)
            if not tmp.is_file():
                raise ValueError(f"No source frame at midpoint of shot {i + 1}")
            with Image.open(tmp) as img:
                frame = img.convert('RGBA')
            if shot.get('css_overlay'):
                subprocess.run([FFMPEG, '-v', 'error', '-y', '-ss', str(sample),
                                '-i', shot['css_overlay'], '-vf', f'scale={w}:{h},format=rgba',
                                '-frames:v', '1', str(tmp)], check=True)
                with Image.open(tmp) as overlay:
                    frame.alpha_composite(overlay.convert('RGBA'))
            elif motion:
                make_frame(tmp, w, h, motion, overlay=True)
                with Image.open(tmp) as overlay:
                    frame.alpha_composite(overlay.convert('RGBA'))
            elif shot.get('label', spec.get('footage_label', '')) or shot.get('title'):
                graphic(
                    tmp, w, h, shot.get(
                        'label', spec.get(
                            'footage_label', '')), shot.get(
                        'title', ''), shot.get(
                        'body', ''), overlay=True)
                with Image.open(tmp) as overlay:
                    frame.alpha_composite(overlay.convert('RGBA'))
        elif shot.get('css_overlay'):
            subprocess.run([FFMPEG, '-v', 'error', '-y', '-ss', str(float(shot['duration']) / 2),
                            '-i', shot['css_overlay'], '-vf', f'scale={w}:{h},format=rgba',
                            '-frames:v', '1', str(tmp)], check=True)
            frame = Image.new('RGBA', (w, h), '#111820')
            with Image.open(tmp) as overlay:
                frame.alpha_composite(overlay.convert('RGBA'))
        elif motion:
            make_frame(tmp, w, h, motion)
            with Image.open(tmp) as img:
                frame = img.convert('RGBA')
        elif shot.get('card_image'):
            with Image.open(shot['card_image']) as img:
                frame = img.convert('RGBA')
        else:
            graphic(tmp, w, h, shot['label'], shot['title'], shot.get('body', ''),
                    shot.get('footer', 'BODYCAM STUDIO  /  CASE FILE'),
                    layout=shot.get('layout', ''), layout_data=shot.get('layout_data'))
            with Image.open(tmp) as img:
                frame = img.convert('RGBA')
        sheet.paste(frame.convert('RGB').resize((thumb_w, thumb_h)), (x, y))
        caption = f'{i + 1}  EDIT {offset:.1f}s  |  {shot["duration"]}s'
        draw.text((x, y + thumb_h + 5), caption, fill='white', font=font(14))
        if 'start' in shot:
            camera = Path(shot.get('source', 'source/original.webm')).parent.parent.name
            draw.text((x, y + thumb_h + 24), f'{camera} SRC {shot["start"]}s',
                      fill='#d1d8e0', font=font(13))
        label = 'CSS motion' if shot.get('css_overlay') else (motion or {}).get(
            'type', shot.get('label', 'notice' if shot.get('card_image') else 'footage'))
        draw.text((x, y + thumb_h + 42), str(label)[:22], fill='#ffd083', font=font(13))
        offset += float(shot['duration'])
    tmp.unlink(missing_ok=True)
    sheet.save(args.output)
    args.output.with_suffix('.storyboard.json').write_text(json.dumps(
        {'fingerprint': digest, 'image_sha256': hashlib.sha256(args.output.read_bytes()).hexdigest()}, indent=2), encoding='utf-8')
    approval.unlink(missing_ok=True)
    print(f'Inspect {args.output}, then repeat with --approve')


if __name__ == '__main__':
    main()
