"""Four-channel OAuth routing gate. Read-only; never publish or upload."""
import json,os,re,unittest,sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch

LANGS=("ja","en","zh","es")
JA="UCinr8S7D1m0nYoUAnCxj13A"
SECRET_NAMES={"ja":"YOUTUBE_OAUTH_JSON","en":"YOUTUBE_OAUTH_EN_JSON","zh":"YOUTUBE_OAUTH_ZH_JSON","es":"YOUTUBE_OAUTH_ES_JSON"}
def require(ok,msg):
    if not ok:raise ValueError(msg)
def valid_id(v):return isinstance(v,str) and re.fullmatch(r"UC[A-Za-z0-9_-]{22}",v) is not None
def request(url,data=None,token=None):
    headers={"Accept":"application/json"}
    if data is not None:headers["Content-Type"]="application/x-www-form-urlencoded";data=urlencode(data).encode()
    if token:headers["Authorization"]="Bearer "+token
    try:
        with urlopen(Request(url,data=data,headers=headers),timeout=25) as r:
            return json.load(r)
    except HTTPError as e:raise RuntimeError("HTTP_"+str(e.code)) from None
def mine(token):
    return request("https://youtube.googleapis.com/youtube/v3/channels?part=id&mine=true&maxResults=50",token=token)
def authenticate(lang,raw):
    require(lang in LANGS,"unknown_language")
    secret=json.loads(raw)
    expected=JA if lang=="ja" else secret.get("channel_id")
    require(valid_id(expected),"missing_expected_channel_id")
    require(lang=="ja" or expected!=JA,"cannot_reuse_japanese_channel")
    keys=("client_id","client_secret","refresh_token")
    require(all(isinstance(secret.get(k),str) and secret[k] for k in keys),"invalid_oauth_fields")
    payload={k:secret[k] for k in keys}
    payload["grant_type"]="refresh_token"
    token=request("https://oauth2.googleapis.com/token",data=payload)["access_token"]
    response=mine(token)
    require(not response.get("nextPageToken") and [x.get("id") for x in response.get("items",[])]==[expected],"unexpected_authenticated_channel")
    return expected,token
def audit(env):
    rows={}
    for l in LANGS:
        raw=env.get(SECRET_NAMES[l],"")
        if not raw:
            rows[l]={"state":"NEEDS_OWNER_OAUTH","verified":False};continue
        try:
            channel,_=authenticate(l,raw)
            rows[l]={"state":"VERIFIED_READ_ONLY","verified":True,"channel_id":channel}
        except Exception as e:
            allowed={"missing_expected_channel_id","cannot_reuse_japanese_channel","invalid_oauth_fields","unexpected_authenticated_channel"}
            msg=str(e)
            rows[l]={"state":"BLOCKED","verified":False,"reason":msg if msg in allowed or re.fullmatch(r"HTTP_[0-9]{3}",msg) else "invalid_config_or_network"}
    for l in LANGS:
        c=rows[l].get("channel_id")
        if c and sum(r.get("channel_id")==c for r in rows.values())>1:
            rows[l].update(state="DUPLICATE_CHANNEL_BLOCKED",verified=False)
    return {"event":"FOUR_CHANNEL_OAUTH_AUDIT","channels":rows,"verified_count":sum(r["verified"] for r in rows.values()),"all_channels_verified":all(r["verified"] for r in rows.values()),"upload_verified":False,"public_release":False}
class Tests(unittest.TestCase):
    def raw(self,id=None):
        return json.dumps({"client_id":"test","client_secret":"test","refresh_token":"test","channel_id":id})
    def test_missing(self):self.assertEqual(audit({})["verified_count"],0)
    def test_ja(self):
        with patch(__name__+".request",return_value={"access_token":"test"}),patch(__name__+".mine",return_value={"items":[{"id":JA}]}):
            self.assertTrue(audit({SECRET_NAMES["ja"]:self.raw()})["channels"]["ja"]["verified"])
    def test_wrong(self):
        with patch(__name__+".request",return_value={"access_token":"test"}),patch(__name__+".mine",return_value={"items":[{"id":JA}]}):
            self.assertFalse(audit({SECRET_NAMES["en"]:self.raw("UC"+"e"*22)})["channels"]["en"]["verified"])
    def test_ja_not_reused(self):
        with patch(__name__+".request") as r:
            self.assertFalse(audit({SECRET_NAMES["en"]:self.raw(JA)})["channels"]["en"]["verified"]);r.assert_not_called()
    def test_duplicate(self):
        cid="UC"+"x"*22
        with patch(__name__+".request",return_value={"access_token":"test"}),patch(__name__+".mine",return_value={"items":[{"id":cid}]}):
            a=audit({SECRET_NAMES[l]:self.raw(cid) for l in ("zh","es")})
            self.assertEqual(a["verified_count"],0)
            self.assertEqual(a["channels"]["zh"]["state"],"DUPLICATE_CHANNEL_BLOCKED")
            self.assertEqual(a["channels"]["es"]["state"],"DUPLICATE_CHANNEL_BLOCKED")
    def test_ambiguous(self):
        with patch(__name__+".request",return_value={"access_token":"test"}),patch(__name__+".mine",return_value={"items":[{"id":JA}],"nextPageToken":"x"}):
            self.assertFalse(audit({SECRET_NAMES["ja"]:self.raw()})["channels"]["ja"]["verified"])
    def test_all(self):
        ids=dict(zip(LANGS,[JA,"UC"+"e"*22,"UC"+"z"*22,"UC"+"s"*22]))
        with patch(__name__+".request",return_value={"access_token":"test"}),patch(__name__+".mine",side_effect=[{"items":[{"id":ids[l]}]} for l in LANGS]):
            self.assertEqual(audit({SECRET_NAMES[l]:self.raw(ids[l]) for l in LANGS})["verified_count"],4)
    def test_no_secret_output(self):
        r=audit({SECRET_NAMES["en"]:"sensitive-invalid-json"})
        self.assertNotIn("sensitive",json.dumps(r))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="selftest":unittest.main(argv=[sys.argv[0]])
    else:
        report=audit(os.environ)
        print(json.dumps(report),flush=True)
        Path("four-channel-oauth-report.json").write_text(json.dumps(report,indent=2))
