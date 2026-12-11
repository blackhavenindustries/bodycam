"""Read the signed-in YouTube channel using desktop OAuth and Windows DPAPI."""
import argparse
import base64
import ctypes
from ctypes import wintypes
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SCOPE = 'https://www.googleapis.com/auth/youtube.readonly'
UPLOAD_SCOPE = 'https://www.googleapis.com/auth/youtube.upload'
AUTH = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN = 'https://oauth2.googleapis.com/token'
CHANNELS = 'https://www.googleapis.com/youtube/v3/channels'
STORE = Path(os.environ.get('LOCALAPPDATA', '')) / 'BodycamStudio' / 'youtube-readonly'


class Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


def dpapi(data, encrypt):
    if sys.platform != 'win32':
        raise RuntimeError('Windows DPAPI is required')
    array = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = Blob(len(data), array)
    target = Blob()
    crypt = ctypes.windll.crypt32
    if encrypt:
        ok = crypt.CryptProtectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target))
    else:
        ok = crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target))
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(target.pbData, ctypes.c_void_p))


def save(name, value):
    STORE.mkdir(parents=True, exist_ok=True)
    target = STORE / name
    temporary = STORE / (name + '.tmp')
    try:
        temporary.write_bytes(dpapi(json.dumps(value).encode('utf-8'), True))
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def load(name):
    return json.loads(dpapi((STORE / name).read_bytes(), False).decode('utf-8'))


def challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')


def parse_callback(path, state):
    parsed = urllib.parse.urlsplit(path)
    query = urllib.parse.parse_qs(parsed.query)
    if parsed.path != '/callback' or len(query.get('state', [])) != 1 or not secrets.compare_digest(query['state'][0], state):
        raise ValueError('OAuth callback state did not match')
    if 'error' in query:
        raise ValueError('OAuth authorization was declined or failed')
    if len(query.get('code', [])) != 1 or not query['code'][0]:
        raise ValueError('OAuth callback did not include an authorization code')
    return query['code'][0]


def request_json(url, data=None, token=None):
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    encoded = None
    if data is not None:
        encoded = urllib.parse.urlencode(data).encode('ascii')
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=encoded, headers=headers), timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 403 and b'quotaExceeded' in exc.read(16384):
            raise RuntimeError('YouTube quotaExceeded. Wait for the daily quota reset.') from None
        raise RuntimeError(f'Google request failed (HTTP {exc.code}); check OAuth configuration and account access') from None
    except urllib.error.URLError:
        raise RuntimeError('Google request failed; check network access') from None


def require_scopes(tokens, expected):
    scopes = set(tokens.get('scope', '').split())
    if not set(expected).issubset(scopes):
        raise ValueError('Google did not grant all requested scopes')


def same_channel(readonly_channels, upload_channels):
    if len(readonly_channels) != 1 or len(upload_channels) != 1 or readonly_channels[0]['id'] != upload_channels[0]['id']:
        raise ValueError('Upload consent channel does not match the single read-only channel')


MANAGE_SCOPE = 'https://www.googleapis.com/auth/youtube.force-ssl'

def authorize(client_path, url_file, upload=False, manage=False):
    scopes = [SCOPE, UPLOAD_SCOPE] if upload else [SCOPE]
    if manage:
        scopes.append(MANAGE_SCOPE)
    if upload:
        credentials = load('client.dpapi')
        baseline = channels()
        if len(baseline) != 1:
            raise ValueError('Read-only credentials must identify exactly one channel')
    else:
        source = json.loads(Path(client_path).read_text(encoding='utf-8-sig'))
        client = source.get('installed')
        if not isinstance(client, dict) or not client.get('client_id') or not client.get('client_secret'):
            raise ValueError('Expected a Google OAuth Desktop app JSON with installed client credentials')
        credentials = {'client_id': client['client_id'], 'client_secret': client['client_secret']}
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    callback = {}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                callback['code'] = parse_callback(self.path, state)
                message = b'Authorization received. You may close this tab.'
                status = 200
            except ValueError:
                callback['error'] = 'OAuth callback rejected; restart authorization.'
                message = b'Authorization failed. Return to the application.'
                status = 400
            self.send_response(status)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(message)
        def log_message(self, *_args):
            pass
    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        server.timeout = 1
        redirect = f'http://127.0.0.1:{server.server_port}/callback'
        url = AUTH + '?' + urllib.parse.urlencode({'client_id': credentials['client_id'], 'redirect_uri': redirect, 'response_type': 'code', 'scope': ' '.join(scopes), 'access_type': 'offline', 'prompt': 'consent', 'state': state, 'code_challenge': challenge(verifier), 'code_challenge_method': 'S256'})
        path = Path(url_file)
        if not path.is_absolute():
            raise ValueError('Authorization URL file must be an absolute path')
        with path.open('x', encoding='utf-8') as f:
            f.write(url)
        print('Authorization URL file created; open it in the requested Chrome profile. Waiting up to 10 minutes.', flush=True)
        try:
            deadline = time.monotonic() + 600
            while not callback and time.monotonic() < deadline:
                server.handle_request()
            if 'error' in callback:
                raise ValueError(callback['error'])
            if 'code' not in callback:
                raise TimeoutError('Authorization timed out')
            tokens = request_json(TOKEN, {**credentials, 'code': callback['code'], 'code_verifier': verifier, 'redirect_uri': redirect, 'grant_type': 'authorization_code'})
            if not tokens.get('access_token') or not tokens.get('refresh_token'):
                raise ValueError('Google did not return an access and refresh token')
            require_scopes(tokens, scopes)
            tokens['expires_at'] = time.time() + int(tokens.get('expires_in', 0))
            if upload:
                candidate = list_channels(tokens['access_token'])
                same_channel(baseline, candidate)
                tokens['channel_id'] = baseline[0]['id']
                save('upload-tokens.dpapi', tokens)
            else:
                save('client.dpapi', credentials)
                save('tokens.dpapi', tokens)
            print('Credentials stored with Windows DPAPI.', flush=True)
        finally:
            path.unlink(missing_ok=True)
    return candidate if upload else channels()


def access_token(filename):
    credentials = load('client.dpapi')
    tokens = load(filename)
    if tokens.get('expires_at', 0) <= time.time() + 60:
        refreshed = request_json(TOKEN, {**credentials, 'refresh_token': tokens['refresh_token'], 'grant_type': 'refresh_token'})
        if not refreshed.get('access_token'):
            raise ValueError('Token refresh did not return an access token')
        tokens.update(refreshed)
        tokens['expires_at'] = time.time() + int(refreshed.get('expires_in', 0))
        save(filename, tokens)
    return tokens


def list_channels(token):
    result = request_json(CHANNELS + '?' + urllib.parse.urlencode({'part': 'snippet', 'mine': 'true', 'maxResults': 50}), token=token)
    return [{'id': item['id'], 'title': item.get('snippet', {}).get('title', '')} for item in result.get('items', [])]


def channels():
    return list_channels(access_token('tokens.dpapi')['access_token'])


def check_upload():
    tokens = access_token('upload-tokens.dpapi')
    require_scopes(tokens, [SCOPE, UPLOAD_SCOPE])
    current = list_channels(tokens['access_token'])
    same_channel(channels(), current)
    if current[0]['id'] != tokens.get('channel_id'):
        raise ValueError('Upload credentials do not match the channel saved at consent')
    return {'status': 'authorized', 'channel': current[0], 'scopes': ['youtube.readonly', 'youtube.upload'] + (['youtube.force-ssl'] if MANAGE_SCOPE in tokens.get('scope', '').split() else [])}


def self_test():
    raw = b'offline DPAPI test'
    assert dpapi(dpapi(raw, True), False) == raw
    assert challenge('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk') == 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM'
    assert parse_callback('/callback?state=abc&code=xyz', 'abc') == 'xyz'
    try:
        parse_callback('/callback?state=wrong&code=xyz', 'abc')
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid OAuth state accepted')
    require_scopes({'scope': SCOPE + ' ' + UPLOAD_SCOPE}, [SCOPE, UPLOAD_SCOPE])
    same_channel([{'id': 'one'}], [{'id': 'one'}])
    for test in (lambda: require_scopes({'scope': SCOPE}, [SCOPE, UPLOAD_SCOPE]), lambda: same_channel([{'id': 'one'}], [{'id': 'other'}])):
        try:
            test()
        except ValueError:
            pass
        else:
            raise AssertionError('Missing scope or mismatched channel accepted')
    print('Offline self-test passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    auth = sub.add_parser('authorize')
    auth.add_argument('--client', required=True, help='Google Desktop OAuth client JSON path')
    auth.add_argument('--url-file', required=True, help='New absolute path for temporary authorization URL')
    upload_auth = sub.add_parser('authorize-upload')
    upload_auth.add_argument('--captions-comments', action='store_true')
    upload_auth.add_argument('--url-file', required=True, help='New absolute path for temporary authorization URL')
    sub.add_parser('check-upload')
    sub.add_parser('channels')
    sub.add_parser('self-test')
    args = parser.parse_args()
    try:
        if args.command == 'self-test': self_test()
        elif args.command == 'authorize': print(json.dumps(authorize(args.client, args.url_file), ensure_ascii=False))
        elif args.command == 'authorize-upload': print(json.dumps(authorize(None, args.url_file, upload=True, manage=args.captions_comments), ensure_ascii=False))
        elif args.command == 'check-upload': print(json.dumps(check_upload(), ensure_ascii=False))
        else: print(json.dumps(channels(), ensure_ascii=False))
    except (OSError, ValueError, KeyError, RuntimeError, TimeoutError) as exc:
        parser.exit(1, f'YouTube read-only helper failed: {exc}\n')
