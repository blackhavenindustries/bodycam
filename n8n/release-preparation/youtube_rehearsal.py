"""Run Google's official resumable client entirely against an in-memory test server."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from unittest.mock import patch

from googleapiclient.discovery import build
from youtube_adapter import transfer, queue_comment, post_when_public
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta
from email.parser import BytesParser
from email.policy import default
from httplib2 import Response
from youtube_uploader import plan, youtube_rows


class SimulatedGoogle:
    def __init__(self, entry):
        self.entry = entry
        self.received = 0
        self.chunks = 0
        self.resumed = False
        self.digest = hashlib.sha256()
        self.thumbnail = False
        self.started = False
        self.caption = self.public = False
        self.comments = []

    def request(self, uri, method, body=None, headers=None, **kwargs):
        if method == 'GET' and '/channels?' in uri:
            return Response({'status':'200'}), b'{"items":[{"id":"123","contentDetails":{"relatedPlaylists":{"uploads":"fixture"}}}]}'
        if method == 'GET' and '/playlistItems?' in uri:
            return Response({'status':'200'}), b'{"items":[]}'
        if method == 'POST' and '/captions?' in uri:
            assert self.received == self.entry['size'] and not self.caption
            content_type = next(v for k,v in headers.items() if k.lower() == 'content-type')
            message = BytesParser(policy=default).parsebytes(
                ('Content-Type: ' + content_type + '\r\n\r\n').encode() + body)
            metadata, media = message.iter_parts()
            assert json.loads(metadata.get_payload(decode=True))['snippet'] == {
                'videoId': 'offline-fixture', 'language': 'en', 'name': 'English', 'isDraft': False}
            assert media.get_payload(decode=True) == Path(self.entry['caption']['path']).read_bytes()
            self.caption = True
            return Response({'status': '200'}), b'{"id":"offline-caption"}'
        if method == 'GET' and '/videos?' in uri:
            assert 'id=offline-fixture' in uri
            item = {'id':'offline-fixture','snippet':{'channelId':'fixture-channel'},
                    'status':{'privacyStatus':'public' if self.public else 'private','uploadStatus':'processed'}}
            return Response({'status':'200'}), json.dumps({'items':[item]}).encode()
        if method == 'POST' and '/commentThreads?' in uri:
            snippet = json.loads(body)['snippet']
            assert self.public and not self.comments and snippet['videoId'] == 'offline-fixture'
            assert snippet['channelId'] == 'fixture-channel'
            assert snippet['topLevelComment']['snippet']['textOriginal'] == self.entry['pin_comment']
            self.comments.append(snippet)
            return Response({'status':'200'}), b'{"snippet":{"topLevelComment":{"id":"fixture-comment"}}}'
        if method == 'POST' and '/videos?' in uri:
            assert not self.started and json.loads(body) == self.entry['metadata']
            self.started = True
            return Response({'status': '200', 'location': 'https://offline.invalid/session'}), b''
        if method == 'POST' and '/thumbnails/set?' in uri:
            assert self.received == self.entry['size'] and self.entry['cover']
            assert body == Path(self.entry['cover']).read_bytes()
            self.thumbnail = True
            return Response({'status': '200'}), b'{"items":[{}]}'
        assert self.started and uri == 'https://offline.invalid/session' and method == 'PUT'
        size = self.entry['size']
        content_range = headers['Content-Range']
        if content_range == f'bytes */{size}':
            self.resumed = True
        else:
            start, end, total = map(int, re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', content_range).groups())
            assert total == size and start == self.received and end < size
            payload = body.read(end - start + 1)
            assert len(payload) == end - start + 1
            if not self.received:
                # Simulate a dropped response after the server committed part of the first chunk.
                payload = payload[:min(262144, len(payload)//2)]
                self.digest.update(payload)
                self.received += len(payload)
                return Response({'status': '503'}), b'{}'
            self.digest.update(payload)
            self.received += len(payload)
            self.chunks += 1
        if self.received == size:
            return Response({'status': '200'}), b'{"id":"offline-fixture"}'
        return Response({'status': '308','range': f'bytes=0-{self.received-1}'}), b''


def rehearse(row):
    entry = plan(row)
    server = SimulatedGoogle(entry)
    api = build('youtube', 'v3', http=server, static_discovery=True)
    video_id, retries = transfer(api, entry, pause=lambda seconds: None)
    assert video_id == 'offline-fixture' and retries == 1 and server.resumed
    with open(entry['path'], 'rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').digest() == server.digest.digest()
    assert server.thumbnail == bool(entry['cover'])
    assert server.caption == bool(entry['caption'])
    if entry['pin_comment']:
        with TemporaryDirectory() as tmp, patch('youtube_adapter.authorized_client', return_value=(api,'fixture-channel')):
            receipt = Path(tmp) / 'receipt'
            receipt.write_text(video_id, encoding='utf-8')
            queue_comment(receipt, 'fixture-channel', entry)
            release = datetime.fromisoformat(entry['scheduled_at'])
            assert post_when_public(receipt, execute=True, now=release-timedelta(seconds=1))['state'] == 'waiting_for_release'
            assert post_when_public(receipt, execute=True, now=release)['state'] == 'waiting_for_public_video'
            server.public = True
            result = post_when_public(receipt, execute=True, now=release)
            assert result['state'] == 'manual_pin_required' and result['url'].endswith('&lc=fixture-comment')
            assert post_when_public(receipt, execute=True, now=release) == result and len(server.comments) == 1
    return {'file': Path(entry['path']).name, 'bytes': server.received, 'resumed': server.resumed,
            'thumbnail': server.thumbnail, 'time': entry['scheduled_at'],
            'caption_cues': (entry['caption'] or {}).get('cues'), 'simulated_comments': len(server.comments)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifests', type=Path, nargs='+')
    args = parser.parse_args()
    with patch('socket.socket.connect', side_effect=RuntimeError('Offline test forbids networking')):
        for path in args.manifests:
            for row in youtube_rows(json.loads(path.read_text(encoding='utf-8-sig'))):
                print(json.dumps(rehearse(row)))
