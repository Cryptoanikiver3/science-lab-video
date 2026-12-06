import unittest
from datetime import date,datetime
from reservation_v7 import plan,JST
class PlanTests(unittest.TestCase):
 def setUp(self):
    self.main=date(2026,12,11);self.short=date(2026,12,12);self.now=datetime(2026,12,6,10,tzinfo=JST)
    self.s=[{'publicationDate':{'dateTime':'2026-12-11T18:00:00'},'providers':[{'network':'instagram'}],'autoPublish':True}]
    self.m={'schema_version':7,'technical_pass':True,'audio_review_approved':True,'publish':True,'episode_id':'test','title':'Test','description':'Test simulation','metrics':{'main':{'sha256':'a'*64,'duration':300},'short':{'sha256':'b'*64,'duration':40}},'assets':{k:'https://github.com/Cryptoanikiver3/science-lab-video/releases/download/test/'+k+'.mp4' for k in ('main','short')}}
 def test_plan(self):
    p=plan(self.m,self.s,[],2,self.now,self.main,self.short);self.assertEqual(p[0]['date'],'2026-12-11T18:00:00+09:00');self.assertTrue(p[1]['hold_until_main_public'])
 def test_no_quota(self):
    for q in [0,1,None]:
      with self.assertRaises(AssertionError):plan(self.m,self.s,[],q,self.now,self.main,self.short)
 def test_unapproved(self):
    self.m['audio_review_approved']=False
    with self.assertRaises(AssertionError):plan(self.m,self.s,[],2,self.now,self.main,self.short)
 def test_no_ig(self):
    with self.assertRaises(AssertionError):plan(self.m,[],[],2,self.now,self.main,self.short)
 def test_duplicate(self):
    with self.assertRaises(AssertionError):plan(self.m,self.s,['SL-'+'a'*64],2,self.now,self.main,self.short)
 def test_short_before_main(self):
    with self.assertRaises(AssertionError):plan(self.m,self.s,[],2,self.now,self.main,self.main)
if __name__=='__main__':unittest.main()
