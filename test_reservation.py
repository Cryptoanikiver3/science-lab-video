import unittest,json
from datetime import datetime
from reservation import prepare,JST
class Test(unittest.TestCase):
 def setUp(self):
  self.sha='a'*64;self.m={'sha256':self.sha,'audio_review_approved':True,'technical_pass':True,'duration':42,'video_url':'https://github.com/example/science-lab-video/releases/download/short-'+self.sha[:16]+'/short.mp4','title':'Science test','description':'Simulation'};self.now=datetime(2026,12,6,10,tzinfo=JST)
 def test_valid(self):
  r=prepare(self.m,[],[],1,self.now);self.assertEqual(r['date'],'2026-12-06T18:00:00+09:00');self.assertTrue(json.loads(r['info'])['autoPublish'])
 def test_quota(self):
  for n in [None,0,-1]:
   with self.assertRaises(ValueError):prepare(self.m,[],[],n,self.now)
 def test_unapproved(self):
  self.m['audio_review_approved']=False
  with self.assertRaises(ValueError):prepare(self.m,[],[],1,self.now)
 def test_duplicate(self):
  with self.assertRaises(ValueError):prepare(self.m,[],['SL-'+self.sha],1,self.now)
 def test_existing_slot(self):
  p={'publicationDate':{'dateTime':'2026-12-06T18:00:00'},'providers':[{'network':'youtube'}]}
  self.assertEqual(prepare(self.m,[p],[],1,self.now)['date'],'2026-12-07T18:00:00+09:00')
 def test_instagram_same_time(self):
  p={'publicationDate':{'dateTime':'2026-12-06T18:00:00'},'providers':[{'network':'instagram'}]}
  self.assertEqual(prepare(self.m,[p],[],1,self.now)['date'],'2026-12-06T18:00:00+09:00')
 def test_after_time(self):
  self.assertEqual(prepare(self.m,[],[],1,self.now.replace(hour=19))['date'],'2026-12-07T18:00:00+09:00')
if __name__=='__main__':unittest.main()
