import unittest
from unittest.mock import patch, Mock
from pathlib import Path
from tempfile import TemporaryDirectory
import youtube_adapter as yt
from youtube_rehearsal import SimulatedGoogle
from googleapiclient.discovery import build
from release_router import route


class AdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        file = self.root / 'clip.mp4'
        file.write_bytes(b'test video bytes')
        self.row = dict(destination='youtube_shorts', title='Test', description='Test', hashtags=['#Test'],
                        video={'path':str(file)}, scheduled_at='2099-01-01T15:00:00Z')

    def test_default_no_auth(self):
        with patch.object(yt.importlib.util, 'spec_from_file_location', side_effect=AssertionError):
            self.assertEqual(route(self.row)['metadata']['status']['privacyStatus'], 'private')

    def test_comment_guards_and_uncertain_retry(self):
        receipt = self.root / 'receipt'
        receipt.write_text('video', encoding='utf-8')
        yt.queue_comment(receipt, 'channel', {'scheduled_at':'2020-01-01T00:00:00Z','pin_comment':'Test'})
        api = Mock()
        item = {'id':'video','snippet':{'channelId':'other'},
                'status':{'privacyStatus':'public','uploadStatus':'processed'}}
        api.videos.return_value.list.return_value.execute.return_value = {'items':[item]}
        with patch.object(yt, 'authorized_client', return_value=(api,'channel')) as client:
            self.assertEqual(yt.post_when_public(receipt, execute='false')['state'], 'preview')
            client.assert_not_called()
            with self.assertRaises(ValueError):
                yt.post_when_public(receipt, execute=True)
            item['snippet']['channelId'] = 'channel'
            item['status']['madeForKids'] = True
            with self.assertRaises(ValueError):
                yt.post_when_public(receipt, execute=True)
            api.commentThreads.assert_not_called()
            item['status']['madeForKids'] = False
            send = api.commentThreads.return_value.insert.return_value.execute
            send.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                yt.post_when_public(receipt, execute=True)
            self.assertEqual(yt.post_when_public(receipt, execute=True)['state'], 'check_studio_before_retry')
            send.assert_called_once()

    def test_credentials_resume_and_receipt(self):
        auth = Mock()
        auth.TOKEN = 'https://offline.invalid/token'
        auth.check_upload.return_value = {'channel':{'id':'123','title':'Donut Dispatch'}}
        auth.load.side_effect = lambda name: ({'client_id':'test','client_secret':'fixture'} if name == 'client.dpapi'
            else {'channel_id':'123','access_token':'test','refresh_token':'fixture'})
        server = SimulatedGoogle(yt.plan(self.row))
        api = build('youtube','v3',http=server,static_discovery=True)
        with patch.object(yt.importlib.util,'module_from_spec',return_value=auth), patch.object(yt.importlib.util,'spec_from_file_location',return_value=Mock()), patch.object(yt,'build',return_value=api), patch('socket.socket.connect',side_effect=AssertionError):
            receipts = self.root / 'receipts'
            self.assertEqual(route(self.row,execute=True,ledger=receipts), ('offline-fixture',1))
            self.assertEqual(next(receipts.iterdir()).read_text(),'offline-fixture')
            with self.assertRaises(FileExistsError):
                route(self.row,execute=True,ledger=receipts)
            auth.check_upload.return_value['channel']['title']='Other'
            with self.assertRaises(ValueError):
                route(self.row,execute=True,ledger=receipts)
