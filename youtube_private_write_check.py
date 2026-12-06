"""Private-only YouTube write smoke test. Never schedules or publishes."""
import json, os, re, sys, unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from unittest.mock import patch
from youtube_oauth_probe import CHANNEL, TOKEN_URL, request_json, api, check_channel

MARKER = "SCIENCE-LAB-PRIVATE-API-SMOKE-20261206-V1"
TITLE = "SCIENCE LAB private API verification"
UPLOAD = "https://youtube.googleapis.com/upload/youtube/v3/"
def require(ok, reason):
    if not ok: raise RuntimeError(reason)
def auth():
    secret = json.loads(os.environ["YOUTUBE_OAUTH_JSON"])
    token = request_json(TOKEN_URL, data={k:secret[k] for k in ("client_id","client_secret","refresh_token")} | {"grant_type":"refresh_token"})["access_token"]
    check_channel(token)
    return token
def all_items(token, endpoint, **params):
    seen = set()
    for _ in range(100):
        page = api(token, endpoint, **params)
        yield from page.get("items", [])
        next_page = page.get("nextPageToken")
        if not next_page: return
        require(next_page not in seen, "repeated pagination token")
        seen.add(next_page)
        params["pageToken"] = next_page
    raise RuntimeError("pagination safety limit")
def find_test(token):
    result = api(token, "channels", part="id,contentDetails", mine="true")
    items = result.get("items", [])
    require(len(items)==1 and items[0]["id"]==CHANNEL, "channel mismatch")
    playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    matches = []
    for item in all_items(token, "playlistItems", part="snippet,contentDetails", playlistId=playlist, maxResults=50):
        s = item["snippet"]
        if MARKER in s.get("description","") or s.get("title")==TITLE:
            matches.append(item["contentDetails"]["videoId"])
    require(len(matches)<=1, "duplicate private test found")
    return matches[0] if matches else None
def multipart(token, resource, params, metadata, media, mime):
    import secrets
    boundary = "sl"+secrets.token_hex(16)
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()+
            json.dumps(metadata,ensure_ascii=False).encode()+f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode()+
            media+f"\r\n--{boundary}--\r\n".encode())
    req=Request(UPLOAD+resource+"?"+urlencode(params|{"uploadType":"multipart"}),data=body,
                headers={"Authorization":"Bearer "+token,"Content-Type":"multipart/related; boundary="+boundary},method="POST")
    try:
        with urlopen(req, timeout=120) as response: return json.load(response)
    except HTTPError as exc:
        raise RuntimeError("Google write HTTP "+str(exc.code)) from None
def metadata():
    return {"snippet":{"title":TITLE,"description":MARKER+"; private technical test; never publish.","categoryId":"28","defaultLanguage":"en"},
            "status":{"privacyStatus":"private","selfDeclaredMadeForKids":False}}
def verify_private(token, vid):
    items=api(token,"videos",part="snippet,status",id=vid).get("items",[])
    require(len(items)==1,"video readback missing")
    v=items[0]
    require(v["id"]==vid and v["snippet"]["channelId"]==CHANNEL,"video owner mismatch")
    require(v["status"]["privacyStatus"]=="private" and not v["status"].get("publishAt"),"unexpected visibility")
    require(MARKER in v["snippet"]["description"],"test marker mismatch")
def smoke(path):
    token=auth()
    vid=find_test(token)
    if not vid:
        data=Path(path).read_bytes()
        require(0<len(data)<=2_000_000,"test media size outside gate")
        vid=multipart(token,"videos",{"part":"snippet,status","notifySubscribers":"false"},metadata(),data,"video/mp4")["id"]
    require(bool(re.fullmatch(r"[A-Za-z0-9_-]{11}",vid)),"invalid video identifier")
    verify_private(token,vid)
    print(json.dumps({"private_upload_verified":True,"private_visibility_verified":True,"public_upload":False}),flush=True)
    # Use a unique track name; no repeated insert when already present.
    tracks=api(token,"captions",part="snippet",videoId=vid).get("items",[])
    matched=[c for c in tracks if c["snippet"].get("name")==MARKER]
    require(len(matched)<=1,"duplicate test captions")
    if not matched:
        cid=multipart(token,"captions",{"part":"snippet"},{"snippet":{"videoId":vid,"language":"en","name":MARKER,"isDraft":True}},b"1\n00:00:00,000 --> 00:00:02,000\nSCIENCE LAB private test.\n","application/octet-stream")["id"]
    else: cid=matched[0]["id"]
    matched=[c for c in api(token,"captions",part="snippet",videoId=vid).get("items",[]) if c["snippet"].get("name")==MARKER]
    require(len(matched)==1 and matched[0]["id"]==cid and matched[0]["snippet"]["language"]=="en","caption readback mismatch")
    verify_private(token,vid)
    print(json.dumps({"caption_registration_verified":True,"caption_processing_status":matched[0]["snippet"].get("status"),"public_upload":False,"reply_write_verified":False}))
class Tests(unittest.TestCase):
    def test_private_metadata(self):
        m=metadata()
        self.assertEqual(m["status"]["privacyStatus"],"private")
        self.assertNotIn("publishAt",m["status"])
    def test_wrong_owner(self):
        with patch(__name__+".api",return_value={"items":[{"id":"abcdefghijk","snippet":{"channelId":"wrong"},"status":{"privacyStatus":"private"}}]}):
            with self.assertRaises(RuntimeError): verify_private("fake","abcdefghijk")
    def test_public_refused(self):
        with patch(__name__+".api",return_value={"items":[{"id":"abcdefghijk","snippet":{"channelId":CHANNEL},"status":{"privacyStatus":"public"}}]}):
            with self.assertRaises(RuntimeError): verify_private("fake","abcdefghijk")
    def test_existing_no_upload(self):
        with patch(__name__+".auth",return_value="fake"),patch(__name__+".find_test",return_value="abcdefghijk"),patch(__name__+".verify_private"),patch(__name__+".api",return_value={"items":[{"id":"caption","snippet":{"name":MARKER,"language":"en","status":"serving"}}]}),patch(__name__+".multipart") as write:
            smoke("unused")
            write.assert_not_called()
if __name__=="__main__":
    if len(sys.argv)==2 and sys.argv[1]=="selftest":
        unittest.main(argv=[sys.argv[0]])
    elif len(sys.argv)==3 and sys.argv[1]=="private-smoke":
        try: smoke(sys.argv[2])
        except Exception as exc:
            # Only allow known-safe messages; never print request data or traceback.
            msg=str(exc)
            print(msg if re.fullmatch(r"Google (?:write HTTP|HTTP status) [0-9]{3}",msg) else "Private smoke stopped; inspect channel and existing test before retry.")
            sys.exit(1)
    else: sys.exit(2)
