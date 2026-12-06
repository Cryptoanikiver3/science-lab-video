"""Offline adaptive narration acceptance. No KICK keys, no publishing.
Generate bounded, topic-specific voice clips before the experiment; choose only from current observations.
"""
import argparse, array, hashlib, json, math, random, subprocess, urllib.request, urllib.parse, wave
from pathlib import Path

RATE=24000
PHRASES={
 "intro":"公平で独立なコイン投げを、コンピューターで模擬します。",
 "near":"現時点では、おもての割合は理論値に近い範囲です。",
 "high":"現時点では、おもての割合が理論値より上に振れています。",
 "low":"現時点では、おもての割合が理論値より下に振れています。",
 "caution":"偶然のばらつきがあるため、この結果だけで仕組みの違いは断定できません。",
 "end":"同じ乱数列で集計し直し、結果の一致を確認しました。"
}
def decision(n,h):
    if not isinstance(n,int) or not isinstance(h,int) or n<1 or not 0<=h<=n:raise ValueError("Bad counts")
    # Descriptive band, not a sequential hypothesis test.
    delta=2*h-n
    return "near" if delta*delta<=4*n else ("high" if delta>0 else "low")
def check():
    cases=[(100,50,"near"),(100,60,"near"),(100,40,"near"),(100,61,"high"),(100,39,"low"),(32000,15964,"near"),(10000,5200,"high"),(10000,4800,"low")]
    for n,h,want in cases:assert decision(n,h)==want
    for n,h in [(0,0),(10,-1),(10,11)]:
        try:decision(n,h)
        except ValueError:continue
        raise AssertionError("bad counts accepted")
    return len(cases)+3
def request(path,params=None,body=None,post=False):
    url="http://127.0.0.1:50021/"+path
    if params:url+="?"+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,data=body,headers={"Content-Type":"application/json"},method="POST" if post else "GET")
    with urllib.request.urlopen(req,timeout=30) as r:return r.read()
def wavread(path):
    with wave.open(str(path),"rb") as f:
        assert (f.getframerate(),f.getnchannels(),f.getsampwidth())==(RATE,1,2)
        x=array.array("h");x.frombytes(f.readframes(f.getnframes()))
    return x
def wavwrite(path,x):
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,RATE,0,"NONE","not compressed"));f.writeframes(x.tobytes())
def bank(out):
    version=json.loads(request("version"))
    assert version=="0.26.2",version
    speakers=json.loads(request("speakers"))
    ids=[s["id"] for p in speakers if p["name"]=="春日部つむぎ" for s in p["styles"] if s["name"]=="ノーマル"]
    assert len(ids)==1
    report={}
    for key,phrase in PHRASES.items():
        q=json.loads(request("audio_query",{"text":phrase,"speaker":ids[0]},post=True))
        moras="".join(m["text"] for p in q["accent_phrases"] for m in p["moras"])
        assert moras and moras.count("オモテ")==phrase.count("おもて"),(key,moras)
        q.update(speedScale=.96,pitchScale=0,intonationScale=1.0,volumeScale=1.0,prePhonemeLength=.10,postPhonemeLength=.48,outputSamplingRate=RATE,outputStereo=False)
        for p in q["accent_phrases"]:
            if p.get("pause_mora"):p["pause_mora"]["vowel_length"]=.096
        p=out/(key+".wav")
        p.write_bytes(request("synthesis",{"speaker":ids[0],"enable_interrogative_upspeak":"false"},json.dumps(q,ensure_ascii=False).encode(),post=True))
        x=wavread(p);assert len(x)>1440 and max(abs(v) for v in x[-1440:])<=32
        x=x[:-1440];assert 0.5<len(x)/RATE<12 and 1000<max(abs(v) for v in x)<32767
        wavwrite(p,x)
        report[key]={"text":phrase,"moras":moras,"seconds":len(x)/RATE,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
    return report
def simulate(out,seed,report):
    import live
    rng=random.Random(seed);h=0;history=[];events=[]
    audio=array.array("h",[0])*(60*RATE)
    def place(key,start,n=None,h=None):
        p=out/(key+".wav");assert hashlib.sha256(p.read_bytes()).hexdigest()==report[key]["sha256"]
        x=wavread(p);a=start*RATE;b=a+len(x);assert b<=len(audio) and not any(audio[a:b])
        audio[a:b]=x;events.append({"start":start,"clip":key,"n":n,"heads":h})
    place("intro",0)
    frames=out/"frames.rgb"
    with frames.open("wb") as f:
        for i in range(1,61):
            h+=sum(rng.getrandbits(32).bit_count() for _ in range(1000));n=i*32000;history.append(100*h/n)
            verified=i==60 and live.replay(seed,i)==h
            if i==60:assert verified
            if i==15:place(decision(n,h),15,n,h)
            if i==30:place("caution",30,n,h)
            if i==45:place(decision(n,h),45,n,h)
            # The final replay verification is only known at second 60; do not claim it earlier.
            f.write(live.frame(n,h,history,i,60,"offline",verified))
    wavwrite(out/"adaptive.wav",audio)
    cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","1280x720","-r","1","-i",str(frames),"-i",str(out/"adaptive.wav"),"-vf","fps=30","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac","-b:a","96k","-t","60",str(out/"adaptive.mp4")]
    subprocess.run(cmd,check=True,timeout=120);frames.unlink()
    p=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(out/"adaptive.mp4")],timeout=10))
    v=next(s for s in p["streams"] if s["codec_type"]=="video");a=next(s for s in p["streams"] if s["codec_type"]=="audio")
    assert (v["width"],v["height"],v["avg_frame_rate"],int(v["nb_frames"]),a["codec_name"])==(1280,720,"30/1",1800,"aac")
    assert abs(float(p["format"]["duration"])-60)<.15
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out/"adaptive.mp4"),"-f","null","-"],check=True,timeout=60)
    return {"seed":seed,"trials":n,"heads":h,"tails":n-h,"replay_match":verified,"events":events}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");p.add_argument("--out",type=Path,default=Path("adaptive-review"));a=p.parse_args()
    count=check();print(json.dumps({"decision_cases_pass":count}),flush=True)
    if not a.check:
        a.out.mkdir(parents=True,exist_ok=True);r=bank(a.out)
        s=simulate(a.out,20261207,r)
        audit={"decision_cases_pass":count,"voice":"VOICEVOX:春日部つむぎ","engine":"0.26.2","clips":r,"experiment":s,"human_listening_verified":False,"live_audio_integration_verified":False,"publication_allowed":False}
        (a.out/"report.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2))
        print(json.dumps(audit,ensure_ascii=False),flush=True)
