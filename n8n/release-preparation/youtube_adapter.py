"""YouTube SDK adapter. No command-line submission or automatic execution."""
import importlib.util
import json
from datetime import datetime, timezone
from urllib.parse import urlencode
import youtube_captions
from pathlib import Path
from time import sleep
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from youtube_uploader import plan, CHUNK_SIZE, content_key


def transfer(api, entry, *, pause=sleep, record=lambda video_id: None, record_track=lambda track: None):
    media = MediaFileUpload(entry['path'], mimetype='video/mp4', chunksize=CHUNK_SIZE, resumable=True)
    try:
        request = api.videos().insert(part='snippet,status', body=entry['metadata'], media_body=media)
        result = None
        retries = 0
        while result is None:
            try:
                _, result = request.next_chunk()
            except HttpError as error:
                if not request.resumable_uri or error.resp.status not in (429, 500, 502, 503, 504) or retries >= 4:
                    raise
                pause(2 ** retries)
                retries += 1
        video_id = result['id']
        record(video_id)
    finally:
        media.stream().close()
    if entry['cover']:
        cover = MediaFileUpload(entry['cover'], mimetype='image/jpeg')
        try:
            api.thumbnails().set(videoId=video_id, media_body=cover).execute()
        finally:
            cover.stream().close()
    if entry.get('caption'):
        record_track(youtube_captions.insert(api, video_id, entry['caption']))
    return video_id, retries


def authorized_client(manage):
    spec = importlib.util.spec_from_file_location('youtube_auth', Path(__file__).with_name('youtube-readonly.py'))
    auth = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(auth)
    channel = auth.check_upload()['channel']
    if channel['title'] != 'Donut Dispatch':
        raise ValueError('Unexpected YouTube channel')
    tokens = auth.load('upload-tokens.dpapi')
    if manage:
        auth.require_scopes(tokens, [auth.MANAGE_SCOPE])
    if tokens['channel_id'] != channel['id']:
        raise ValueError('Channel changed during authorization')
    client = auth.load('client.dpapi')
    credentials = Credentials(tokens['access_token'], refresh_token=tokens['refresh_token'],
                              token_uri=auth.TOKEN, **client)
    api = build('youtube', 'v3', credentials=credentials, static_discovery=True)
    return api, channel['id']


def submit(row, ledger, *, execute=False):
    entry = plan(row)
    if execute is not True:
        return entry
    if 'youtube_video_id' in row:
        raise ValueError('Existing Studio upload. Verify the saved video ID instead of inserting.')
    api, channel_id = authorized_client(bool(entry['caption'] or entry['pin_comment']))
    directory = Path(ledger)
    directory.mkdir(parents=True, exist_ok=True)
    receipt = directory / content_key(entry['path'], channel_id)
    if receipt.exists():
        raise FileExistsError('Existing receipt. Check Studio before retrying.')
    if row.get('video_sha256'):
        from youtube_batch import digest
        if digest(entry['path']) != row['video_sha256']:
            raise ValueError('Video changed since preparation')
    reject_studio_duplicate(api, channel_id, entry)
    if plan(row) != entry:
        raise ValueError('Release package changed during preflight')
    with receipt.open('x', encoding='utf-8') as stream:
        stream.write('pending - reconcile with Studio before retrying\n')
    result = transfer(api, entry, record=lambda video_id: receipt.write_text(video_id, encoding='utf-8'),
                      record_track=lambda track: receipt.with_suffix('.caption').write_text(track, encoding='utf-8'))
    if entry['pin_comment']:
        queue_comment(receipt, channel_id, entry)
    return result


def reject_studio_duplicate(api, channel_id, entry):
    """Do not repeat a Studio transfer after a timeout, even with an empty local ledger."""
    channel, = api.channels().list(part='contentDetails', mine=True).execute()['items']
    if channel['id'] != channel_id:
        raise ValueError('Channel changed during preflight')
    uploads = channel['contentDetails']['relatedPlaylists']['uploads']
    token = None
    while True:
        page = api.playlistItems().list(playlistId=uploads, part='contentDetails',
                                        maxResults=50, pageToken=token).execute()
        ids = [i['contentDetails']['videoId'] for i in page['items']]
        if ids:
            items = api.videos().list(part='fileDetails,snippet', id=','.join(ids)).execute()['items']
            if {v['id'] for v in items} != set(ids):
                raise ValueError('Incomplete Studio inventory. Reconcile before retrying.')
            for item in items:
                file = item.get('fileDetails', {})
                if not file.get('fileName') or not str(file.get('fileSize', '')).isdigit() or int(file['fileSize']) <= 0:
                    raise ValueError('Incomplete Studio file details. Reconcile before retrying.')
                if (item['snippet']['title'] == entry['metadata']['snippet']['title']
                        or (file.get('fileName') == Path(entry['path']).name
                            and str(file['fileSize']) == str(entry['size']))):
                    raise FileExistsError('Possible Studio duplicate. Verify the existing upload first.')
        token = page.get('nextPageToken')
        if not token:
            return


def queue_comment(receipt, channel_id, entry):
    job = {'channel': channel_id, 'video': receipt.read_text(encoding='utf-8'),
           'after': entry['scheduled_at'], 'text': entry['pin_comment']}
    with receipt.with_suffix('.comment.json').open('x', encoding='utf-8') as stream:
        json.dump(job, stream, ensure_ascii=False)


def post_when_public(receipt, *, execute=False, now=None):
    """Separate post-release action. A pending receipt blocks uncertain retries."""
    receipt = Path(receipt)
    job = json.loads(receipt.with_suffix('.comment.json').read_text(encoding='utf-8'))
    video = job['video']
    if video != receipt.read_text(encoding='utf-8') or not job['text'].strip():
        raise ValueError('Invalid video receipt or comment')
    if execute is not True:
        return {'state': 'preview', **job}
    if (now or datetime.now(timezone.utc)) < datetime.fromisoformat(job['after']):
        return {'state': 'waiting_for_release'}
    marker = receipt.with_suffix('.posted.json')
    if marker.exists():
        return json.loads(marker.read_text(encoding='utf-8'))
    api, channel = authorized_client(True)
    if channel != job['channel']:
        raise ValueError('Comment channel mismatch')
    items = api.videos().list(part='snippet,status', id=video).execute()['items']
    if len(items) != 1 or items[0]['id'] != video or items[0]['snippet']['channelId'] != channel:
        raise ValueError('Cannot verify video ownership')
    status = items[0]['status']
    if status.get('privacyStatus') != 'public' or status.get('uploadStatus') != 'processed':
        return {'state': 'waiting_for_public_video'}
    if status.get('madeForKids'):
        raise ValueError('Comments unavailable on this video')
    with marker.open('x', encoding='utf-8') as stream:
        json.dump({'state': 'check_studio_before_retry'}, stream)
    body = {'snippet': {'channelId': channel, 'videoId': video,
                        'topLevelComment': {'snippet': {'textOriginal': job['text']}}}}
    thread = api.commentThreads().insert(part='snippet', body=body).execute()
    comment_id = thread['snippet']['topLevelComment']['id']
    result = {'state': 'manual_pin_required', 'comment_id': comment_id,
              'url': 'https://www.youtube.com/watch?' + urlencode({'v': video, 'lc': comment_id})}
    marker.write_text(json.dumps(result), encoding='utf-8')
    return result
