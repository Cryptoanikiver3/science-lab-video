"""Owner-authorized retirement of positively identified coin uploads only."""
import os,json,re,datetime,hashlib
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
from four_channel_operations_audit import EXPECTED,fixed_auth,get,safe_error,BASE
from four_channel_oauth import SECRET_NAMES

def is_coin(v):
    # Exact episode-specific marker used by prior V9 publication worker.
    return any(re.fullmatch(r"SCIENCE-LAB-V9-coin-intuition-01-[A-Za-z0-9_-]{1,160}",s.strip()) for s in v.get("snippet",{}).get("description","").splitlines())

def inventory(channel,token):
    c=get("channels",token,part="id,contentDetails",mine="true")
    assert not c.get("nextPageToken") and [x["id"] for x in c["items"]]==[channel]
    pl=c["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids=[];page=None;seen=set()
    for _ in range(10):
        args=dict(part="contentDetails",playlistId=pl,maxResults=50)
        if page:args["pageToken"]=page
        r=get("playlistItems",token,**args)
        ids.extend(x["contentDetails"]["videoId"] for x in r["items"])
        page=r.get("nextPageToken")
        if not page:break
        assert page not in seen
        seen.add(page)
    assert not page and len(ids)==len(set(ids))
    out=[]
    for i in range(0,len(ids),50):
        group=ids[i:i+50]
        r=get("videos",token,part="snippet,status",id=",".join(group))
        assert not r.get("nextPageToken") and {x["id"] for x in r["items"]}==set(group)
        assert all(x["snippet"]["channelId"]==channel for x in r["items"])
        out.extend(r["items"])
    return out

def delete_one(token,vid):
    assert re.fullmatch(r"[A-Za-z0-9_-]{11}",vid)
    req=Request(BASE+"videos?"+urlencode({"id":vid}),method="DELETE",headers={"Authorization":"Bearer "+token})
    try:
        with urlopen(req,timeout=25) as r:
            assert r.status==204
    except HTTPError as e:raise RuntimeError("HTTP_"+str(e.code)) from None

def run(lang):
    channel,token=fixed_auth(lang,os.environ[SECRET_NAMES[lang]])
    before=inventory(channel,token)
    candidates=[v for v in before if is_coin(v)]
    assert len(candidates)<=8
    accepted=[];errors=[]
    for v in candidates:
        vid=v["id"]
        fresh=get("videos",token,part="snippet,status",id=vid)["items"]
        if len(fresh)!=1 or fresh[0]["id"]!=vid or fresh[0]["snippet"]["channelId"]!=channel or not is_coin(fresh[0]):
            errors.append("RECHECK_MISMATCH");continue
        try:delete_one(token,vid);accepted.append(vid)
        except Exception as e:errors.append(safe_error(e))
    gone=0
    for vid in accepted:
        if not get("videos",token,part="id",id=vid)["items"]:gone+=1
    after=inventory(channel,token)
    unrelated={v["id"] for v in before if not is_coin(v)}
    preserved=unrelated.issubset({v["id"] for v in after})
    return dict(before=len(before),matched=len(candidates),delete_204=len(accepted),absent_readback=gone,remaining_marked=sum(is_coin(v) for v in after),remaining_unmatched=sum(not is_coin(v) for v in after),unrelated_preserved=preserved,errors=errors)

if __name__=="__main__":
    assert is_coin({"snippet":{"description":"SCIENCE-LAB-V9-coin-intuition-01-ja-main"}})
    assert not is_coin({"snippet":{"description":"SCIENCE-LAB-V9-mmt-01-ja-main"}})
    assert not is_coin({"snippet":{"description":"text SCIENCE-LAB-V9-coin-intuition-01-ja-main"}})
    result={}
    for lang in EXPECTED:
        try:result[lang]=run(lang)
        except Exception as e:result[lang]={"verified":False,"error":safe_error(e)}
    print("COIN_RETIRE_V1 "+json.dumps(result),flush=True)
