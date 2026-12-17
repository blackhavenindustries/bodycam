"""Offline-only YouTube upload planning and resumable protocol state validation.

This module performs no network requests and has no upload or scheduling command.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import youtube_captions
from visible_hashtags import append_missing_hashtags, validate_visible_hashtags

CHUNK_SIZE = 8 * 1024 * 1024


def youtube_rows(data):
    for row in data['destinations']:
        if row.get('destination') not in ('youtube_full', 'youtube_shorts'):
            continue
        if (row['destination'] == 'youtube_shorts' and not data.get('series')
                and not any(row.get(k) for k in ('video', 'title', 'scheduled_at', 'description', 'cover'))):
            continue
        yield row


def plan(row, now=None, youtube_settings=None):
    if row.get('destination') not in ('youtube_full', 'youtube_shorts'):
        raise ValueError('Expected a YouTube manifest entry')
    if row.get('issues'):
        raise ValueError('Manifest entry has unresolved review issues')
    path = Path(row['video']['path'])
    if not path.is_absolute() or not path.is_file() or path.stat().st_size <= 0:
        raise ValueError('Video must be a nonempty absolute local file')
    if row['video'].get('bytes', path.stat().st_size) != path.stat().st_size:
        raise ValueError('Video size differs from the manifest')
    title, description = row.get('title'), row.get('description')
    if not isinstance(title, str) or not title.strip() or not isinstance(description, str) or not description.strip():
        raise ValueError('Title and description are required')
    if len(title) > 100 or '\ufffd' in title:
        raise ValueError('Invalid YouTube title')
    hashtags, tags = row.get('hashtags'), row.get('youtube_tags', [])
    for values in (hashtags, tags):
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise ValueError('Hashtags and YouTube tags must be lists of strings')
    if any('\ufffd' in tag for tag in tags) or sum(len(tag) + (2 if ' ' in tag else 0) for tag in tags) + max(0, len(tags) - 1) > 500:
        raise ValueError('Invalid YouTube tags')
    description = append_missing_hashtags(description, hashtags)
    validate_visible_hashtags(description, hashtags, row.get('hashtag_exception'))
    scheduled = datetime.fromisoformat(row['scheduled_at'].replace('Z', '+00:00'))
    if scheduled.utcoffset() is None:
        raise ValueError('Schedule requires an explicit offset')
    now = now or datetime.now(timezone.utc)
    if scheduled <= now:
        raise ValueError('Schedule is past; setting a past publication time could publish immediately')
    cover = None
    cover_data = row.get('cover')
    if row['destination'] == 'youtube_full' or cover_data:
        cover = Path(cover_data['path'])
        if not cover.is_absolute() or not cover.is_file() or not cover.stat().st_size:
            raise ValueError('YouTube cover must be an existing nonempty file')
        if row['destination'] == 'youtube_shorts' and cover.suffix.lower() not in ('.jpg', '.jpeg'):
            raise ValueError('Shorts cover must be a JPG file')
        if cover_data.get('bytes', cover.stat().st_size) != cover.stat().st_size:
            raise ValueError('Cover size differs from the manifest')
    if row['destination'] == 'youtube_full':
        comment = row.get('pinned_comment') or row.get('first_comment', '')
    else:
        comment = row.get('pinned_comment', '')
    if not isinstance(comment, str) or (comment and not comment.strip()) or len(comment) > 10000:
        raise ValueError('Invalid YouTube comment')
    snippet = {'title': title, 'description': description, 'tags': tags}
    status = {'privacyStatus': 'private', 'publishAt': scheduled.isoformat()}
    if youtube_settings is None:
        youtube_settings = row.get('youtube_settings')
    if youtube_settings is not None:
        if not isinstance(youtube_settings, dict) or set(youtube_settings) - {'language', 'category_id', 'made_for_kids'}:
            raise ValueError('Invalid YouTube settings')
        language = youtube_settings.get('language', 'en')
        category = youtube_settings.get('category_id', '25')
        made_for_kids = youtube_settings.get('made_for_kids', False)
        if language != 'en' or category != '25' or made_for_kids is not False:
            raise ValueError('Expected English, News & Politics, and not made for kids')
        snippet.update(defaultAudioLanguage=language, categoryId=category)
        if row['destination'] == 'youtube_shorts':
            snippet['defaultLanguage'] = language
        status['selfDeclaredMadeForKids'] = made_for_kids
    return {'path': str(path), 'size': path.stat().st_size, 'cover': str(cover) if cover else None,
            'caption': youtube_captions.prepare(row), 'pin_comment': comment,
            'scheduled_at': scheduled.isoformat(),
            'metadata': {'snippet': snippet, 'status': status},
            'destination': row['destination']}



def content_key(path, channel_id):
    if not channel_id:
        raise ValueError('Expected channel ID is required')
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(CHUNK_SIZE), b''):
            digest.update(chunk)
    return hashlib.sha256((channel_id + ':' + digest.hexdigest()).encode('utf-8')).hexdigest()


def next_chunk(size, range_header):
    if type(size) is not int or size <= 0:
        raise ValueError('Size must be positive')
    if range_header is None:
        offset = 0
    else:
        match = re.fullmatch(r'bytes=0-(\d+)', range_header)
        if not match or int(match[1]) >= size:
            raise ValueError('Invalid resumable upload range')
        offset = int(match[1]) + 1
    return {'offset': offset, 'length': min(CHUNK_SIZE, size - offset),
            'content_range': f'bytes {offset}-{min(offset + CHUNK_SIZE, size) - 1}/{size}'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--part', type=int)
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.manifest).read_text(encoding='utf-8-sig'))
        rows = [r for r in youtube_rows(data) if args.part is None or r.get('part') == args.part]
        if not rows:
            raise ValueError('No matching YouTube entries')
        print(json.dumps({'mode': 'offline_plan_only', 'entries': [plan(r) for r in rows]}, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Offline YouTube plan failed: {exc}\n')
