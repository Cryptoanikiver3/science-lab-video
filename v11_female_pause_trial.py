"""Controlled female narration pause trial. No publication or external writes."""
import json, re, wave, math, hashlib, subprocess, array
from pathlib import Path
from v10_japanese_anime_preview import get,post
from v10_ja_pronunciation import spoken,verify_query
OUT=Path("female-pause-trial")
# All profiles use exactly the same script and lexical accents.
# Boundary categories apply to the pause AFTER each sentence.
LINES=[
("コインを五回投げて、すべて表が出たとします。","ordinary"),
("次は裏が出やすくなるのでしょうか？","question"),
("公平なコインで、毎回の結果が独立しているなら、答えは変わりません。","ordinary"),
("表と裏が出る確率は、どちらも五十パーセントです。","transition"),
("では、十回投げた場合を考えましょう。","ordinary"),
("表がちょうど五回出る並びは、二百五十二通りです。","ordinary"),
("理論上の確率は、およそ二十四点六パーセントです。","transition"),
("試行回数が増えると、表の割合は二分の一に近づきます。","ordinary"),
("これが、大数の法則です。","end")
]
PROFILES={
"A":{"comma":.30,"ordinary":1.20,"question":1.20,"transition":1.20},
"B":{"comma":.22,"ordinary":.50,"question":.95,"transition":.80},
"C":{"comma":.28,"ordinary":.75,"question":1.25,"transition":1.00}
}
SR=24000
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def pcm(p):
    with wave.open(str(p),"rb") as w:
        assert w.getframerate()==SR and w.getnchannels()==1 and w.getsampwidth()==2
        x=array.array("h");x.frombytes(w.readframes(w.getnframes()));return x
def quiet_edges(x):
    # RMS detector only estimates near-silent margins, not linguistic boundaries.
    step=SR//100;threshold=32768*10**(-45/20)
    active=[]
    for i in range(0,len(x),step):
        b=x[i:i+step]
        if b and math.sqrt(sum(v*v for v in b)/len(b))>=threshold:active.append(i)
    assert active,"silent segment"
    return active[0],max(0,len(x)-min(len(x),active[-1]+step))
def main():
    OUT.mkdir(exist_ok=True);speakers=get("speakers")
    ids=[s["id"] for sp in speakers if sp["name"]=="春日部つむぎ" for s in sp["styles"] if s["name"]=="ノーマル"]
    assert len(ids)==1
    sid=ids[0]
    queries=[json.loads(post("audio_query",{"text":spoken(t),"speaker":sid})) for t,_ in LINES]
    reports=[]
    for key,plan in PROFILES.items():
        clips=[];rows=[]
        for i,((text,kind),q0) in enumerate(zip(LINES,queries)):
            q=json.loads(json.dumps(q0));proof=verify_query(q,spoken(text))
            q.update(speedScale=.96,pitchScale=0,intonationScale=1.0,volumeScale=1.0,prePhonemeLength=.10,postPhonemeLength=.10,outputSamplingRate=SR,outputStereo=False)
            for phrase in q["accent_phrases"]:
                if phrase.get("pause_mora"):
                    phrase["pause_mora"]["vowel_length"]=plan["comma"]*q["speedScale"]
            assert verify_query(q,spoken(text))["engine_moras"]==proof["engine_moras"]
            p=OUT/f"{key}-{i:02}.wav"
            p.write_bytes(post("synthesis",{"speaker":sid},json.dumps(q,ensure_ascii=False).encode()))
            x=pcm(p);lead,tail=quiet_edges(x);clips.append((x,lead,tail))
            rows.append({"text":text,"boundary":kind,"sha256":sha(p),"lead_estimate":lead/SR,"tail_estimate":tail/SR})
        joined=array.array("h");gaps=[]
        for i,(x,lead,tail) in enumerate(clips):
            joined.extend(x)
            if i+1<len(clips):
                goal=plan[LINES[i][1]];next_lead=clips[i+1][1]
                padding=max(0,round(goal*SR)-tail-next_lead)
                joined.extend(array.array("h",[0])*padding)
                estimate=(tail+padding+next_lead)/SR
                gaps.append({"after_sentence":i+1,"target_seconds":goal,"inserted_seconds":padding/SR,"estimated_gap_seconds":estimate,"within_60ms":abs(estimate-goal)<=.06})
        wav=OUT/f"{key}.wav"
        with wave.open(str(wav),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR);w.writeframes(joined.tobytes())
        mp3=OUT/f"{key}.mp3"
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(wav),"-af","loudnorm=I=-18:TP=-2:LRA=7","-codec:a","libmp3lame","-b:a","128k",str(mp3)],check=True)
        row={"profile":key,"settings":plan,"speaker":"春日部つむぎ","speedScale":.96,"pitchScale":0,"intonationScale":1.0,"duration":len(joined)/SR,"gaps":gaps,"sentences":rows,"mp3_sha256":sha(mp3),"gap_screen_pass":all(g["within_60ms"] for g in gaps)}
        reports.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    (OUT/"report.json").write_text(json.dumps({"profiles":reports,"measurement":"pre-normalization RMS silence estimate, 10ms windows, -45 dBFS; not a perceptual assessment","listening_verified":False,"publication_allowed":False,"credit":"VOICEVOX:春日部つむぎ"},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
