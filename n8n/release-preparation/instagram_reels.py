"""Instagram Login Reel preparation and explicitly gated URL-based adapter.

Meta documents local resumable video uploads for Facebook Login for Business,
not Instagram Login. Instagram Login requires Meta-accessible media URLs. This
module does not host media or obtain credentials.
"""
from datetime import datetime, timedelta, timezone
import ipaddress
import json as jsonlib
from pathlib import Path
import re
from urllib.parse import urlparse
import urllib.error
import urllib.request

REQUIRED_PERMISSIONS = frozenset({'instagram_business_basic', 'instagram_business_content_publish'})
EXPECTED_ACCOUNT = 'donut_dispatch'
UNIFIED_PERMISSIONS = frozenset({'instagram_basic', 'instagram_content_publish'})


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class InstagramHTTPSClient:
    """Bearer-authenticated Meta client; token supplied by caller and never logged."""
    host = 'graph.instagram.com'

    def __init__(self, token, *, version='v27.0', opener=None):
        if not isinstance(token, str) or not token or '\n' in token or '\r' in token:
            raise ValueError('A valid token is required')
        if not re.fullmatch(r'v\d+\.\d+', version):
            raise ValueError('Invalid API version')
        self._token = token
        self.version = version
        self._opener = opener or urllib.request.build_opener(NoRedirect())

    def request(self, method, url, json=None):
        parsed = urlparse(url)
        if (parsed.scheme != 'https' or parsed.hostname != self.host or parsed.port not in (None, 443)
                or parsed.username or parsed.password or parsed.fragment or method not in ('GET', 'POST')):
            raise ValueError('Only HTTPS Instagram Graph API requests are permitted')
        body = jsonlib.dumps(json).encode('utf-8') if json is not None else None
        headers = {'Authorization': 'Bearer ' + self._token, 'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=30) as response:
                result = jsonlib.loads(response.read().decode('utf-8'))
            if not isinstance(result, dict) or 'error' in result:
                raise RuntimeError('Instagram API returned an error')
            return result
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f'Instagram API request failed (HTTP {exc.code})') from None
        except (urllib.error.URLError, OSError, ValueError, UnicodeError):
            raise RuntimeError('Instagram API request failed') from None

    def get_profile(self, _account_id):
        profile = self.request('GET', f'https://graph.instagram.com/{self.version}/me?fields=user_id,username')
        return {'id': profile.get('user_id'), 'username': profile.get('username', '')}


class UnifiedHTTPSClient(InstagramHTTPSClient):
    """Unified Login system-user bearer token; explicit professional account ID."""
    host = 'graph.facebook.com'

    def get_profile(self, account_id):
        if not re.fullmatch(r'\d+', str(account_id)):
            raise ValueError('Invalid professional account ID')
        return self.request('GET', f'https://{self.host}/{self.version}/{account_id}?fields=id,username')

    def get_permissions(self):
        data = self.request('GET', f'https://{self.host}/{self.version}/me/permissions')
        rows = data.get('data')
        paging = data.get('paging', {})
        if not isinstance(rows, list) or not isinstance(paging, dict) or paging.get('next'):
            raise ValueError('Permission evidence incomplete or unavailable')
        return {row.get('permission') for row in rows if isinstance(row, dict) and row.get('status') == 'granted'}


def prepare(row):
    if row.get('destination') != 'instagram_reels':
        raise ValueError('Expected an Instagram Reels manifest entry')
    if row.get('issues'):
        raise ValueError('Manifest entry has unresolved review issues')
    video = Path(row['video']['path'])
    if not video.is_absolute() or not video.is_file() or video.stat().st_size <= 0:
        raise ValueError('Video must be a nonempty absolute local file')
    title = row.get('title')
    description = row.get('description')
    hashtags = row.get('hashtags', [])
    if not isinstance(title, str) or not title.strip() or not isinstance(description, str) or not description.strip():
        raise ValueError('Title and description are required')
    if not isinstance(hashtags, list) or any(not isinstance(x, str) or not x.strip() for x in hashtags):
        raise ValueError('hashtags must be a list of nonempty strings')
    caption = title + '\n\n' + description
    missing = [tag for tag in hashtags if tag not in caption.split()]
    if missing:
        caption += '\n\n' + ' '.join(missing)
    if len(caption) > 2200:
        raise ValueError('Caption exceeds 2,200 characters')
    scheduled = datetime.fromisoformat(row['scheduled_at'].replace('Z', '+00:00'))
    if scheduled.utcoffset() is None:
        raise ValueError('Schedule must include a UTC offset')
    match = re.fullmatch(r'(\d+):([0-5]\d)\.(\d{2})', str(row.get('cover_time', '')))
    if not match:
        raise ValueError('cover_time must use mm:ss.xx')
    minutes, seconds, centiseconds = map(int, match.groups())
    offset_ms = (minutes * 60 + seconds) * 1000 + centiseconds * 10
    duration = row['video'].get('duration_seconds')
    if duration is not None and not 0 <= offset_ms < duration * 1000:
        raise ValueError('Instagram cover time falls outside the video')
    return {'enabled': False, 'destination': 'instagram_reels', 'account': EXPECTED_ACCOUNT,
            'video_path': str(video), 'caption': caption, 'thumb_offset_ms': offset_ms,
            'cover_frame': row.get('cover_frame'), 'scheduled_at': scheduled.isoformat(),
            'schedule_mode': 'manual', 'status': 'local_only',
            'limitation': 'Instagram Login local resumable upload is not documented; no upload or publishing is enabled'}


def verify_account(api, account_id, granted_permissions):
    """Read identity through a caller-supplied interface; no default transport."""
    if not REQUIRED_PERMISSIONS.issubset(set(granted_permissions)):
        raise ValueError('Missing required Instagram Login permissions')
    profile = api.get_profile(account_id)
    if str(profile.get('id')) != str(account_id) or profile.get('username', '').casefold() != EXPECTED_ACCOUNT:
        raise ValueError('Instagram account does not match the expected account')
    return {'id': str(profile['id']), 'username': profile['username']}


def media_url(value):
    if not isinstance(value, str):
        raise ValueError('An explicit HTTPS video URL is required')
    url = urlparse(value)
    if url.scheme != 'https' or not url.hostname or url.username or url.password or url.port not in (None, 443):
        raise ValueError('Video URL must be HTTPS without credentials or a nonstandard port')
    if url.hostname.lower() == 'localhost' or url.hostname.lower().endswith('.localhost'):
        raise ValueError('Video URL must be publicly reachable by Meta')
    try:
        address = ipaddress.ip_address(url.hostname)
    except ValueError:
        address = None
    if address and not address.is_global:
        raise ValueError('Video URL must be publicly reachable by Meta')
    return value


class InstagramLoginAdapter:
    """Caller supplies an authenticated client and explicitly enables writes.

    Client contract: get_profile(id) and request(method, absolute_url, json=...)
    return decoded JSON or raise on failure. It must attach a valid Instagram
    User token without exposing it in URLs or logs. InstagramHTTPSClient implements this interface.
    The caller must persist and reconcile container IDs across process restarts.
    """
    def __init__(self, client, account_id, granted_permissions, *, enabled=False, version='v27.0', now=None):
        if not re.fullmatch(r'v\d+\.\d+', version) or not re.fullmatch(r'\d+', str(account_id)):
            raise ValueError('Invalid API version or account ID')
        self.client, self.account_id = client, str(account_id)
        self.permissions, self.enabled = set(granted_permissions), enabled is True
        self.base = 'https://graph.instagram.com/' + version
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.state = 'new'
        self.container_id = None
        self.scheduled_at = None

    def verify(self):
        return verify_account(self.client, self.account_id, self.permissions)

    def create(self, row, public_video_url):
        if not self.enabled:
            raise RuntimeError('Instagram writes are disabled')
        if self.state != 'new':
            raise RuntimeError('Container creation already attempted; reconcile before retry')
        item = prepare(row)
        url = media_url(public_video_url)
        self.verify()
        self.scheduled_at = datetime.fromisoformat(item['scheduled_at'])
        if self.scheduled_at <= self.now():
            raise ValueError('Scheduled time has passed; choose a new time')
        if self.scheduled_at - self.now() > timedelta(hours=23):
            raise ValueError('Wait until within 23 hours of release before creating a Reel container')
        body = {'media_type': 'REELS', 'video_url': url, 'caption': item['caption'],
                'thumb_offset': item['thumb_offset_ms']}
        self.state = 'creation_uncertain'
        result = self.client.request('POST', f'{self.base}/{self.account_id}/media', json=body)
        container_id = str(result.get('id', ''))
        if not re.fullmatch(r'\d+', container_id):
            raise RuntimeError('Container ID missing; reconcile before retry')
        self.container_id = container_id
        self.state = 'created'
        return {'container_id': container_id, 'status': 'created', 'scheduled_at': item['scheduled_at']}

    def status(self):
        if self.state not in ('created', 'ready'):
            raise RuntimeError('No active container available')
        self.verify()
        result = self.client.request('GET', f'{self.base}/{self.container_id}?fields=status_code')
        status = result.get('status_code')
        if status == 'FINISHED':
            self.state = 'ready'
        elif status in ('ERROR', 'EXPIRED', 'PUBLISHED'):
            self.state = 'terminal'
        return {'container_id': self.container_id, 'status': status}

    def publish(self, *, confirm=False):
        if not self.enabled or confirm is not True:
            raise RuntimeError('Publishing requires enabled writes and explicit confirmation')
        if self.state != 'ready':
            raise RuntimeError('Container has not been confirmed ready')
        now = self.now()
        if now < self.scheduled_at or now > self.scheduled_at + timedelta(minutes=5):
            raise ValueError('Publication must be explicitly confirmed within five minutes after the scheduled time')
        self.verify()
        self.state = 'publish_uncertain'
        result = self.client.request('POST', f'{self.base}/{self.account_id}/media_publish', json={'creation_id': self.container_id})
        media_id = str(result.get('id', ''))
        if not re.fullmatch(r'\d+', media_id):
            raise RuntimeError('Publish result uncertain; reconcile before retry')
        self.state = 'published'
        return {'media_id': media_id, 'status': 'published'}


class UnifiedLoginAdapter(InstagramLoginAdapter):
    """Unified Login adapter; verifies server-reported permissions each time."""
    def __init__(self, client, account_id, *, enabled=False, version='v27.0', now=None):
        super().__init__(client, account_id, UNIFIED_PERMISSIONS, enabled=enabled, version=version, now=now)
        self.base = 'https://graph.facebook.com/' + version

    def verify(self):
        granted = self.client.get_permissions()
        if not UNIFIED_PERMISSIONS.issubset(granted):
            raise ValueError('Required Unified Login permissions are not confirmed granted')
        profile = self.client.get_profile(self.account_id)
        if str(profile.get('id')) != self.account_id or str(profile.get('username', '')).casefold() != EXPECTED_ACCOUNT:
            raise ValueError('Instagram professional account does not match expected account')
        return {'id': self.account_id, 'username': profile['username']}
