"""Import an Instagram token securely and construct a disabled adapter.

Permissions recorded here are explicit operator assertions, not scope
introspection. No network request happens at import time.
"""
import argparse
import getpass
import importlib.util
import json
import os
from pathlib import Path
import tempfile

import instagram_reels as reels


def dpapi(data, encrypt):
    helper = Path(__file__).with_name('youtube-readonly.py')
    spec = importlib.util.spec_from_file_location('bodycam_youtube_dpapi', helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.dpapi(data, encrypt)


class ProtectedStore:
    def __init__(self, path=None, protect=dpapi):
        if path is None:
            local = os.environ.get('LOCALAPPDATA')
            if not local:
                raise RuntimeError('LOCALAPPDATA is unavailable')
            path = Path(local) / 'BodycamStudio' / 'instagram' / 'credential.dpapi'
        self.path = Path(path)
        self.protect = protect

    def save(self, value):
        ciphertext = self.protect(json.dumps(value).encode('utf-8'), True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile('wb', dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(ciphertext)
            os.replace(temporary, self.path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()

    def load(self):
        return json.loads(self.protect(self.path.read_bytes(), False).decode('utf-8'))


def import_token(token, permissions, *, store=None, client_factory=reels.InstagramHTTPSClient):
    if not isinstance(token, str) or not token or token != token.strip():
        raise ValueError('A nonempty token without surrounding whitespace is required')
    asserted = set(permissions)
    if not reels.REQUIRED_PERMISSIONS.issubset(asserted):
        raise ValueError('Explicit assertions for both required permissions are required')
    client = client_factory(token)
    profile = client.get_profile(None)
    account_id = str(profile.get('id', ''))
    if not account_id.isdigit() or profile.get('username', '').casefold() != reels.EXPECTED_ACCOUNT:
        raise ValueError('Authenticated Instagram account does not match the expected account')
    record = {'version': 1, 'token': token, 'account_id': account_id,
              'username': reels.EXPECTED_ACCOUNT, 'asserted_permissions': sorted(asserted)}
    (store or ProtectedStore()).save(record)
    return {'account_id': account_id, 'username': reels.EXPECTED_ACCOUNT,
            'permission_evidence': 'operator assertion; grants not independently verified'}


def unified_store():
    local = os.environ.get('LOCALAPPDATA')
    if not local:
        raise RuntimeError('LOCALAPPDATA is unavailable')
    return ProtectedStore(Path(local) / 'BodycamStudio' / 'instagram' / 'unified-credential.dpapi')


def import_unified_token(token, account_id, *, store=None, client_factory=reels.UnifiedHTTPSClient):
    if not isinstance(token, str) or not token or token != token.strip():
        raise ValueError('A nonempty token without surrounding whitespace is required')
    client = client_factory(token)
    adapter = reels.UnifiedLoginAdapter(client, account_id, enabled=False)
    profile = adapter.verify()
    record = {'version': 1, 'mode': 'unified', 'token': token,
              'account_id': profile['id'], 'username': reels.EXPECTED_ACCOUNT}
    (store or unified_store()).save(record)
    return {'account_id': profile['id'], 'username': profile['username'],
            'permission_evidence': 'confirmed granted by /me/permissions'}


def make_adapter(*, mode='instagram', store=None, client_factory=None):
    if mode == 'unified':
        record = (store or unified_store()).load()
        if record.get('version') != 1 or record.get('mode') != 'unified' or record.get('username') != reels.EXPECTED_ACCOUNT:
            raise ValueError('Unrecognized Unified Login credential record')
        client = (client_factory or reels.UnifiedHTTPSClient)(record['token'])
        return reels.UnifiedLoginAdapter(client, record['account_id'], enabled=False)
    if mode != 'instagram':
        raise ValueError('Unknown Instagram login mode')
    record = (store or ProtectedStore()).load()
    if record.get('version') != 1 or record.get('username') != reels.EXPECTED_ACCOUNT:
        raise ValueError('Unrecognized Instagram credential record')
    permissions = set(record.get('asserted_permissions', []))
    if not reels.REQUIRED_PERMISSIONS.issubset(permissions):
        raise ValueError('Credential record lacks required permission assertions')
    client = (client_factory or reels.InstagramHTTPSClient)(record['token'])
    return reels.InstagramLoginAdapter(client, record['account_id'], permissions, enabled=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-unified', action='store_true', help='Read saved account identity and permission grants only')
    parser.add_argument('--mode', choices=('instagram', 'unified'), default='instagram')
    parser.add_argument('--account-id', help='Instagram professional account ID, required for Unified Login')
    parser.add_argument('--permission', action='append', default=[],
                        help='Assert a granted permission; repeat for each required permission')
    args = parser.parse_args()
    if args.check_unified:
        try:
            account = make_adapter(mode='unified').verify()
        except FileNotFoundError:
            parser.exit(1, 'No saved Unified Login credential. Complete Meta authorization first.\n')
        except (ValueError, RuntimeError, OSError, KeyError, TypeError):
            parser.exit(1, 'Read-only Instagram verification failed. Check account, grants and connection.\n')
        print(json.dumps({'username': account['username'], 'verified_grants': sorted(reels.UNIFIED_PERMISSIONS), 'writes': False}))
        parser.exit()
    try:
        secret = getpass.getpass('Instagram User access token (input hidden): ')
        if args.mode == 'unified':
            if not args.account_id:
                raise ValueError('Professional account ID is required')
            info = import_unified_token(secret, args.account_id)
        else:
            info = import_token(secret, args.permission)
        print(json.dumps(info, ensure_ascii=False))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError):
        parser.exit(1, 'Instagram token import failed; check account, permission assertions and connectivity.\n')
