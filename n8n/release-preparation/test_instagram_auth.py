import tempfile
import unittest
from pathlib import Path

import instagram_auth as auth
import instagram_reels as reels


class FakeClient:
    username = 'donut_dispatch'

    def __init__(self, token):
        self.token = token

    def get_profile(self, _account_id):
        return {'id': '123', 'username': self.username}


def fake_protect(value, _encrypt):
    return bytes(x ^ 0xA5 for x in value)


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'credential.dpapi'
        self.store = auth.ProtectedStore(self.path, protect=fake_protect)

    def tearDown(self):
        self.temp.cleanup()

    def test_import_and_disabled_factory(self):
        result = auth.import_token('fake-token', reels.REQUIRED_PERMISSIONS, store=self.store, client_factory=FakeClient)
        self.assertEqual(result['account_id'], '123')
        self.assertNotIn('fake-token', repr(result))
        self.assertNotIn(b'fake-token', self.path.read_bytes())
        self.assertEqual(self.store.load()['token'], 'fake-token')
        adapter = auth.make_adapter(store=self.store, client_factory=FakeClient)
        self.assertFalse(adapter.enabled)
        self.assertEqual(adapter.account_id, '123')

    def test_wrong_account_and_missing_assertions_do_not_save(self):
        class WrongClient(FakeClient):
            username = 'other'
        with self.assertRaises(ValueError):
            auth.import_token('fake-token', reels.REQUIRED_PERMISSIONS, store=self.store, client_factory=WrongClient)
        self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):
            auth.import_token('fake-token', ['instagram_business_basic'], store=self.store, client_factory=FakeClient)
        self.assertFalse(self.path.exists())

    def test_bad_stored_permission_assertions_fail_closed(self):
        self.store.save({'version': 1, 'token': 'fake-token', 'account_id': '123',
                         'username': 'donut_dispatch', 'asserted_permissions': []})
        with self.assertRaises(ValueError):
            auth.make_adapter(store=self.store, client_factory=FakeClient)

    def test_unified_import_checks_identity_and_server_permissions(self):
        class UnifiedFake(FakeClient):
            def get_permissions(self): return set(reels.UNIFIED_PERMISSIONS)
        result = auth.import_unified_token('fake-token', '123', store=self.store, client_factory=UnifiedFake)
        self.assertEqual(result['account_id'], '123')
        self.assertIn('/me/permissions', result['permission_evidence'])
        self.assertFalse(auth.make_adapter(mode='unified', store=self.store, client_factory=UnifiedFake).enabled)
        class Denied(UnifiedFake):
            def get_permissions(self): return set()
        self.path.unlink()
        with self.assertRaises(ValueError):
            auth.import_unified_token('fake-token', '123', store=self.store, client_factory=Denied)
        self.assertFalse(self.path.exists())
        class Wrong(UnifiedFake):
            username = 'other'
        with self.assertRaises(ValueError):
            auth.import_unified_token('fake-token', '123', store=self.store, client_factory=Wrong)
        self.assertFalse(self.path.exists())


if __name__ == '__main__':
    unittest.main()
