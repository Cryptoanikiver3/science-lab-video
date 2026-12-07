"""Read-only audit of Google's public YouTube v3 Discovery schema.
No OAuth token, channel data, writes or undocumented endpoints.
Candidate detection is advisory; human review of official docs required.
"""
import hashlib,json,urllib.request,datetime
URL="https://www.googleapis.com/discovery/v1/apis/youtube/v3/rest"
def methods(resources,prefix=""):
    for name,resource in sorted(resources.items()):
        path=prefix+name
        for key,m in sorted(resource.get("methods",{}).items()):
            yield path+"."+key,m
        yield from methods(resource.get("resources",{}),path+".")
def audit(d):
    if d.get("name")!="youtube" or d.get("version")!="v3":
        raise ValueError("unexpected discovery schema")
    ms=dict(methods(d["resources"]))
    for k in ("videos.insert","videos.update","captions.insert"):
        if k not in ms: raise ValueError("incomplete schema")
    terms=("audio","dub","soundtrack","localiz")
    candidates=[]
    for k,m in ms.items():
        if m.get("httpMethod") not in ("POST","PUT","PATCH"): continue
        if any(t in k.lower() for t in terms) or any(t in str(m.get("path","")).lower() for t in ("audio","dub")):
            candidates.append({"method":k,"path":m.get("path"),"httpMethod":m.get("httpMethod")})
    # Also surface changes to writable video request schemas. Fields alone do not prove support.
    v=d.get("schemas",{}).get("Video",{}).get("properties",{})
    return {"method_count":len(ms),"revision":d.get("revision"),"candidate_write_methods":candidates,
            "video_audio_related_fields":[k for k in v if any(t in k.lower() for t in terms)],
            "video_insert_request":ms["videos.insert"].get("request"),"video_update_request":ms["videos.update"].get("request"),
            "audio_upload_verified":False,"public_video_modified":False,
            "verdict":"REVIEW_OFFICIAL_DOCS" if candidates else "NO_EXPLICIT_AUDIO_WRITE_METHOD_FOUND"}
def main():
    with urllib.request.urlopen(URL,timeout=25) as r:
        if r.geturl()!=URL: raise ValueError("unexpected redirect")
        raw=r.read(8_000_001)
    if len(raw)>8_000_000: raise ValueError("schema size")
    result=audit(json.loads(raw))
    result.update(event="YOUTUBE_AUDIO_DISCOVERY_AUDIT",source=URL,sha256=hashlib.sha256(raw).hexdigest(),observed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    print(json.dumps(result,sort_keys=True))
    with open("youtube-audio-api-audit.json","w") as f:json.dump(result,f,indent=2)
if __name__=="__main__":main()
