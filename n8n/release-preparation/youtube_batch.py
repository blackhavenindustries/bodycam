"""Network-free plan shared by native n8n, Podman and the Windows verifier."""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from youtube_uploader import plan


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def paired_test(row):
    test = row['youtube_ab_test']
    if row['destination'] != 'youtube_full' or test.get('mode') != 'title_and_thumbnail':
        raise ValueError('Paired testing requires a full video and title_and_thumbnail mode')
    variants = test.get('variants', [])
    if len(variants) != 3:
        raise ValueError('Expected three ordered title and thumbnail pairs')
    pairs = []
    for label, variant in zip('ABC', variants):
        title, path = variant['title'], Path(variant['cover'])
        if not title.strip() or len(title) > 100 or any(c in title for c in '<>\ufffd'):
            raise ValueError('Invalid test title')
        if not path.is_absolute() or not path.is_file():
            raise ValueError('Missing test thumbnail')
        with path.open('rb') as image:
            if not image.read(8).startswith((b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n')):
                raise ValueError('Invalid test thumbnail')
        pairs.append(dict(label=label, title=title, cover=variant['cover'], sha256=digest(path)))
    if len({p['title'].strip().casefold() for p in pairs}) != 3 or len({p['sha256'] for p in pairs}) != 3:
        raise ValueError('Test titles and thumbnails must be distinct')
    if pairs[0]['title'] != row['title'] or pairs[0]['sha256'] != digest(row['cover']['path']):
        raise ValueError('Pair A must match the primary title and cover')
    evidence = test.get('studio_observation')
    action = 'check_studio_before_setup'
    if evidence is not None:
        if (not row.get('youtube_video_id') or evidence.get('video_id') != row['youtube_video_id']
                or evidence.get('scheduled_at') != row['scheduled_at']
                or evidence.get('pairs') != [[p['title'], p['sha256']] for p in pairs]
                or evidence.get('state') not in ('waiting_for_public', 'running', 'completed')):
            raise ValueError('Saved Studio test differs from the video, schedule or pairs')
        action = 'preserve_existing_test'
    return dict(mode=test['mode'], variants=pairs, action=action, studio_observation=evidence,
                instructions=['Confirm Advanced features and audience eligibility in Studio',
                              'Use Title and thumbnail, Set test, then Save and reload the report',
                              'A scheduled private video can wait for public release. Do not publish early',
                              'Recheck Studio after release and record the winner by watch time share'])


def build_batch(records, playlist):
    shorts = [r for r in records if r['destination'] == 'youtube_shorts']
    full = [r for r in records if r['destination'] == 'youtube_full']
    if len(full) > 1 or not records or len(shorts) + len(full) != len(records):
        raise ValueError('Expected a single YouTube series with at most one full video')
    if any(type(r.get('part')) is not int for r in shorts):
        raise ValueError('Each Short needs a part number')
    shorts.sort(key=lambda r: r['part'])
    if [r['part'] for r in shorts] != list(range(1, len(shorts)+1)):
        raise ValueError('Shorts must be numbered consecutively from 1')
    if not isinstance(playlist, dict) or not playlist.get('title', '').strip():
        raise ValueError('Set youtube_playlist.title')
    if 'id' in playlist and not re.fullmatch(r'[a-zA-Z0-9_-]{10,100}', playlist['id']):
        raise ValueError('Invalid playlist ID')
    ids, hashes, jobs = set(), set(), []
    previous = None
    for r in shorts + full:
        entry = plan(r)
        when = datetime.fromisoformat(entry['scheduled_at'])
        if r in shorts:
            if previous and when <= previous:
                raise ValueError('Shorts must have distinct, increasing release times')
            previous = when
        video_id = r.get('youtube_video_id')
        if 'youtube_video_id' in r:
            if not isinstance(video_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{11}', video_id) or video_id in ids:
                raise ValueError('Invalid or duplicate YouTube video ID')
            ids.add(video_id)
        sha = digest(entry['path'])
        if sha in hashes or r.get('video_sha256', sha) != sha:
            raise ValueError('Duplicate or changed video in YouTube batch')
        hashes.add(sha)
        r['video_sha256'] = sha
        caption = entry['caption']
        warnings = []
        if not caption:
            warnings.append('Missing English captions')
        elif '\ufffd' in Path(caption['path']).read_text(encoding='utf-8-sig'):
            warnings.append('Review replacement character in SRT against source audio')
        if not r.get('youtube_tags'):
            warnings.append('No search tags supplied')
        jobs.append(dict(part=r.get('part'), destination=r['destination'], video_id=video_id,
                         action='verify_existing' if video_id else 'check_studio_before_upload',
                         sha256=sha, cover_sha256=digest(entry['cover']) if entry['cover'] else None,
                         caption_sha256=caption['sha256'] if caption else None,
                         caption_cues=caption['cues'] if caption else 0,
                         chicago=when.astimezone(ZoneInfo('America/Chicago')).isoformat(),
                         utc=when.astimezone(timezone.utc).isoformat().replace('+00:00','Z'),
                         warnings=warnings, comment_after_public=bool(entry['pin_comment'])))
        if 'youtube_ab_test' in r:
            jobs[-1]['youtube_ab_test'] = paired_test(r)
    return {'mode':'offline', 'playlist':playlist, 'jobs_in_playlist_order':jobs,
            'related_video':{'target':full[0].get('youtube_video_id'), 'requires':'advanced_features_and_public_full_video',
                             'shorts':[r.get('youtube_video_id') for r in shorts]} if shorts and full else None,
            'studio_checks':['Phone verification for long uploads and custom covers',
                             'Copyright and processing checks before scheduling',
                             'Verify Subscribe and playlist end screen clear of closing text',
                             'Pin the exact comment only after publication']}


def playlist_difference(current, expected):
    """Only an exact prefix can safely be extended. Never reorder or delete."""
    if not expected or not all(expected) or len(set(expected)) != len(expected):
        raise ValueError('Playlist requires unique verified video IDs')
    if current != expected[:len(current)]:
        raise ValueError('Playlist membership or order differs. Review in Studio.')
    return expected[len(current):]
