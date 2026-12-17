import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from youtube_adapter import submit, reject_studio_duplicate
from youtube_batch import build_batch, playlist_difference


class BatchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.rows = []
        for i in (1, 2):
            file = Path(temp.name) / f'{i}.mp4'
            file.write_bytes(bytes([i]))
            self.rows.append(dict(destination='youtube_shorts', part=i, title=f'Part {i}', description='Test', hashtags=['#Test'],
                                  video={'path':str(file)}, youtube_video_id=str(i)*11,
                                  scheduled_at=f'2099-12-1{i}T16:00:00-06:00'))
        self.playlist = {'title':'Series'}

    def test_chicago_order_id_reuse_and_hash(self):
        jobs = build_batch(self.rows[::-1],self.playlist)['jobs_in_playlist_order']
        self.assertEqual([j['part'] for j in jobs],[1,2])
        self.assertEqual(jobs[0]['utc'],'2099-12-11T22:00:00Z')
        self.assertEqual(jobs[0]['action'],'verify_existing')
        with patch('youtube_adapter.authorized_client',side_effect=AssertionError):
            with self.assertRaises(ValueError):
                submit(self.rows[0],None,execute=True)
        Path(self.rows[0]['video']['path']).write_bytes(b'x')
        with self.assertRaises(ValueError):
            build_batch(self.rows,self.playlist)

    def test_saved_pairs_are_bound_to_the_video_and_time(self):
        from youtube_batch import paired_test, digest
        variants = []
        for label in 'ABC':
            path = Path(self.rows[0]['video']['path']).with_name(label + '.jpg')
            path.write_bytes(b'\xff\xd8\xff' + label.encode())
            variants.append(dict(title=label, cover=str(path)))
        row = dict(self.rows[0], destination='youtube_full', title='A',
                   cover={'path': variants[0]['cover']})
        test = row['youtube_ab_test'] = dict(mode='title_and_thumbnail', variants=variants)
        self.assertEqual(paired_test(row)['action'], 'check_studio_before_setup')
        test['studio_observation'] = dict(video_id=row['youtube_video_id'], scheduled_at=row['scheduled_at'],
            state='waiting_for_public', pairs=[[v['title'], digest(v['cover'])] for v in variants])
        self.assertEqual(paired_test(row)['action'], 'preserve_existing_test')
        for change in (dict(scheduled_at='2099-12-12T15:00:00-06:00'), dict(youtube_video_id='x'*11),
                       dict(destination='youtube_shorts')):
            with self.assertRaises(ValueError):
                paired_test({**row, **change})
        variants[1]['cover'], variants[2]['cover'] = variants[2]['cover'], variants[1]['cover']
        with self.assertRaises(ValueError):
            paired_test(row)
        variants[1]['cover'] = variants[2]['cover']
        with self.assertRaisesRegex(ValueError, 'distinct'):
            paired_test(row)

    def test_collisions(self):
        for field in ('part','scheduled_at','video','youtube_video_id'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                build_batch([dict(self.rows[0]),{**self.rows[1],field:self.rows[0][field]}],self.playlist)

    def test_existing_studio_file_found_on_next_page(self):
        api=Mock()
        api.channels.return_value.list.return_value.execute.return_value={'items':[{'id':'channel','contentDetails':{'relatedPlaylists':{'uploads':'pl'}}}]}
        api.playlistItems.return_value.list.return_value.execute.side_effect=[
            {'items':[], 'nextPageToken':'page2'}, {'items':[{'contentDetails':{'videoId':'abc'}}]}]
        api.videos.return_value.list.return_value.execute.return_value={'items':[{
            'id':'abc','snippet':{'title':'Studio draft'},'fileDetails':{'fileName':'1.mp4','fileSize':'1'}}]}
        with self.assertRaises(FileExistsError):
            reject_studio_duplicate(api,'channel',submit(self.rows[0],None))
        api.playlistItems.return_value.list.return_value.execute.side_effect = [
            {'items':[{'contentDetails':{'videoId':'abc'}}]}]
        api.videos.return_value.list.return_value.execute.return_value = {
            'items':[{'id':'abc','snippet':{'title':'Renamed Studio draft'}}]}
        with self.assertRaisesRegex(ValueError, 'Incomplete Studio file details'):
            reject_studio_duplicate(api,'channel',submit(self.rows[0],None))
        api.videos.return_value.insert.assert_not_called()

    def test_playlist_preserves_order(self):
        self.assertEqual(playlist_difference(['a'],['a','b']),['b'])
        self.assertEqual(playlist_difference(['a','b'],['a','b']),[])
        for current in (['b'],['a','a'],['a','b','c']):
            with self.assertRaises(ValueError):
                playlist_difference(current,['a','b'])
