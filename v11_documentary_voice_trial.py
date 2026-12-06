"""Research-informed documentary narration trial; no publication."""
import json,copy,hashlib,subprocess,wave,random
from pathlib import Path
from v10_japanese_anime_preview import get,post
from v10_ja_pronunciation import spoken,verify_query
OUT=Path("documentary-trial")
# Natural spoken script, retaining the same scientific propositions.
TEXTS=[
"コインを五回投げて、すべて表が出たとします。次は、裏が出やすくなるのでしょうか？",
"公平なコインで、毎回の結果が独立しているなら、答えは変わりません。表と裏が出る確率は、どちらも五十パーセントです。",
"では、十回投げた場合を考えましょう。表がちょうど五回出る並びは、二百五十二通り。理論上の確率は、およそ二十四点六パーセントです。",
"試行回数が増えると、表の割合は二分の一に近づきます。これが、大数の法則です。"
]
# Factorial comparison within voice: original prosody vs phrase-aware pause plan.
VOICES=["春日部つむぎ","青山龍星","雀松朱司","麒ヶ島宗麟"]
PROFILES={"baseline":None,"documentary":{"comma":.30,"sentence":.85},"research-pause":{"comma":.30,"sentence":1.20}}
SOURCES=["https://www.jstage.jst.go.jp/article/jasj/50/6/50_KJ00001456955/_article/-char/ja/","https://doi.org/10.24467/onseikenkyu.19.3_37","https://doi.org/10.60274/asjsc.SC-2025-33"]
def main():
    OUT.mkdir(exist_ok=True);speakers=get("speakers");rows=[]
    for voice in VOICES:
        ids=[s["id"] for sp in speakers if sp["name"]==voice for s in sp["styles"] if s["name"]=="ノーマル"]
        assert len(ids)==1,(voice,ids)
        sid=ids[0]
        for profile,plan in PROFILES.items():
            key=f"v{VOICES.index(voice)+1}-{profile}";paths=[];metrics=[]
            for i,text in enumerate(TEXTS):
                speech=spoken(text);q=json.loads(post("audio_query",{"text":speech,"speaker":sid}))
                proof=verify_query(q,speech)
                # Do not flatten lexical accent or stretch words. Adjust only existing phrase pauses.
                q.update(speedScale=.96,pitchScale=0,volumeScale=1.,prePhonemeLength=.10,postPhonemeLength=.20,outputSamplingRate=24000,outputStereo=False)
                if plan:
                    q["intonationScale"]=1.0
                    q["postPhonemeLength"]=plan["sentence"]-.10 if i<len(TEXTS)-1 else .20
                    for phrase in q["accent_phrases"]:
                        if phrase.get("pause_mora"):
                            phrase["pause_mora"]["vowel_length"]=plan["comma"]*q["speedScale"]
                p=OUT/f"{key}-{i}.wav"
                p.write_bytes(post("synthesis",{"speaker":sid},json.dumps(q,ensure_ascii=False).encode()))
                with wave.open(str(p),"rb") as w:
                    assert w.getframerate()==24000 and w.getnchannels()==1 and w.getnframes()>0
                    duration=w.getnframes()/24000
                paths.append(p);metrics.append({"scene":i,"duration":duration,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"pronunciation":proof,"accent_phrases":q["accent_phrases"],"post_pause_setting":q["postPhonemeLength"]})
            target=OUT/f"{key}.mp3";cmd=["ffmpeg","-v","error","-y"]
            for p in paths:cmd+=["-i",str(p)]
            cmd+=["-filter_complex",f"concat=n={len(paths)}:v=0:a=1,loudnorm=I=-18:TP=-2:LRA=7","-codec:a","libmp3lame","-b:a","128k",str(target)]
            subprocess.run(cmd,check=True)
            rows.append({"key":key,"voice":voice,"style":"ノーマル","profile":profile,"credit":"VOICEVOX:"+voice,"mp3_sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"metrics":metrics})
            print(key,voice,profile,flush=True)
    # Randomized labels for a listening comparison; not a verified blinded human experiment.
    order=list(range(len(rows)));random.Random(20261206).shuffle(order)
    for i,j in enumerate(order):
        rows[j]["review_label"]=f"sample-{i+1:02}"
        (OUT/(rows[j]["key"]+".mp3")).rename(OUT/(rows[j]["review_label"]+".mp3"))
    (OUT/"report.json").write_text(json.dumps({"sources":SOURCES,"script":TEXTS,"rows":rows,"rating_dimensions":["naturalness","clarity","rhythm","trust","listening_fatigue"],"listening_verified":False,"publication_allowed":False},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
