"""Bounded, private-only write tests; never publish test clips or print credentials."""
import json,os,sys,re,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from youtube_private_write_check import multipart,all_items
import four_channel_oauth as auth
from four_channel_operations_audit import EXPECTED,fixed_auth,get

LANGS=("en","zh","es")
LABEL={"en":"Private technical test","zh":"非公开技术测试","es":"Prueba técnica privada"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def marker(lang): return "SCIENCE-LAB-GLOBAL-PRIVATE-SMOKE-V1-"+lang
def metadata(lang):
    return {"snippet":{"title":"SCIENCE LAB "+LABEL[lang],"description":marker(lang)+"; never publish","categoryId":"28","defaultLanguage":lang,"defaultAudioLanguage":lang},"status":{"privacyStatus":"private","selfDeclaredMadeForKids":False}}
def find(lang,token):
    rows=get("channels",token,part="id,contentDetails",mine="true").get("items",[])
    require(len(rows)==1 and rows[0]["id"]==EXPECTED[lang],"CHANNEL_MISMATCH")
    playlist=rows[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    matches=[x["contentDetails"]["videoId"] for x in all_items(token,"playlistItems",part="snippet,contentDetails",playlistId=playlist,maxResults=50) if marker(lang) in x["snippet"].get("description","")]
    require(len(matches)<=1,"DUPLICATE_TEST")
    return matches[0] if matches else None
def verify(lang,token,vid):
    require(re.fullmatch(r"[A-Za-z0-9_-]{11}",vid),"INVALID_VIDEO_ID")
    rows=get("videos",token,part="snippet,status,processingDetails",id=vid).get("items",[])
    require(len(rows)==1,"MISSING_READBACK")
    v=rows[0]
    require(v["id"]==vid and v["snippet"]["channelId"]==EXPECTED[lang],"CHANNEL_MISMATCH")
    require(marker(lang) in v["snippet"]["description"],"MARKER_MISMATCH")
    require(v["status"]["privacyStatus"]=="private" and not v["status"].get("publishAt"),"NOT_PRIVATE")
    return v.get("processingDetails",{}).get("processingStatus","unknown")
def safe_error(e):
    s=str(e)
    return s if re.fullmatch(r"(HTTP_[0-9]{3}|Google write HTTP [0-9]{3}|CHANNEL_MISMATCH|DUPLICATE_TEST|INVALID_VIDEO_ID|MISSING_READBACK|MARKER_MISMATCH|NOT_PRIVATE|BAD_MEDIA|DUPLICATE_CAPTION|CAPTION_MISMATCH)",s) else "UNVERIFIED_STOP_NO_AUTOMATIC_RETRY"
def smoke(lang,raw,media):
    row={"private_upload_verified":False,"caption_verified":False,"public":False}
    try:
        _,token=fixed_auth(lang,raw)
        vid=find(lang,token)
        if not vid:
            require(0<len(media)<=2_000_000,"BAD_MEDIA")
            vid=multipart(token,"videos",{"part":"snippet,status","notifySubscribers":"false"},metadata(lang),media,"video/mp4")["id"]
        row["video_id"]=vid
        row["processing_status"]=verify(lang,token,vid)
        row["private_upload_verified"]=True
        def matches():
            return [x for x in get("captions",token,part="snippet",videoId=vid).get("items",[]) if x["snippet"].get("name")==marker(lang)]
        m=matches()
        require(len(m)<=1,"DUPLICATE_CAPTION")
        if not m:
            cid=multipart(token,"captions",{"part":"snippet"},{"snippet":{"videoId":vid,"language":lang,"name":marker(lang),"isDraft":True}},("1\n00:00:00,000 --> 00:00:02,000\n"+LABEL[lang]+"\n").encode(),"application/octet-stream")["id"]
        else:cid=m[0]["id"]
        m=matches()
        require(len(m)==1 and m[0]["id"]==cid and m[0]["snippet"]["language"]==lang,"CAPTION_MISMATCH")
        row["caption_verified"]=True
        row["caption_status"]=m[0]["snippet"].get("status")
        row["processing_status"]=verify(lang,token,vid)
    except Exception as e:row["error"]=safe_error(e)
    return row
def live_read(raw):
    row={"read_verified":False,"live_started":False}
    try:
        _,token=fixed_auth("ja",raw)
        b=get("liveBroadcasts",token,part="id,status",mine="true",maxResults=50)
        s=get("liveStreams",token,part="id,status",mine="true",maxResults=50)
        row.update(read_verified=True,broadcasts=len(b.get("items",[])),streams=len(s.get("items",[])),active_broadcasts=sum(x.get("status",{}).get("lifeCycleStatus")=="live" for x in b.get("items",[])),active_streams=sum(x.get("status",{}).get("streamStatus")=="active" for x in s.get("items",[])),more_pages=bool(b.get("nextPageToken") or s.get("nextPageToken")))
    except Exception as e:row["error"]=safe_error(e)
    return row
class Tests(unittest.TestCase):
    def test_private(self):
        for l in LANGS:
            m=metadata(l);self.assertEqual(m["status"]["privacyStatus"],"private");self.assertNotIn("publishAt",m["status"]);self.assertEqual(m["snippet"]["defaultLanguage"],l)
    def test_distinct(self):self.assertEqual(len(set(marker(l) for l in LANGS)),3)
    def test_wrong_auth_no_write(self):
        with patch(__name__+".fixed_auth",side_effect=ValueError("CHANNEL_MISMATCH")),patch(__name__+".multipart") as w:
            self.assertFalse(smoke("en","{}",b"x")["private_upload_verified"]);w.assert_not_called()
    def test_no_public(self):
        with patch(__name__+".get",return_value={"items":[{"id":"abcdefghijk","snippet":{"channelId":EXPECTED["en"],"description":marker("en")},"status":{"privacyStatus":"public"}}]}):
            with self.assertRaises(ValueError):verify("en","fake","abcdefghijk")
    def test_existing_no_write(self):
        c={"id":"cap","snippet":{"name":marker("en"),"language":"en","status":"serving"}}
        with patch(__name__+".fixed_auth",return_value=(EXPECTED["en"],"fake")),patch(__name__+".find",return_value="abcdefghijk"),patch(__name__+".verify",return_value="succeeded"),patch(__name__+".get",return_value={"items":[c]}),patch(__name__+".multipart") as w:
            self.assertTrue(smoke("en","{}",b"x")["caption_verified"]);w.assert_not_called()
    def test_secret_redaction(self):self.assertNotIn("secret",safe_error(Exception("secret")))
if __name__=="__main__":
    if len(sys.argv)==2 and sys.argv[1]=="selftest":unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv)==2:
        media=Path(sys.argv[1]).read_bytes()
        report={"event":"GLOBAL_PRIVATE_WRITE_AND_LIVE_READ","channels":{l:smoke(l,os.environ.get(auth.SECRET_NAMES[l],""),media) for l in LANGS},"youtube_live":live_read(os.environ.get(auth.SECRET_NAMES["ja"],""))}
        print(json.dumps(report),flush=True)
        Path("global-private-write-report.json").write_text(json.dumps(report,indent=2))
        if not all(r["private_upload_verified"] and r["caption_verified"] for r in report["channels"].values()):sys.exit(1)
    else:sys.exit(2)
