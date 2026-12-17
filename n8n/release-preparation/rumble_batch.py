"""Create a local Rumble-Upload batch without transferring media."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess

import rumble_adapter


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def probe(path, ffprobe):
    result = subprocess.run([str(ffprobe), '-v', 'error', '-select_streams', 'v:0',
                             '-show_entries', 'stream=width,height:format=duration',
                             '-of', 'json', str(path)], capture_output=True, text=True,
                            check=True, timeout=90)
    data = json.loads(result.stdout)
    stream = data['streams'][0]
    return {'width': int(stream['width']), 'height': int(stream['height']),
            'duration_seconds': float(data['format']['duration'])}


def probe_image(path, ffprobe):
    result = subprocess.run([str(ffprobe), '-v', 'error', '-select_streams', 'v:0',
                             '-show_entries', 'stream=width,height,codec_name',
                             '-of', 'json', str(path)], capture_output=True, text=True,
                            check=True, timeout=90)
    stream = json.loads(result.stdout)['streams'][0]
    if stream['codec_name'] not in ('mjpeg', 'png', 'webp') or int(stream['width']) <= 0 or int(stream['height']) <= 0:
        raise ValueError('Invalid cover image')
    return {'width': int(stream['width']), 'height': int(stream['height']), 'codec': stream['codec_name']}


def asset(path, reference=None):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('Missing or empty asset')
    checksum = digest(path)
    if reference:
        reference = Path(reference).resolve(strict=True)
        if path.stat().st_size != reference.stat().st_size or checksum != digest(reference):
            raise ValueError(f'Asset differs from approved source: {path}')
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': checksum}


def build(case, manifest_path, ffprobe, probe_video=probe, probe_cover=probe_image):
    case = Path(case).resolve(strict=True)
    manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8-sig'))
    source = [r for r in manifest['destinations'] if r.get('destination') == 'rumble']
    if len(source) != 6 or {r.get('part') for r in source} != set(range(1, 7)):
        raise ValueError('Expected six distinct Rumble parts')
    long_folder, short_folder = case / 'Long-form', case / 'Shorts'
    copy = (long_folder / 'upload-pack' / 'upload-copy.md').read_text(encoding='utf-8-sig')
    videos = list(long_folder.glob('*.mp4'))
    if len(videos) != 1:
        raise ValueError('Expected one approved MP4 in Long-form')
    lead = next((line[3:] for line in copy.splitlines() if line.startswith('1. ') and ' — ' in line), '')
    filename, _, title = lead.partition(' — ')
    if not filename or Path(filename).name != filename or '/' in filename or '\\' in filename:
        raise ValueError('Expected a lead thumbnail filename and title in upload-copy.md')
    title = title.strip()
    pack = long_folder / 'upload-pack'
    long_description = (pack / 'description.txt').read_text(encoding='utf-8-sig').strip()
    hashtag_file = pack / 'rumble-hashtags.json'
    if not hashtag_file.is_file():
        raise ValueError('Missing approved long-form hashtag intent in upload-pack/rumble-hashtags.json')
    long_intent = json.loads(hashtag_file.read_text(encoding='utf-8-sig'))
    if not isinstance(long_intent, dict):
        raise ValueError('Expected a JSON object in upload-pack/rumble-hashtags.json')
    specs = [{'kind': 'full', 'part': 0, 'title': title, 'description': long_description,
              'hashtags': long_intent.get('hashtags'), 'hashtag_exception': long_intent.get('hashtag_exception'),
              'video_path': videos[0],
              'cover_path': long_folder / 'upload-pack' / filename}]
    for row in sorted(source, key=lambda r: r['part']):
        if row.get('issues'):
            raise ValueError('Rumble source contains review issues')
        original_video, original_cover = Path(row['video']['path']), Path(row['cover']['path'])
        specs.append({'kind': 'short', 'part': row['part'], 'title': row['title'],
                      'description': row['description'], 'hashtags': row.get('hashtags'),
                      'hashtag_exception': row.get('hashtag_exception'),
                      'video_path': short_folder / original_video.name,
                      'cover_path': short_folder / 'covers' / original_cover.name,
                      'video_ref': original_video, 'cover_ref': original_cover})
    results, queue = [], []
    for spec in specs:
        title, tags = spec['title'], spec['hashtags']
        if not title.strip() or len(title) > 100:
            raise ValueError('Rumble title invalid')
        description = rumble_adapter.visible_description(
            spec['description'], tags, spec.get('hashtag_exception'))
        video = asset(spec['video_path'], spec.get('video_ref'))
        cover = asset(spec['cover_path'], spec.get('cover_ref'))
        cover.update(probe_cover(cover['path'], ffprobe))
        video.update(probe_video(video['path'], ffprobe))
        if video['width'] <= 0 or video['height'] <= 0 or video['duration_seconds'] <= 0:
            raise ValueError('Invalid video stream')
        if video['bytes'] > 15_000_000_000:
            raise ValueError('Video exceeds the Studio 15 GB limit')
        if spec['kind'] == 'short' and (video['width'] >= video['height'] or video['duration_seconds'] > 180):
            raise ValueError('Short must be vertical and at most three minutes')
        if cover['width'] <= 0 or cover['height'] <= 0 or cover['codec'] not in ('mjpeg', 'png'):
            raise ValueError('Invalid cover image')
        model = rumble_adapter.upstream_model()(local_file_path=video['path'], title=title,
                    description=description, tags=list(tags), thumbnail_local_path=cover['path'],
                    scheduled_date=None)
        data = asdict(model)
        queue.append(data)
        results.append({'kind': spec['kind'], 'part': spec['part'], 'video': video,
                        'cover': cover, 'metadata': data})
    if len({r['video']['sha256'] for r in results}) != 7:
        raise ValueError('Duplicate videos')
    rumble_adapter.verify_roundtrip(queue)
    return {'mode': 'offline_only', 'uploads': 0, 'scheduled': False, 'videos': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case')
    parser.add_argument('--series-manifest', required=True)
    parser.add_argument('--ffprobe', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if output in {Path(args.series_manifest).resolve(), Path(args.case).resolve()}:
        raise ValueError('Output overlaps input')
    result = build(args.case, args.series_manifest, args.ffprobe)
    if output.exists() and json.loads(output.read_text(encoding='utf-8-sig')) != result:
        raise ValueError('Existing batch differs; review before overwriting')
    if not output.exists():
        with output.open('x', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    print(json.dumps({'videos': len(result['videos']), 'uploads': 0, 'output': str(output)}))


if __name__ == '__main__':
    main()
