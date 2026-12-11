import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from io import BytesIO
from pathlib import Path
import urllib.error

import instagram_reels as reels


class FakeAPI:
    def __init__(self, username):
        self.username = username
        self.calls = []

    def get_profile(self, account_id):
        return {'id': account_id, 'username': self.username}

    def request(self, method, url, json=None):
        self.calls.append((method, url, json))
        if url.endswith('/media'):
            return {'id': '456'}
        if 'status_code' in url:
            return {'status_code': 'FINISHED'}
        if url.endswith('/media_publish'):
            return {'id': '789'}
        raise AssertionError('Unexpected request')


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return BytesIO(self.response)


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        video = Path(self.tmp.name) / 'clip.mp4'
        video.write_bytes(b'test')
        self.row = {'destination': 'instagram_reels', 'video': {'path': str(video)},
                    'title': 'Title', 'description': 'Description #Existing',
                    'hashtags': ['#Existing', '#Extra'], 'cover_frame': 78,
                    'cover_time': '00:02.60', 'scheduled_at': '2026-12-11T19:00:00-06:00'}

    def tearDown(self):
        self.tmp.cleanup()

    def test_metadata_and_offset(self):
        result = reels.prepare(self.row)
        self.assertEqual(result['thumb_offset_ms'], 2600)
        self.assertEqual(result['cover_frame'], 78)
        self.assertEqual(result['caption'], 'Title\n\nDescription #Existing\n\n#Extra')
        self.assertEqual(result['scheduled_at'], self.row['scheduled_at'])
        self.assertFalse(result['enabled'])

    def test_cover_must_be_before_end(self):
        self.row['video']['duration_seconds'] = 2.6
        with self.assertRaisesRegex(ValueError, 'outside'):
            reels.prepare(self.row)
        self.row['video']['duration_seconds'] = 2.61
        self.assertEqual(reels.prepare(self.row)['thumb_offset_ms'], 2600)

    def test_wrong_account_and_missing_scope(self):
        self.assertEqual(reels.verify_account(FakeAPI('donut_dispatch'), '123', reels.REQUIRED_PERMISSIONS)['id'], '123')
        with self.assertRaises(ValueError):
            reels.verify_account(FakeAPI('other'), '123', reels.REQUIRED_PERMISSIONS)
        with self.assertRaises(ValueError):
            reels.verify_account(FakeAPI('donut_dispatch'), '123', {'instagram_business_basic'})

    def test_no_publish_or_upload(self):
        client = FakeAPI('donut_dispatch')
        adapter = reels.InstagramLoginAdapter(client, '123', reels.REQUIRED_PERMISSIONS)
        with self.assertRaises(RuntimeError): adapter.create(self.row, 'https://media.example/clip.mp4')
        with self.assertRaises(RuntimeError): adapter.publish(confirm=True)
        self.assertEqual(client.calls, [])

    def test_mocked_create_status_and_explicit_publish(self):
        start = datetime(2026, 12, 11, 19, 0, tzinfo=timezone(timedelta(hours=-6)))
        clock = [start - timedelta(minutes=1)]
        client = FakeAPI('donut_dispatch')
        adapter = reels.InstagramLoginAdapter(client, '123', reels.REQUIRED_PERMISSIONS, enabled=True, now=lambda: clock[0])
        self.assertEqual(adapter.create(self.row, 'https://media.example/clip.mp4')['container_id'], '456')
        self.assertEqual(client.calls[0][2]['thumb_offset'], 2600)
        self.assertEqual(adapter.status()['status'], 'FINISHED')
        with self.assertRaises(ValueError): adapter.publish(confirm=True)
        clock[0] = start
        with self.assertRaises(RuntimeError): adapter.publish()
        self.assertEqual(adapter.publish(confirm=True)['media_id'], '789')
        with self.assertRaises(RuntimeError): adapter.publish(confirm=True)

    def test_invalid_url_and_account_fail_before_write(self):
        client = FakeAPI('wrong')
        adapter = reels.InstagramLoginAdapter(client, '123', reels.REQUIRED_PERMISSIONS, enabled=True,
            now=lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
        with self.assertRaises(ValueError): adapter.create(self.row, 'http://example.com/clip.mp4')
        with self.assertRaises(ValueError): adapter.create(self.row, 'https://127.0.0.1/clip.mp4')
        with self.assertRaises(ValueError): adapter.create(self.row, 'https://media.example/clip.mp4')
        self.assertEqual(client.calls, [])

    def test_https_client_uses_me_user_id_and_bearer(self):
        opener = FakeOpener(b'{"id":"app-scoped", "user_id":"123", "username":"donut_dispatch"}')
        client = reels.InstagramHTTPSClient('secret-token', opener=opener)
        self.assertEqual(client.get_profile('123')['id'], '123')
        request = opener.requests[0]
        self.assertEqual(request.full_url, 'https://graph.instagram.com/v27.0/me?fields=user_id,username')
        self.assertEqual(request.get_header('Authorization'), 'Bearer secret-token')
        self.assertNotIn('secret-token', request.full_url)
        with self.assertRaises(ValueError): client.request('GET', 'https://evil.example/me')

    def test_https_client_sanitizes_http_errors_and_rejects_redirects(self):
        error = urllib.error.HTTPError('https://graph.instagram.com/?secret-token', 302, 'secret-token', {}, None)
        client = reels.InstagramHTTPSClient('secret-token', opener=FakeOpener(error))
        with self.assertRaises(RuntimeError) as caught:
            client.get_profile('123')
        self.assertNotIn('secret-token', str(caught.exception))
        self.assertIn('302', str(caught.exception))
        self.assertIsNone(reels.NoRedirect().redirect_request(None, None, 302, None, None, None))

    def test_unified_host_permissions_and_identity(self):
        opener = FakeOpener(b'{"id":"123","username":"donut_dispatch"}')
        client = reels.UnifiedHTTPSClient('fake-token', opener=opener)
        self.assertEqual(client.get_profile('123')['id'], '123')
        self.assertEqual(opener.requests[0].full_url, 'https://graph.facebook.com/v27.0/123?fields=id,username')
        with self.assertRaises(ValueError): client.request('GET', 'https://graph.instagram.com/v27.0/me')
        opener.response = b'{"data":[{"permission":"instagram_basic","status":"granted"},{"permission":"instagram_content_publish","status":"granted"}]}'
        self.assertEqual(client.get_permissions(), reels.UNIFIED_PERMISSIONS)
        self.assertEqual(opener.requests[-1].full_url, 'https://graph.facebook.com/v27.0/me/permissions')
        opener.response = b'{"data":[{"permission":"instagram_basic","status":"granted"}],"paging":{"cursors":{"after":"cursor"}}}'
        self.assertEqual(client.get_permissions(), {'instagram_basic'})
        opener.response = b'{"data":[],"paging":{"next":"other"}}'
        with self.assertRaises(ValueError): client.get_permissions()

    def test_unified_adapter_fails_closed(self):
        class UnifiedFake(FakeAPI):
            def get_permissions(self): return self.permissions
        fake = UnifiedFake('donut_dispatch')
        fake.permissions = set(reels.UNIFIED_PERMISSIONS)
        adapter = reels.UnifiedLoginAdapter(fake, '123')
        self.assertEqual(adapter.verify()['id'], '123')
        self.assertFalse(adapter.enabled)
        fake.permissions = {'instagram_basic'}
        with self.assertRaises(ValueError): adapter.verify()
        fake.permissions = set(reels.UNIFIED_PERMISSIONS)
        fake.username = 'someone_else'
        with self.assertRaises(ValueError): adapter.verify()

    def test_bad_time_and_missing_video(self):
        with self.assertRaises(ValueError): reels.prepare({**self.row, 'cover_time': '2.60'})
        with self.assertRaises(ValueError): reels.prepare({**self.row, 'scheduled_at': '2026-12-11T19:00:00'})
        with self.assertRaises(ValueError): reels.prepare({**self.row, 'video': {'path': 'missing.mp4'}})


if __name__ == '__main__':
    unittest.main()
