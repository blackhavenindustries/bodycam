"""Read-only verification of an existing YouTube upload against an offline plan.

The injected thumbnail_reader(url) returns image bytes. No network client is created
here; callers must supply a read-only API client and reader.
"""
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import hashlib
import re
import unicodedata
from urllib.parse import urlsplit


def _text(value):
    return unicodedata.normalize('NFC', value or '').replace('\r\n', '\n').replace('\r', '\n').strip()


def _utc(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.utcoffset() is None:
        raise ValueError('Timestamp must include a timezone')
    return dt.astimezone(timezone.utc)


def _srt(data):
    text = data.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    cues = []
    for block in re.split(r'\n\s*\n', text.strip()):
        lines = block.split('\n')
        if len(lines) < 3 or not re.fullmatch(r'\d+', lines[0].strip()):
            raise ValueError('Invalid SRT cue')
        timing = re.fullmatch(r'(\d{2,}:\d\d:\d\d,\d{3})\s*-->\s*(\d{2,}:\d\d:\d\d,\d{3})', lines[1].strip())
        if not timing:
            raise ValueError('Invalid SRT timing')
        cues.append((timing.group(1), timing.group(2), _text('\n'.join(lines[2:]))))
    if not cues:
        raise ValueError('Empty SRT')
    return cues


def _allowed_thumbnail(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'https' and parts.hostname in ('i.ytimg.com', 'i9.ytimg.com', 'img.youtube.com')
                and not parts.username and not parts.password and parts.port in (None, 443))
    except ValueError:
        return False


def _image_difference(path, remote):
    from PIL import Image, ImageChops, ImageOps, ImageStat
    with Image.open(path) as image:
        local = image.convert('RGB')
    remote = ImageOps.fit(remote, local.size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    local = local.resize((128, 128), Image.Resampling.LANCZOS)
    remote = remote.resize((128, 128), Image.Resampling.LANCZOS)
    return sum(ImageStat.Stat(ImageChops.difference(local, remote)).mean) / 3


def check_quota(error):
    if 'quotaExceeded' in str(error) or 'dailyLimitExceeded' in str(error):
        raise RuntimeError('YouTube quotaExceeded. Wait for the daily quota reset.') from None


def verify(api, channel_id, video_id, entry, *, thumbnail_reader=None, deep=True):
    """Return findings; `ok` is true only if every applicable check passed.

    api supplies YouTube discovery-style videos().list and captions().list/download.
    The thumbnail reader is injected separately and receives the thumbnail URL.
    """
    findings = []

    def check(name, passed, detail=''):
        findings.append({'check': name, 'status': 'pass' if passed else 'fail', 'detail': detail})

    def unknown(name, detail):
        findings.append({'check': name, 'status': 'unverified', 'detail': detail})

    try:
        response = api.videos().list(part='snippet,status,fileDetails,processingDetails,contentDetails', id=video_id).execute()
    except Exception as exc:
        check_quota(exc)
        unknown('video', 'YouTube video lookup failed')
        return {'ok': False, 'video_id': video_id, 'findings': findings}
    items = response.get('items', [])
    if len(items) != 1 or items[0].get('id') != video_id:
        unknown('video', 'Video was not uniquely returned')
        return {'ok': False, 'video_id': video_id, 'findings': findings}
    video = items[0]
    snippet, status = video.get('snippet', {}), video.get('status', {})
    expected = entry['metadata']
    check('ownership', bool(channel_id) and snippet.get('channelId') == channel_id)
    file = video.get('fileDetails', {})
    for key, actual, expected_value in (
        ('filename', file.get('fileName'), Path(entry['path']).name),
        ('size', str(file.get('fileSize')) if file.get('fileSize') is not None else None, str(entry['size'])),
    ):
        if actual is None:
            unknown(key, 'YouTube did not return file details')
        else:
            check(key, actual == expected_value, f'actual={actual!r}, expected={expected_value!r}')
    check('upload_status', status.get('uploadStatus') == 'processed', str(status.get('uploadStatus')))
    processing = video.get('processingDetails', {}).get('processingStatus')
    if processing is None:
        unknown('processing', 'YouTube did not return processing status')
    else:
        check('processing', processing == 'succeeded', str(processing))
    check('privacy', status.get('privacyStatus') == 'private', str(status.get('privacyStatus')))
    try:
        check('publish_at', _utc(status['publishAt']) == _utc(expected['status']['publishAt']))
    except (KeyError, ValueError, TypeError):
        unknown('publish_at', 'Missing or invalid scheduled timestamp')
    audience = status.get('selfDeclaredMadeForKids', status.get('madeForKids'))
    if audience is None:
        unknown('audience', 'YouTube did not return an audience setting')
    else:
        check('audience', audience is expected['status'].get('selfDeclaredMadeForKids', False), str(audience))
    expected_snippet = expected['snippet']
    experiment = entry.get('youtube_ab_test')
    variants = experiment.get('variants') if isinstance(experiment, dict) else None
    if experiment is not None and (not isinstance(variants, list) or not 2 <= len(variants) <= 3 or
            any(not isinstance(v, dict) or not isinstance(v.get('title'), str) or not v['title'].strip()
                or not isinstance(v.get('cover'), str) or not Path(v['cover']).is_absolute() for v in variants)):
        raise ValueError('Invalid title and thumbnail experiment plan')
    if variants:
        check('title', any(_text(snippet.get('title')) == _text(v['title']) for v in variants),
              'API title is one sample, not proof of the Studio experiment configuration')
    else:
        check('title', _text(snippet.get('title')) == _text(expected_snippet['title']))
    check('description', _text(snippet.get('description')) == _text(expected_snippet['description']))
    check('tags', set(snippet.get('tags', [])) == set(expected_snippet.get('tags', [])))
    for key in ('categoryId', 'defaultLanguage', 'defaultAudioLanguage'):
        if key in expected_snippet:
            check(key, snippet.get(key) == expected_snippet[key])
    caption = entry.get('caption')
    if caption and not deep:
        check('captions_present', video.get('contentDetails', {}).get('caption') == 'true')
    elif caption:
        try:
            data = Path(caption['path']).read_bytes()
            if hashlib.sha256(data).hexdigest() != caption['sha256']:
                raise ValueError('Local caption changed after planning')
            tracks = api.captions().list(part='snippet', videoId=video_id).execute().get('items', [])
            tracks = [t for t in tracks if t.get('snippet', {}).get('language', '').lower() == caption['language'].lower() and not t.get('snippet', {}).get('isDraft', False) and t.get('snippet', {}).get('trackKind') == 'standard']
            if len(tracks) != 1:
                raise ValueError(f'Expected one published manual caption track, found {len(tracks)}')
            check('caption_processing', tracks[0]['snippet'].get('status') == 'serving')
            remote = api.captions().download(id=tracks[0]['id'], tfmt='srt').execute()
            if not isinstance(remote, bytes):
                raise ValueError('Caption download did not return bytes')
            check('captions', _srt(data) == _srt(remote))
        except Exception as exc:
            check_quota(exc)
            unknown('captions', 'Caption lookup, download or validation failed')
    if entry.get('cover'):
        images = snippet.get('thumbnails', {})
        url = next((images[key]['url'] for key in ('maxres','standard','medium','high','default')
                    if images.get(key, {}).get('url')), None)
        if not thumbnail_reader or not url:
            unknown('cover', 'Thumbnail reader or thumbnail URL unavailable')
        elif not _allowed_thumbnail(url):
            unknown('cover', 'Thumbnail URL is not an approved YouTube image host')
        else:
            try:
                from PIL import Image
                with Image.open(BytesIO(thumbnail_reader(url))) as image:
                    remote = image.convert('RGB')
                if variants:
                    candidates = [v for v in variants if _text(v['title']) == _text(snippet.get('title'))]
                    differences = [_image_difference(v['cover'], remote) for v in candidates]
                    check('cover', bool(differences) and min(differences) <= 10,
                          'API sample must match the thumbnail paired with its returned title; threshold=10')
                else:
                    difference = _image_difference(entry['cover'], remote)
                    check('cover', difference <= 10, f'average channel absolute difference={difference:.2f}; threshold=10')
            except Exception:
                unknown('cover', 'Thumbnail retrieval or image comparison failed')
    if variants:
        unknown('ab_test_configuration', 'The API sample cannot confirm that all variants are saved or that the Studio test will start')
    return {'ok': all(f['status'] == 'pass' for f in findings), 'video_id': video_id, 'findings': findings}

def read_thumbnail(url):
    from urllib.request import build_opener, HTTPRedirectHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    if not _allowed_thumbnail(url):
        raise ValueError('Unexpected thumbnail host')
    with build_opener(NoRedirect()).open(url, timeout=15) as response:
        return response.read(8 * 1024 * 1024)


def audit(api, channel_id, manifest, reader=read_thumbnail, *, deep=False):
    from youtube_batch import build_batch, playlist_difference
    from youtube_uploader import plan
    workflow = manifest['youtube_workflow']
    rows = manifest['destinations']
    if build_batch(rows, workflow['playlist']) != workflow:
        raise ValueError('Local release assets or schedule changed. Rebuild before verification.')
    ids = [job['video_id'] for job in workflow['jobs_in_playlist_order']]
    if not all(ids):
        raise ValueError('Record every existing Studio ID before checking a scheduled batch')
    results = []
    for row in rows:
        entry = plan(row)
        if row.get('youtube_ab_test') is not None:
            entry['youtube_ab_test'] = row['youtube_ab_test']
        results.append(verify(api, channel_id, row['youtube_video_id'], entry, thumbnail_reader=reader, deep=deep))
    playlist = workflow['playlist']
    playlist_id = playlist.get('id')
    if not playlist_id:
        raise ValueError('No existing playlist ID. Create or identify the playlist in Studio first.')
    item, = api.playlists().list(part='snippet', id=playlist_id).execute()['items']
    if item['snippet']['channelId'] != channel_id or item['snippet']['title'] != playlist['title']:
        raise ValueError('Unexpected playlist owner or title')
    members = []
    token = None
    while True:
        page = api.playlistItems().list(part='contentDetails', playlistId=playlist_id,
                                        pageToken=token, maxResults=50).execute()
        members.extend(x['contentDetails']['videoId'] for x in page['items'])
        token = page.get('nextPageToken')
        if not token:
            break
    missing = playlist_difference(members, ids)
    return {'ok': not missing and all(r['ok'] for r in results), 'videos': results,
            'playlist_id': playlist_id, 'playlist_missing': missing}


if __name__ == '__main__':
    import argparse
    import json
    from youtube_adapter import authorized_client
    parser = argparse.ArgumentParser(description='Read-only scheduled YouTube batch verification')
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--deep-captions', action='store_true', help='Download and compare all English captions. Uses additional YouTube quota.')
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
        result = audit(*authorized_client(True), data, deep=args.deep_captions)
    except Exception as exc:
        if 'quotaExceeded' in str(exc) or 'dailyLimitExceeded' in str(exc):
            parser.exit(1, 'YouTube daily quota exhausted. Audit stopped. Retry after reset.\n')
        parser.exit(1, f'YouTube audit incomplete ({type(exc).__name__}). Check authorization and manifest.\n')
    print('Caption check:', 'English text and timestamps' if args.deep_captions else 'presence only')
    for video in result['videos']:
        issues = [f['check'] for f in video['findings'] if f['status'] != 'pass']
        print(video['video_id'], ', '.join(issues) or 'verified')
    print('Missing playlist items:', len(result['playlist_missing']))
    raise SystemExit(0 if result['ok'] else 1)
