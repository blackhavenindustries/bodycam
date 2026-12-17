"""Prepare local release metadata and media checks; never publish."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

from visible_hashtags import validate_visible_hashtags

TARGETS = ('youtube_full', 'youtube_shorts', 'instagram_reels', 'tiktok', 'facebook_reels')
SERIES_TARGETS = ('youtube_shorts', 'tiktok', 'instagram_reels', 'rumble')
# Baseline caps are checks, not guarantees of platform eligibility.
BASE_LIMITS = {'youtube_full': (256_000_000_000, 43200), 'youtube_shorts': (256_000_000_000, 180), 'instagram_reels': (1_000_000_000, None)}


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be a non-empty string')
    return value.strip()


def local_file(value, field):
    p = Path(text(value, field))
    if not p.is_absolute() or not p.is_file():
        raise ValueError(f'{field} must be an existing absolute file path: {p}')
    with p.open('rb'):
        pass
    size = p.stat().st_size
    if size <= 0:
        raise ValueError(f'{field} must not be empty: {p}')
    return p.resolve(), size


def timestamp(value, field):
    value = text(value, field)
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)', value):
        raise ValueError(f'{field} must be ISO 8601 with seconds and an explicit UTC offset')
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError(f'{field} is not a valid timestamp') from exc
    if abs(parsed.utcoffset()) > dt.timedelta(hours=14):
        raise ValueError(f'{field} has an invalid UTC offset')
    if parsed <= dt.datetime.now(dt.timezone.utc):
        raise ValueError(f'{field} must be in the future')
    return value


def probe(file, ffprobe):
    result = subprocess.run([ffprobe, '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height', '-of', 'json', str(file)], capture_output=True, text=True, timeout=60, check=True)
    data = json.loads(result.stdout)
    video = next((s for s in data.get('streams', []) if s.get('codec_type') == 'video'), None)
    if not video or not video.get('width') or not video.get('height'):
        raise ValueError(f'No video or image stream with dimensions: {file}')
    return data, video


def optional_list(value, field):
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError(f'{field} must be a list of non-empty strings')
    return value


def prepare(config_path):
    config_path = Path(config_path).resolve(strict=True)
    config = json.loads(config_path.read_text(encoding='utf-8-sig'))
    output = Path(text(config.get('output_manifest'), 'output_manifest'))
    if not output.is_absolute():
        raise ValueError('output_manifest must be an absolute path')
    output = output.resolve()
    if output == config_path:
        raise ValueError('output_manifest must not overwrite the configuration')
    ffprobe = text(config.get('ffprobe', 'ffprobe'), 'ffprobe')
    records = []
    series_mode = 'clips' in config
    batch = config.get('youtube_batch')
    if batch is not None:
        if series_mode or not isinstance(batch, list) or not batch:
            raise ValueError('Use one nonempty youtube_batch without clips')
        series = text(config.get('series'), 'series')
        tasks = []
        for index, item in enumerate(batch):
            target = item.get('destination')
            if target not in ('youtube_full', 'youtube_shorts'):
                raise ValueError('YouTube batch contains another destination')
            tasks.append((target, item, f'youtube_batch[{index}]', item.get('scheduled_at')))
    elif series_mode:
        series = text(config.get('series'), 'series')
        clips = config['clips']
        if not isinstance(clips, list) or not clips:
            raise ValueError('clips must be a non-empty array')
        parts = [clip.get('part') for clip in clips if isinstance(clip, dict)]
        if len(parts) != len(clips) or any(type(part) is not int or part < 1 for part in parts) or len(set(parts)) != len(parts):
            raise ValueError('clips must have unique positive integer part numbers')
        tasks = [(target, clip, f'clips[{index}].{target}', clip.get('schedules', {}).get(target))
                 for index, clip in enumerate(clips) for target in SERIES_TARGETS]
    else:
        tasks = [(target, {**config.get('defaults', {}).get('long' if target == 'youtube_full' else 'short', {}),
                           **config.get('destinations', {}).get(target, {})}, f'destinations.{target}',
                  config.get('schedules', {}).get('long' if target == 'youtube_full' else 'short')) for target in TARGETS]
    for target, item, prefix, scheduled in tasks:
        issues = []
        record = {'destination': target, 'status': 'needs_review', 'issues': issues}
        def check(fn):
            try:
                return fn()
            except (ValueError, KeyError, OSError, subprocess.SubprocessError, json.JSONDecodeError, TypeError) as exc:
                issues.append(str(exc))
                return None
        if batch is not None or target.startswith('youtube_'):
            for key in ('youtube_settings', 'youtube_video_id', 'video_sha256', 'youtube_ab_test'):
                if key in item:
                    record[key] = item[key]
        if series_mode or (batch is not None and target == 'youtube_shorts'):
            record.update(series=series, part=item['part'])
        record['scheduled_at'] = check(lambda: timestamp(scheduled, f'{prefix}.scheduled_at'))
        record['title'] = check(lambda: text(item.get('title'), f'{prefix}.title'))
        record['description'] = check(lambda: text(item.get('description'), f'{prefix}.description'))
        record['hashtags'] = check(lambda: optional_list(item.get('hashtags'), f'{prefix}.hashtags'))
        if 'hashtag_exception' in item:
            record['hashtag_exception'] = item['hashtag_exception']
        if record['description'] is not None and record['hashtags'] is not None:
            visible_copy = record['description']
            if target == 'instagram_reels' and series_mode and record['title']:
                visible_copy = record['title'] + '\n\n' + visible_copy

            def check_hashtags():
                try:
                    validate_visible_hashtags(visible_copy, item.get('hashtags'), item.get('hashtag_exception'))
                except ValueError as exc:
                    raise ValueError(f'{prefix}: {exc}') from exc

            check(check_hashtags)
        record['youtube_tags'] = check(lambda: optional_list(item.get('youtube_tags'), f'{prefix}.youtube_tags'))
        comment = item.get('comment', '')
        if not isinstance(comment, str):
            issues.append(f'{prefix}.comment must be a string')
            comment = ''
        record['first_comment'] = comment
        pinned = item.get('pinned_comment', '' if series_mode or target == 'youtube_shorts' else comment)
        if not isinstance(pinned, str):
            issues.append(f'{prefix}.pinned_comment must be a string')
            pinned = ''
        record['pinned_comment'] = pinned
        record['manual_tasks'] = (['Post the first comment manually'] if comment else []) + (['Post and pin the pinned comment manually, if supported'] if pinned else [])
        if target == 'youtube_full' and pinned:
            record['manual_tasks'] = ['After public release, run the comment step once and use its link to pin the comment in YouTube.']
        record['cover_frame'] = item.get('cover_frame', '')
        if not isinstance(record['cover_frame'], (str, int, float)) or isinstance(record['cover_frame'], bool):
            issues.append(f'{prefix}.cover_frame must be a source reference or seconds')
        if series_mode or (batch is not None and target == 'youtube_shorts'):
            if type(record['cover_frame']) is not int or record['cover_frame'] < 0:
                issues.append(f'{prefix}.cover_frame must be a non-negative integer')
            cover_time = item.get('cover_time')
            if not isinstance(cover_time, str) or not re.fullmatch(r'\d+:[0-5]\d\.\d{2}', cover_time):
                issues.append(f'{prefix}.cover_time must be mm:ss.xx')
            record['cover_time'] = cover_time
        caps = BASE_LIMITS.get(target, (None, None))
        limits = {}
        for key, baseline in zip(('max_video_bytes', 'max_duration_seconds'), caps):
            value = item.get(key)
            if value in (None, 0): value = baseline
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value <= 0 or (key == 'max_video_bytes' and type(value) is not int)):
                issues.append(f'{prefix}.{key} must be a positive number')
                value = baseline
            limits[key] = min(value, baseline) if value is not None and baseline is not None else value
        record['limits'] = limits
        video = check(lambda: local_file(item.get('video'), f'{prefix}.video'))
        cover = check(lambda: local_file(item.get('cover'), f'{prefix}.cover'))
        subtitle = check(lambda: local_file(item.get('subtitle'), f'{prefix}.subtitle')) if series_mode or (target.startswith('youtube_') and item.get('subtitle')) else None
        if subtitle:
            record['subtitle'] = {'path': str(subtitle[0]), 'bytes': subtitle[1]}
        for asset in (video, cover, subtitle):
            if asset and output == asset[0]:
                raise ValueError('output_manifest must not overwrite an input file')
        if video:
            file, size = video
            record['video'] = {'path': str(file), 'bytes': size}
            if limits['max_video_bytes'] is not None and size > limits['max_video_bytes']:
                issues.append(f'Video exceeds configured size limit ({size} bytes)')
            info = check(lambda: probe(file, ffprobe))
            if info:
                data, stream = info
                record['video'].update(width=stream['width'], height=stream['height'])
                try:
                    seconds = float(data['format']['duration'])
                    if not math.isfinite(seconds) or seconds <= 0: raise ValueError('invalid duration')
                    record['video']['duration_seconds'] = seconds
                    if limits['max_duration_seconds'] is not None and seconds > limits['max_duration_seconds']:
                        issues.append(f'Video exceeds duration limit ({seconds} seconds)')
                    if target != 'youtube_full' and stream['width'] > stream['height']:
                        issues.append('Short-form video is landscape; review destination compatibility')
                except (KeyError, ValueError, TypeError):
                    issues.append('Video duration is missing or invalid')
        if cover:
            file, size = cover
            with file.open('rb') as image_file:
                signature = image_file.read(12)
            if not (signature.startswith(b'\xff\xd8\xff') or signature.startswith(b'\x89PNG\r\n\x1a\n') or (signature.startswith(b'RIFF') and signature[8:12] == b'WEBP')):
                issues.append('Cover must be a JPEG, PNG or WebP image')
            record['cover'] = {'path': str(file), 'bytes': size}
            info = check(lambda: probe(file, ffprobe))
            if info:
                record['cover'].update(width=info[1]['width'], height=info[1]['height'])
        if series_mode and target == 'instagram_reels' and not issues:
            from instagram_reels import prepare as prepare_reel
            preview = check(lambda: prepare_reel(record))
            if preview:
                record['instagram_preview'] = {key: preview[key] for key in
                    ('account', 'caption', 'thumb_offset_ms', 'enabled', 'schedule_mode', 'status')}
        record['status'] = 'needs_review' if issues else 'ready_for_manual_review'
        records.append(record)
    result = {'producer': 'Bodycam local release preparation', 'version': 1, 'status': 'prepared_locally_not_published', 'destinations': records}
    if series_mode: result['series'] = series
    if batch is not None:
        from youtube_batch import build_batch
        result['series'] = series
        result['youtube_workflow'] = build_batch(records, config.get('youtube_playlist', {}))
    manifest = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    old = output.read_text(encoding='utf-8') if output.exists() else None
    if old is not None:
        try:
            previous = json.loads(old)
            if previous.get('producer') != 'Bodycam local release preparation' or previous.get('version') != 1:
                raise ValueError('output_manifest exists but is not a recognized release manifest')
        except (json.JSONDecodeError, AttributeError) as exc:
            raise ValueError('output_manifest exists but is not a recognized release manifest') from exc
    changed = old != manifest
    if changed:
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=output.parent, delete=False) as f:
                temp = Path(f.name)
                f.write(manifest)
            os.replace(temp, output)
        finally:
            if temp and temp.exists(): temp.unlink()
    return {'status': 'prepared_locally_not_published', 'output_manifest': str(output), 'changed': changed, 'destination_count': len(records), 'destinations_needing_review': sum(bool(r['issues']) for r in records)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', help='Path to local JSON configuration')
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.config), ensure_ascii=False))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        parser.exit(1, f'Release preparation failed: {exc}\n')
