"""Reconcile existing private tests by immutable returned IDs. Never re-upload."""
import json,os,re,time,sys
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
import global_private_write as g
import four_channel_oauth as auth
IDS={"en":"uk5238SRn4I","zh":"Dp8bmSGBwRU","es":"EKf-3aYRqsQ"}
def captions(lang,t,v):
    return [x for x in g.get("captions",t,part="snippet",videoId=v).get("items",[]) if x["snippet"].get("name")==g.marker(lang)]
def check(lang):
    v=IDS[lang];r={"video_id":v,"private_upload_verified":False,"caption_verified":False,"public":False}
    try:
        _,t=g.fixed_auth(lang,os.environ.get(auth.SECRET_NAMES[lang],""))
        for attempt in range(4):
            try:r["processing_status"]=g.verify(lang,t,v);break
            except ValueError as e:
                if str(e)!="MISSING_READBACK" or attempt==3:raise
                time.sleep(5)
        r["private_upload_verified"]=True
        # EN never reached caption insertion in the previous run. ES already attempted it.
        m=captions(lang,t,v)
        if not m and lang=="en":
            g.multipart(t,"captions",{"part":"snippet"},{"snippet":{"videoId":v,"language":lang,"name":g.marker(lang),"isDraft":True}},("1\n00:00:00,000 --> 00:00:02,000\n"+g.LABEL[lang]+"\n").encode(),"application/octet-stream")
        for attempt in range(4):
            m=captions(lang,t,v)
            if m:break
            if attempt<3:time.sleep(5)
        g.require(len(m)==1 and m[0]["snippet"]["language"]==lang,"CAPTION_MISMATCH")
        r.update(caption_verified=True,caption_status=m[0]["snippet"].get("status"))
        r["processing_status"]=g.verify(lang,t,v)
    except Exception as e:r["error"]=g.safe_error(e)
    return r
def live():
    out={}
    try:_,t=g.fixed_auth("ja",os.environ.get(auth.SECRET_NAMES["ja"],""))
    except Exception as e:return {"identity_error":g.safe_error(e)}
    for p in ("liveBroadcasts","liveStreams"):
        try:
            url="https://youtube.googleapis.com/youtube/v3/"+p+"?"+urlencode({"part":"id,status","mine":"true","maxResults":50})
            with urlopen(Request(url,headers={"Authorization":"Bearer "+t}),timeout=20) as f:d=json.load(f)
            out[p]={"read_verified":True,"count":len(d.get("items",[])),"more_pages":bool(d.get("nextPageToken"))}
        except HTTPError as e:
            try:reasons=[x.get("reason","") for x in json.load(e).get("error",{}).get("errors",[])]
            except Exception:reasons=[]
            allowed={"liveStreamingNotEnabled","livePermissionBlocked","insufficientPermissions","forbidden","quotaExceeded","userRequestsExceedRateLimit","accessNotConfigured","insufficientLivePermissions","youtubeSignupRequired"}
            out[p]={"read_verified":False,"http":e.code,"reasons":[s for s in reasons if s in allowed]}
        except Exception:out[p]={"read_verified":False,"error":"UNVERIFIED"}
    return out
if __name__=="__main__":
    report={"event":"GLOBAL_PRIVATE_RECONCILIATION","channels":{l:check(l) for l in IDS},"youtube_live":live(),"video_uploads":0}
    print(json.dumps(report),flush=True)
    Path("global-private-reconciliation.json").write_text(json.dumps(report,indent=2))
