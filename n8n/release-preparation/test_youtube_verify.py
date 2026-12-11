import hashlib
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from youtube_verify import verify

class Request:
 def __init__(self, result): self.result = result
 def execute(self): return self.result
class API:
 def __init__(self, item, caption): self.item, self.caption = item, caption
 def videos(self): return self
 def captions(self): return self
 def list(self, **kw):
  return Request({'items': [{'id':'track','snippet':{'language':'en','trackKind':'standard','status':'serving'}}] if 'videoId' in kw else [self.item]})
 def download(self, **kw): return Request(self.caption)

class VerifyTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); root=Path(self.tmp.name)
  self.caption=b'1\n00:00:00,000 --> 00:00:01,000\nHello.\n'; (root/'video.srt').write_bytes(self.caption)
  Image.new('RGB',(100,180),'red').save(root/'cover.png')
  out=BytesIO(); pillarbox=Image.new('RGB',(160,90),'black'); pillarbox.paste(Image.new('RGB',(50,90),'red'),(55,0)); pillarbox.save(out,format='PNG'); self.image=out.getvalue()
  self.entry={'path':str(root/'video.mp4'),'size':123,'cover':str(root/'cover.png'),'caption':{'path':str(root/'video.srt'),'sha256':hashlib.sha256(self.caption).hexdigest(),'language':'en'},'metadata':{'snippet':{'title':'Title','description':'One\nTwo','tags':['a','b']},'status':{'publishAt':'2026-12-11T16:00:00-06:00'}}}
  self.item={'id':'vid','snippet':{'channelId':'channel','title':'Title','description':'One\r\nTwo','tags':['b','a'],'thumbnails':{'high':{'url':'https://i.ytimg.com/image'}}},'status':{'uploadStatus':'processed','privacyStatus':'private','publishAt':'2026-12-11T22:00:00Z','madeForKids':False},'fileDetails':{'fileName':'video.mp4','fileSize':'123'},'processingDetails':{'processingStatus':'succeeded'}}
  self.api=API(self.item,self.caption.replace(b'\n',b'\r\n'))
 def tearDown(self): self.tmp.cleanup()
 def result(self): return verify(self.api,'channel','vid',self.entry,thumbnail_reader=lambda url:self.image)
 def test_matching(self): self.assertTrue(self.result()['ok'])
 def test_quick_check_skips_caption_download(self):
  self.item['contentDetails']={'caption':'true'}
  self.api.captions=lambda:self.fail('unexpected quota-consuming captions request')
  result=verify(self.api,'channel','vid',self.entry,thumbnail_reader=lambda url:self.image,deep=False)
  self.assertTrue(result['ok'])
 def test_quota_stops_audit(self):
  from unittest.mock import Mock
  self.api.videos=Mock(side_effect=RuntimeError('quotaExceeded'))
  with self.assertRaisesRegex(RuntimeError,'daily quota'): self.result()
 def test_mismatch_and_missing(self):
  self.item['snippet']['channelId']='other'; self.item['status']['publishAt']='2026-12-11T16:00:00Z'; self.item['fileDetails'].pop('fileSize'); self.api.caption=self.caption.replace(b'Hello',b'Different')
  result=self.result(); checks={x['check']:x['status'] for x in result['findings']}
  self.assertFalse(result['ok']); self.assertEqual(checks['ownership'],'fail'); self.assertEqual(checks['publish_at'],'fail'); self.assertEqual(checks['size'],'unverified'); self.assertEqual(checks['captions'],'fail')
 def test_untrusted_url_never_read(self):
  self.item['snippet']['thumbnails']['high']['url']='https://evil.test/image?secret=hidden'
  result=verify(self.api,'channel','vid',self.entry,thumbnail_reader=lambda url:self.fail('untrusted URL fetched'))
  self.assertFalse(result['ok']); self.assertNotIn('secret',str(result))
 def test_no_reader(self):
  result=verify(self.api,'channel','vid',self.entry); self.assertFalse(result['ok']); self.assertEqual(result['findings'][-1]['status'],'unverified')
 def test_experiment_checks_matching_pair_and_never_claims_studio_configuration(self):
  root=Path(self.tmp.name)
  Image.new('RGB',(100,180),'blue').save(root/'blue.png')
  self.entry['youtube_ab_test']={'variants':[{'title':'Title','cover':str(root/'cover.png')},{'title':'Second','cover':str(root/'blue.png')}]}
  out=BytesIO(); Image.new('RGB',(100,180),'blue').save(out,format='PNG'); blue=out.getvalue()
  self.item['snippet']['title']='Second'
  good=verify(self.api,'channel','vid',self.entry,thumbnail_reader=lambda url:blue)
  found={f['check']:f for f in good['findings']}
  self.assertEqual(found['title']['status'],'pass'); self.assertEqual(found['cover']['status'],'pass')
  self.assertEqual(found['ab_test_configuration']['status'],'unverified'); self.assertFalse(good['ok'])
  mixed=verify(self.api,'channel','vid',self.entry,thumbnail_reader=lambda url:self.image)
  self.assertEqual(next(f['status'] for f in mixed['findings'] if f['check']=='cover'),'fail')
  self.item['snippet']['title']='Unexpected'
  wrong=verify(self.api,'channel','vid',self.entry,thumbnail_reader=lambda url:blue)
  self.assertEqual(next(f['status'] for f in wrong['findings'] if f['check']=='title'),'fail')
if __name__=='__main__': unittest.main()
