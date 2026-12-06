"""Research-informed Japanese narration audition, not a reproduction of cited papers.
Compare original wording/control, phrase-aware control, and spoken-language rewrite.
Measure actual acoustic F0 and silence. No publication or automatic adoption.
"""
import copy, hashlib, json, re, subprocess, wave
from pathlib import Path
import numpy as np
import parselmouth
from v10_japanese_anime_preview import get, post
from v10_ja_pronunciation import spoken, verify_query

OUT=Path("ja-research-prosody")
SOURCES=[
{"doi":"10.20697/jasj.50.6_433","topic":"syntax, focus and prosodic units"},
{"doi":"10.1587/transinf.2016AWI0004","topic":"context-dependent accent sandhi"},
{"doi":"10.1016/0167-6393(94)90007-8","topic":"prominence in Japanese read speech"},
{"url":"https://ken.ieice.org/ken/paper/202303011Csp/eng/","topic":"accent phrase boundary pitch movement"},
{"doi":"10.1587/transinf.2020EDP7104","topic":"phonetic and prosodic controls"}
]
# A/B lexical content held constant. C changes wording, not scientific claims.
A=[
"コインを五回投げて、すべて表が出たと想像してください。",
"公平なコインを独立に投げるなら、次に表が出る確率も、裏が出る確率も、五十パーセントです。",
"実は、公平なコインで、一回一回が独立なら、次も表と裏は半分ずつなんだよ。",
"なぜ、こんなに単純な答えが直感に反するのでしょうか？",
"表の割合の標準偏差は、零点五を試行回数の平方根で割った値です。",
"試行回数を百倍にすると、このばらつきの指標は十分の一になります。"
]
B=[
"コインを五回投げて、すべて表が出たと想像してください。",
"公平なコインを独立に投げるなら、次に表が出る確率も裏が出る確率も、五十パーセントです。",
"実は、公平なコインで一回一回が独立なら、次も表と裏は半分ずつなんだよ。",
"なぜこんなに単純な答えが、直感に反するのでしょうか？",
"表の割合の標準偏差は、零点五を試行回数の平方根で割った値です。",
"試行回数を百倍にすると、このばらつきの指標は十分の一になります。"
]
C=[
"コインを五回投げたら、五回とも表が出たとします。",
"公平なコインで、一回ずつの結果が独立しているなら、次に表が出る確率も裏が出る確率も五十パーセントです。",
"つまり、次も表と裏は半分ずつです。",
"どうして、直感とは違うのでしょうか？",
"表の割合がどれくらいばらつくのか。その指標が標準偏差です。",
"標準偏差は、零点五を試行回数の平方根で割った値です。",
"試行回数が百倍になると、標準偏差は十分の一になります。"
]
PROFILES={"A":A,"B":B,"C":C}
def strip(s):return re.sub(r"[\s、。！？?！]","",s)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def phonemes(q):
    return [(m["text"],m["consonant"],m["vowel"]) for ph in q["accent_phrases"] for m in ph["moras"]]
def controls(q,text,mode):
    q=copy.deepcopy(q)
    q.update(speedScale=.96,pitchScale=0,volumeScale=1.0,intonationScale=1.05 if mode=="A" else .98,
             prePhonemeLength=.15,postPhonemeLength=.2,outputSamplingRate=24000,outputStereo=False)
    # These ranges are design hypotheses, NOT empirical recommendations from papers.
    pauses=[];endings=[]
    if mode!="A":
        for ph in q["accent_phrases"]:
            p=ph.get("pause_mora")
            if p:
                old=p["vowel_length"];p["vowel_length"]=min(.26,max(.12,old))
                pauses.append([old,p["vowel_length"]])
        # Restrict shortening to the specific user-reported sentence-final particle.
        # Do not shorten lexical long vowels, questions, or every sentence mechanically.
        if text.endswith("なんだよ。"):
            m=q["accent_phrases"][-1]["moras"][-1]
            assert m["text"]=="ヨ" and m["vowel"]=="o"
            old=m["vowel_length"];m["vowel_length"]=min(old,max(.065,old*.82))
            endings.append([old,m["vowel_length"]])
    return q,{"pause_edits_seconds":pauses,"ending_edits_seconds":endings}
def acoustic(p):
    sound=parselmouth.Sound(str(p))
    pitch=sound.to_pitch(time_step=.01,pitch_floor=100,pitch_ceiling=650)
    hz=pitch.selected_array["frequency"];t=pitch.xs();v=hz>0
    assert v.sum()>5
    f=hz[v];times=t[v];last=f[times>=times[-1]-.20]
    # Diagnostic only: voiced F0 is not a direct estimate of naturalness.
    db=sound.to_intensity(minimum_pitch=100,time_step=.01)
    power=db.values.ravel()
    # Relative intensity threshold, not a phonetic segmentation.
    silence=float(np.mean(power<np.percentile(power,95)-30))
    return {"duration_seconds":float(sound.duration),"f0_median_hz":float(np.median(f)),
            "f0_10_90_span_semitones":float(12*np.log2(np.percentile(f,90)/np.percentile(f,10))),
            "last_200ms_voiced_f0_median":float(np.median(last)),
            "low_intensity_frame_fraction":silence,"voiced_frame_fraction":float(v.mean())}
def main():
    assert [strip(t) for t in A]==[strip(t) for t in B]
    OUT.mkdir(exist_ok=True)
    ids=[s["id"] for sp in get("speakers") if sp["name"]=="春日部つむぎ" for s in sp["styles"] if s["name"]=="ノーマル"];assert len(ids)==1
    sid=ids[0];reports=[]
    for profile,texts in PROFILES.items():
        paths=[];rows=[]
        for i,text in enumerate(texts):
            speech=spoken(text)
            original=json.loads(post("audio_query",{"text":speech,"speaker":sid}))
            q,edits=controls(original,text,profile)
            assert phonemes(q)==phonemes(original)
            proof=verify_query(q,speech)
            path=OUT/f"{profile}-{i:02}.wav"
            path.write_bytes(post("synthesis",{"speaker":sid,"enable_interrogative_upspeak":"true" if text.endswith(("？","?")) else "false"},json.dumps(q,ensure_ascii=False).encode()))
            with wave.open(str(path),"rb") as w:assert w.getframerate()==24000 and w.getnchannels()==1 and w.getnframes()>0
            queryfile=OUT/f"{profile}-{i:02}.json";queryfile.write_text(json.dumps(q,ensure_ascii=False,indent=2),encoding="utf-8")
            row={"text":text,"spoken":speech,"query_sha256":sha(queryfile),"audio_sha256":sha(path),"pronunciation":proof,"edits":edits,"acoustics":acoustic(path)}
            rows.append(row);paths.append(path);print(json.dumps({"profile":profile,"index":i,**row},ensure_ascii=False),flush=True)
        target=OUT/f"{profile}.mp3";cmd=["ffmpeg","-v","error","-y"]
        for p in paths:cmd+=["-i",str(p)]
        cmd+=["-filter_complex",f"concat=n={len(paths)}:v=0:a=1,loudnorm=I=-18:TP=-2:LRA=7","-codec:a","libmp3lame","-b:a","128k",str(target)]
        subprocess.run(cmd,check=True)
        reports.append({"profile":profile,"mp3_sha256":sha(target),"rows":rows})
    result={"speaker":"春日部つむぎ","credit":"VOICEVOX:春日部つむぎ","sources":SOURCES,"engine_version":get("version"),"profiles":reports,"experiment":"A/B same lexical content; C rewrite; B combines punctuation and controls, not isolated causal effects","naturalness_verified":False,"publication_allowed":False,"owner_listening_required":True}
    (OUT/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("RESEARCH_AUDITION_COMPLETE",flush=True)
if __name__=="__main__":main()
