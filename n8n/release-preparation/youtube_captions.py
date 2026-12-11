"""Validate local SRT captions and provide an injectable YouTube captions call."""
import hashlib
import math
from pathlib import Path
import re

_TIMESTAMP = r'(\d{2,}):(\d{2}):(\d{2}),(\d{3})'
_TIMING = re.compile(rf'^{_TIMESTAMP} --> {_TIMESTAMP}$')


def _seconds(parts):
    hours, minutes, seconds, millis = map(int, parts)
    if minutes >= 60 or seconds >= 60:
        raise ValueError('Invalid SRT timestamp')
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def prepare(row):
    destination = row.get('destination')
    if destination not in ('youtube_full', 'youtube_shorts'):
        return None
    explicit = row.get('subtitle', {}).get('path')
    if destination == 'youtube_shorts' and not explicit:
        return None
    video = row['video']
    path = Path(explicit) if explicit else Path(video['path']).with_suffix('.srt')
    if not path.exists() and not explicit:
        return None
    if not path.is_absolute() or path.suffix.lower() != '.srt' or not path.is_file():
        raise ValueError('Caption must be an existing absolute local SRT file')
    duration = video.get('duration_seconds')
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        raise ValueError('A positive video duration is required for captions')
    data = path.read_bytes()
    if row.get('subtitle', {}).get('bytes', len(data)) != len(data):
        raise ValueError('Caption size differs from the manifest')
    try:
        content = data.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeDecodeError as exc:
        raise ValueError('Caption must be UTF-8') from exc
    if '\r' in content or not content.strip():
        raise ValueError('Invalid or empty SRT')
    blocks = re.split(r'\n[ \t]*\n', content.strip())
    previous_end = 0
    for index, block in enumerate(blocks, 1):
        lines = block.split('\n')
        match = _TIMING.fullmatch(lines[1]) if len(lines) >= 3 else None
        if lines[0] != str(index) or not match or not all(line.strip() for line in lines[2:]):
            raise ValueError(f'Invalid SRT cue {index}')
        start, end = _seconds(match.groups()[:4]), _seconds(match.groups()[4:])
        if start < previous_end or end <= start or end > duration + 0.001 + 1e-9:
            raise ValueError(f'Invalid timing in SRT cue {index}')
        previous_end = end
    return {'path': str(path), 'language': 'en', 'cues': len(blocks),
            'sha256': hashlib.sha256(data).hexdigest()}


def insert(api, video_id, caption):
    with open(caption['path'], 'rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != caption['sha256']:
            raise ValueError('Caption changed after validation')
        stream.seek(0)
        from googleapiclient.http import MediaIoBaseUpload
        media = MediaIoBaseUpload(stream, mimetype='application/octet-stream', resumable=False)
        response = api.captions().insert(
            part='snippet', body={'snippet': {'videoId': video_id, 'language': caption['language'], 'name': 'English', 'isDraft': False}},
            media_body=media).execute()
    return response['id']
