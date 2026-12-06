"""Audit the exact V9 studio package and stage privately, never publish."""
import argparse, hashlib, json, re, sys, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlsplit
from urllib.error import HTTPError, URLError
from http.client import HTTPException
import socket
import numpy as np
import soundfile as sf
import quality_multilingual as q
from youtube_oauth_probe import CHANNEL, api
from youtube_private_write_check import auth, all_items, require, multipart, UPLOAD

LANGS=("en","es","zh","hi")
SUBS=LANGS+("ja",)
KINDS=("main","short")
RUN="47603914856"
RERUN="47629944875"
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify_package(root,inputs,reports):
    ep=q.read("episodes/coin-intuition-01.json")
    cfg=q.read("episodes/coin-intuition-01.multilingual.json")
    m=q.read(root/"aligned_manifest.json")
    require(m["schema_version"]==9 and m["episode_id"]==ep["id"] and m["technical_pass"] is True and m["publish"] is False,"manifest invalid")
    require(m["shared_scene_timeline"] is True and m["language_count"]==4,"timeline invalid")
    scores={}
    originals={}
    pcm={}
    for l in LANGS:
        d=inputs/l; om=q.read(d/"manifest.json"); old=q.read(d/"quality_audit.json")
        require(om["language"]==old["language"]==l,"language mismatch")
        require(om["source_episode_sha256"]==sha("episodes/coin-intuition-01.json") and om["translation_sha256"]==sha("episodes/coin-intuition-01.multilingual.json"),"source changed")
        require(sha(d/"main.mp4")==om["metrics"]["main"]["sha256"]==old["media"]["main"]["sha256"]==m["quality_reports"][l]["media"]["main"]["sha256"],"source media mismatch")
        require(old["technical_pass"] is True,"source technical gate failed")
        if l in ("zh","hi"):
            new=q.read(reports/l/"independent_asr_audit.json")
            require(new["language"]==l and new["input_sha256"]==om["metrics"]["main"]["sha256"] and new["screen_pass"] is True,"new ASR evidence mismatch")
            mean,low=new["new_mean"],new["new_min"]
        else:
            mean,low=old["asr_mean_similarity"],old["asr_min_similarity"]
        require(mean>=.8 and low>=.5,"ASR quality threshold failed")
        scores[l]={"mean":mean,"min":low}
        originals[l]=om
        pcm[l]=q.pcm(d/"main.mp4")
    files={}
    for k in KINDS:
        x=m["metrics"][k]; ids=list(range(len(ep["scenes"]))) if k=="main" else ep["short_indices"]
        master=root/(k+".mp4")
        metric=q.b.verify(master,(1920,1080) if k=="main" else (1080,1920),1,86400 if k=="main" else 180)
        require(metric==x["master"],"master digest or media properties differ")
        duration=metric["duration"];files[master.name]=sha(master)
        times=x["scene_timings"];require([t["scene"] for t in times]==ids,"scene sequence mismatch")
        offset=0
        for t in times:
            require(abs(t["start"]-offset)<.001 and t["end"]>t["start"],"timeline discontinuity")
            offset=t["end"]
        require(abs(duration-offset)<1,"master timeline mismatch")
        for l in LANGS:
            wav=root/(k+"."+l+".wav"); info=sf.info(wav); samples,sr=sf.read(wav,dtype="float32")
            require(sr==48000 and info.channels==1 and abs(info.duration-offset)<.002,"audio duration mismatch")
            require(sha(wav)==x["audio"][l]["sha256"] and np.isfinite(samples).all(),"audio hash invalid")
            # Independent comparison with pre-alignment decoded source for each scene.
            at=0
            for t in times:
                i=t["scene"]; orig=originals[l]["scene_timings"][i]; n=round((t["end"]-t["start"])*sr)
                src=pcm[l][round(orig["main_start"]*sr):round((orig["main_start"]+orig["speech_seconds"])*sr)]
                dst=samples[at:at+len(src)]
                require(len(src)>0 and len(dst)==len(src) and float(np.max(np.abs(src-dst)))<.001,"aligned speech differs from audited input")
                require(float(np.max(np.abs(src)))>.005,"silent scene")
                require(np.max(np.abs(samples[at+len(src):at+n]),initial=0)<.001,"unexpected padding sound")
                at+=n
            require(abs(at-len(samples))<=1,"aligned sample count mismatch")
            files[wav.name]=sha(wav)
        for l in SUBS:
            p=root/(k+"."+l+".srt"); cues=q.parse_srt(p,duration)
            expected=[ep["scenes"][i][4] if l=="ja" else cfg["languages"][l]["narration"][i] for i in ids]
            require("".join(q.norm(c[2]) for c in cues)=="".join(q.norm(t) for t in expected),"subtitle coverage mismatch")
            files[p.name]=sha(p)
    report={"source_run":RUN,"independent_asr_run":RERUN,"episode":ep["id"],"audio_asr":scores,"files":files,"file_count":len(files),"package_verified":True,"human_listening_verified":False,"platform_audio_registration_verified":False,"public_release":False}
    return report

def inventory(token):
    c=api(token,"channels",part="id,contentDetails",mine="true").get("items",[])
    require(len(c)==1 and c[0]["id"]==CHANNEL,"channel mismatch")
    pl=c[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids=list(dict.fromkeys(x["contentDetails"]["videoId"] for x in all_items(token,"playlistItems",part="contentDetails",playlistId=pl,maxResults=50)))
    out=[]
    for start in range(0,len(ids),50):
        group=ids[start:start+50]
        got=api(token,"videos",part="snippet,status",id=",".join(group)).get("items",[])
        require({x["id"] for x in got}==set(group),"incomplete inventory")
        require(all(x["snippet"]["channelId"]==CHANNEL for x in got),"ownership mismatch")
        out.extend(got)
    return out
def find_asset(videos,marker,tag):
    matches=[v for v in videos if marker in v["snippet"].get("description","").splitlines()]
    require(len(matches)<=1,"duplicate asset")
    conflicts=[v for v in videos if tag in v["snippet"].get("description","").splitlines() and v not in matches]
    require(not conflicts,"episode already staged with different digest")
    if not matches:return None
    v=matches[0]
    require(v["status"]["privacyStatus"]=="private" and not v["status"].get("publishAt"),"existing asset not unscheduled private")
    return v["id"]
def upload_location(value):
    require(isinstance(value,str) and bool(value),"upload session header missing")
    u=urlsplit(value)
    require(u.scheme=="https" and u.hostname in ("www.googleapis.com","youtube.googleapis.com") and not u.username and not u.password and u.port in (None,443) and u.path=="/upload/youtube/v3/videos" and not u.fragment,"unsafe upload URL")
    return value
def resumable_video(token,path,metadata):
    size=path.stat().st_size
    require(0<size<200_000_000,"media size outside gate")
    require(metadata.get("status",{}).get("privacyStatus")=="private" and "publishAt" not in metadata["status"],"private upload gate")
    # For modest files use the same multipart protocol as the proven smoke test.
    # Do not attempt a second upload following an uncertain write.
    if size<=20_000_000:
        print(json.dumps({"transport":"multipart","bytes":size,"phase":"video_insert"}),flush=True)
        return multipart(token,"videos",{"part":"snippet,status","notifySubscribers":"false"},metadata,path.read_bytes(),"video/mp4")["id"]
    print(json.dumps({"transport":"resumable","bytes":size,"phase":"session_init"}),flush=True)
    endpoint="https://www.googleapis.com/upload/youtube/v3/videos?"+urlencode({"part":"snippet,status","uploadType":"resumable","notifySubscribers":"false"})
    req=Request(endpoint,data=json.dumps(metadata,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json; charset=UTF-8","X-Upload-Content-Type":"video/mp4","X-Upload-Content-Length":str(size)},method="POST")
    try:
        with urlopen(req,timeout=30) as r: location=upload_location(r.headers.get("Location"))
        print(json.dumps({"phase":"session_initialized"}),flush=True)
        req=Request(location,data=path.read_bytes(),headers={"Authorization":"Bearer "+token,"Content-Type":"video/mp4","Content-Length":str(size)},method="PUT")
        with urlopen(req,timeout=180) as r:return json.load(r)["id"]
    except HTTPError as e:raise RuntimeError("Google video HTTP "+str(e.code)) from None
def private_video(token,vid,marker):
    v=api(token,"videos",part="snippet,status",id=vid).get("items",[])
    require(len(v)==1 and v[0]["snippet"]["channelId"]==CHANNEL and v[0]["id"]==vid,"video readback failed")
    v=v[0];require(v["status"]["privacyStatus"]=="private" and not v["status"].get("publishAt") and marker in v["snippet"]["description"].splitlines(),"private video verification failed")
    return v
def stage(root,report):
    require(report.get("package_verified") is True and report.get("public_release") is False and report["file_count"]==20,"package gate closed")
    for p,h in report["files"].items():
        require(re.fullmatch(r"(main|short)(\.(en|es|zh|hi|ja))?\.(mp4|wav|srt)",p) is not None and sha(root/p)==h,"asset changed after audit")
    ep=q.read("episodes/coin-intuition-01.json")
    print(json.dumps({"phase":"auth"}),flush=True)
    token=auth()
    result={}
    for k in KINDS:
        asset=root/(k+".mp4");marker="SL-"+report["files"][asset.name];tag="SCIENCE-LAB-V9-"+ep["id"]+"-"+k
        print(json.dumps({"kind":k,"phase":"inventory"}),flush=True)
        vid=find_asset(inventory(token),marker,tag)
        print(json.dumps({"kind":k,"phase":"inventory_reconciled","existing":bool(vid)}),flush=True)
        if not vid:
            title=ep["title"]+(" #Shorts" if k=="short" else "")
            desc="公平・独立なコインを仮定したコンピューター模擬実験と確率の科学。実物測定ではありません。\n参考論文: "+ep["source"]["authors"]+" ("+str(ep["source"]["year"])+"), "+ep["source"]["title"]+" "+ep["source"]["url"]+"\n"+tag+"\n"+marker
            meta={"snippet":{"title":title,"description":desc,"categoryId":"28","defaultLanguage":"ja","defaultAudioLanguage":"en"},"status":{"privacyStatus":"private","selfDeclaredMadeForKids":False}}
            vid=resumable_video(token,asset,meta)
        require(re.fullmatch(r"[A-Za-z0-9_-]{11}",vid) is not None,"invalid video ID")
        private_video(token,vid,marker)
        print(json.dumps({"kind":k,"phase":"private_video_verified"}),flush=True)
        states={}
        for l in SUBS:
            print(json.dumps({"kind":k,"language":l,"phase":"caption_reconcile"}),flush=True)
            name="SCIENCE LAB "+l+" "+report["files"][k+"."+l+".srt"][:12]
            tracks=api(token,"captions",part="snippet",videoId=vid).get("items",[])
            matching=[c for c in tracks if c["snippet"].get("name")==name and c["snippet"].get("language")==l]
            require(len(matching)<=1,"duplicate caption")
            if not matching:
                require(not any(c["snippet"].get("name")==name for c in tracks),"caption language mismatch")
                cid=multipart(token,"captions",{"part":"snippet"},{"snippet":{"videoId":vid,"language":l,"name":name,"isDraft":False}},(root/(k+"."+l+".srt")).read_bytes(),"application/octet-stream")["id"]
            else:cid=matching[0]["id"]
            seen=[c for c in api(token,"captions",part="snippet",videoId=vid).get("items",[]) if c["id"]==cid]
            require(len(seen)==1 and seen[0]["snippet"]["language"]==l and seen[0]["snippet"]["name"]==name and seen[0]["snippet"].get("isDraft") is False,"caption readback mismatch")
            states[l]=seen[0]["snippet"]["status"]
        v=private_video(token,vid,marker)
        result[k]={"private_verified":True,"caption_count":len(states),"caption_statuses":states,"upload_status":v["status"].get("uploadStatus"),"audio_registration_verified":False,"scheduled":False}
        print(json.dumps({"kind":k,**result[k]},ensure_ascii=False),flush=True)
    return result
class Tests(unittest.TestCase):
    def test_upload_location(self):
        self.assertEqual(upload_location("https://www.googleapis.com/upload/youtube/v3/videos?upload_id=test"),"https://www.googleapis.com/upload/youtube/v3/videos?upload_id=test")
        for url in (None,"https://evil.example/upload/youtube/v3/videos","http://www.googleapis.com/upload/youtube/v3/videos","https://www.googleapis.com/other","https://www.googleapis.com:444/upload/youtube/v3/videos"):
            with self.assertRaises(RuntimeError):upload_location(url)
    def test_private_gate(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            p=Path(d)/"test.mp4";p.write_bytes(b"test")
            with patch(__name__+".multipart") as send:
                with self.assertRaises(RuntimeError):resumable_video("fake",p,{"status":{"privacyStatus":"public"}})
                send.assert_not_called()
                send.return_value={"id":"abcdefghijk"}
                self.assertEqual(resumable_video("fake",p,{"status":{"privacyStatus":"private"}}),"abcdefghijk")
                send.assert_called_once()

    def test_new(self):self.assertIsNone(find_asset([],"SL-a","tag"))
    def test_dedupe(self):
        v={"id":"id","snippet":{"description":"tag\nSL-a"},"status":{"privacyStatus":"private"}}
        self.assertEqual(find_asset([v],"SL-a","tag"),"id")
        with self.assertRaises(RuntimeError):find_asset([v,v],"SL-a","tag")
        with self.assertRaises(RuntimeError):find_asset([v],"SL-b","tag")
    def test_refuse_public(self):
        v={"id":"id","snippet":{"description":"SL-a"},"status":{"privacyStatus":"public"}}
        with self.assertRaises(RuntimeError):find_asset([v],"SL-a","tag")
    def test_fail_closed(self):
        with patch(__name__+".auth") as a:
            with self.assertRaises(RuntimeError):stage(Path("."),{"package_verified":False})
            a.assert_not_called()
if __name__=="__main__":
    if sys.argv[1:]==["selftest"]:unittest.main(argv=[sys.argv[0]])
    else:
        a=argparse.ArgumentParser();a.add_argument("mode",choices=["audit","stage"]);a.add_argument("--root",required=True,type=Path);a.add_argument("--inputs",type=Path);a.add_argument("--reports",type=Path);a.add_argument("--record",required=True,type=Path);v=a.parse_args()
        try:
            if v.mode=="audit":
                report=verify_package(v.root,v.inputs,v.reports)
                v.record.write_text(json.dumps(report,indent=2))
                print(json.dumps(report,ensure_ascii=False),flush=True)
            else:
                report=q.read(v.record)
                print(json.dumps({"staging":stage(v.root,report),"public_release":False}),flush=True)
        except Exception as e:
            msg=str(e)
            # Only audit runs on non-secret media may print diagnostic details.
            safe_messages={"upload session header missing","unsafe upload URL","media size outside gate","private upload gate","package gate closed","asset changed after audit","channel mismatch","incomplete inventory","ownership mismatch","duplicate asset","episode already staged with different digest","existing asset not unscheduled private","video readback failed","private video verification failed","invalid video ID","duplicate caption","caption language mismatch","caption readback mismatch","repeated pagination token","pagination safety limit"}
            if v.mode=="audit": print(msg[:300])
            elif msg in safe_messages or re.fullmatch(r"Google (?:write|video) HTTP [0-9]{3}",msg): print(json.dumps({"safe_error":msg}),flush=True)
            else: print(json.dumps({"error_type":type(e).__name__,"error":"Private staging stopped safely; verify existing assets before retry."}),flush=True)
            sys.exit(1)
