"""Read-only source integrity and pacing screen for the five-language review.
Never uploads a video or claims listening quality. A 3-second threshold is an
editorial screening heuristic, not a scientific standard or an approval.
"""
import json,hashlib,io,wave,argparse
from pathlib import Path
LANGS=("ja","en","zh","hi","es")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def wav_seconds(p):
    with wave.open(str(p),"rb") as w:
        require((w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getcomptype())==(48000,1,2,"NONE"),"invalid WAV format")
        return w.getnframes()/48000
def audit(root,ja):
    m=json.loads((root/"aligned_manifest.json").read_text())
    q=json.loads((ja/"report.json").read_text())
    require(m["episode_id"]=="coin-intuition-01" and m["schema_version"]==9 and m["publish"] is False,"unexpected V9 source")
    require(q["technical_pass"] is True and q["asr_screen_pass"] is True and q["publication_allowed"] is False and q["language"]=="ja","unexpected Japanese QA")
    scenes={s["scene"]:s for s in q["scenes"]}
    require(set(scenes)==set(range(16)),"Japanese scene count")
    for i,s in scenes.items():
        p=ja/f"scene-{i:02}.wav"
        require(sha(p)==s["sha256"] and abs(wav_seconds(p)-s["duration"])<.001,"Japanese source mismatch")
    out={}
    for kind in ("main","short"):
        metric=m["metrics"][kind]; ts=metric["scene_timings"]; count=16 if kind=="main" else 2
        require(len(ts)==count and sha(root/(kind+".mp4"))==metric["master"]["sha256"],"video source mismatch")
        prev=0
        for t in ts:
            require(abs(t["start"]-prev)<.001 and t["end"]>t["start"],"timeline discontinuity")
            prev=t["end"]
        row={}
        for lang in LANGS:
            if lang!="ja":
                p=root/(kind+"."+lang+".wav")
                require(sha(p)==metric["audio"][lang]["sha256"] and abs(wav_seconds(p)-prev)<.002,"source audio mismatch")
            pads=[round(t["end"]-t["start"]-(scenes[t["scene"]]["duration"] if lang=="ja" else t["speech_seconds"][lang]),6) for t in ts]
            require(min(pads)>=0,"speech exceeds scene")
            row[lang]={"max_padding_seconds":max(pads),"scenes_over_3s":sum(p>3 for p in pads),"scene_padding_seconds":pads}
        out[kind]=row
    return {"event":"FIVE_LANGUAGE_SOURCE_AUDIT_PASS","sources_verified":True,"language_count":5,"sections":out,"threshold_seconds":3,"threshold_is_editorial_heuristic":True,"pacing_screen_pass":all(x["scenes_over_3s"]==0 for k in out.values() for x in k.values()),"intro_integration_verified":False,"listening_verified":False,"platform_registration_verified":False,"publication_allowed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--ja",type=Path,required=True);a=p.parse_args()
    r=audit(a.root,a.ja);print(json.dumps(r,ensure_ascii=False),flush=True)
    Path("five-language-source-audit.json").write_text(json.dumps(r,ensure_ascii=False,indent=2))
