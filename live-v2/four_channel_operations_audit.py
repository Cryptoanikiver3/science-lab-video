"""Read-only four-channel inventory and comment endpoint audit; no content or token logs."""
import json,os,re,sys,unittest
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch
import four_channel_oauth as auth

EXPECTED={"ja":"UCinr8S7D1m0nYoUAnCxj13A","en":"UCCIFt0I1Qe_IQsYiYEdbq6Q","zh":"UC4l6zxQjxeaKNjY9hc7iQ4w","es":"UCimncleoYLdhHPcEa_OtkrQ"}
BASE="https://youtube.googleapis.com/youtube/v3/"
def get(path,token,**params):
    return auth.request(BASE+path+"?"+urlencode(params),token=token)
def fixed_auth(lang,raw):
    cfg=json.loads(raw)
    if lang!="ja" and cfg.get("channel_id")!=EXPECTED[lang]:
        raise ValueError("FIXED_ID_MISMATCH")
    channel,token=auth.authenticate(lang,raw)
    if channel!=EXPECTED[lang]:raise ValueError("FIXED_ID_MISMATCH")
    return channel,token
def safe_error(e):
    s=str(e)
    return s if s=="FIXED_ID_MISMATCH" or re.fullmatch(r"HTTP_[0-9]{3}",s) else "UNVERIFIED"
def inspect(lang,raw):
    row={"identity_verified":False,"comment_read_verified":False,"reply_write_verified":False,"public_upload_verified":False}
    try:
        channel,token=fixed_auth(lang,raw)
        row.update(channel_id=channel,identity_verified=True)
    except Exception as e:
        row["identity_error"]=safe_error(e)
        return row
    try:
        r=get("channels",token,part="statistics,contentDetails",mine="true")
        items=r.get("items",[])
        if len(items)!=1 or items[0].get("id")!=channel:raise ValueError("FIXED_ID_MISMATCH")
        row["channel_video_count"]=int(items[0].get("statistics",{}).get("videoCount",0))
        row["inventory_read_verified"]=True
    except Exception as e:
        row["inventory_error"]=safe_error(e)
    try:
        r=get("commentThreads",token,part="snippet",allThreadsRelatedToChannelId=channel,maxResults=100,textFormat="plainText",order="time")
        items=r.get("items",[])
        row.update(comment_read_verified=True,threads_in_first_page=len(items),more_pages=bool(r.get("nextPageToken")),replyable_threads_in_first_page=sum(bool(x.get("snippet",{}).get("canReply")) for x in items))
    except Exception as e:
        row["comment_error"]=safe_error(e)
    return row
def audit(env):
    return {"event":"FOUR_CHANNEL_OPERATIONS_READ_AUDIT","channels":{l:inspect(l,env.get(auth.SECRET_NAMES[l],"")) for l in EXPECTED},"writes":0}
class Tests(unittest.TestCase):
    def test_wrong_config(self):
        with patch.object(auth,"authenticate") as a:
            with self.assertRaises(ValueError):fixed_auth("en",json.dumps({"channel_id":EXPECTED["zh"]}))
            a.assert_not_called()
    def test_wrong_auth(self):
        with patch.object(auth,"authenticate",return_value=(EXPECTED["ja"],"fake")):
            with self.assertRaises(ValueError):fixed_auth("en",json.dumps({"channel_id":EXPECTED["en"]}))
    def test_read_only(self):
        cid=EXPECTED["es"]
        with patch(__name__+".fixed_auth",return_value=(cid,"fake")),patch(__name__+".get",side_effect=[{"items":[{"id":cid,"statistics":{"videoCount":"0"}}]},{"items":[]}] ) as g:
            r=inspect("es","{}")
            self.assertTrue(r["comment_read_verified"]);self.assertFalse(r["reply_write_verified"])
            self.assertEqual([x.args[0] for x in g.call_args_list],["channels","commentThreads"])
    def test_no_secret_log(self):
        with patch(__name__+".fixed_auth",side_effect=RuntimeError("secret text")):
            self.assertNotIn("secret text",json.dumps(inspect("ja","{}")))
    def test_distinct(self):self.assertEqual(len(set(EXPECTED.values())),4)
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="selftest":unittest.main(argv=[sys.argv[0]])
    else:
        r=audit(os.environ);print(json.dumps(r),flush=True)
        Path("four-channel-operations-audit.json").write_text(json.dumps(r,indent=2))
