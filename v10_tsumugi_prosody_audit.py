"""A/B test Tsumugi prosody; preserve phonemes, adjust final vowel only in declarative clauses.
No publication or automatic promotion."""
import json,copy,hashlib,subprocess,wave,re
from pathlib import Path
from v10_japanese_anime_preview import get,post
from v10_ja_pronunciation import spoken,verify_query
OUT=Path("tsumugi-prosody")
TEXTS=[
"実は、公平なコインで、一回一回が独立なら、次も表と裏は半分ずつなんだよ。",
"過去の結果が次の確率を変えることはありません。",
"なぜ、こんなに単純な答えが直感に反するのでしょうか？",
"これは大数の法則と関係しています。",
"さあ、一緒に科学で確かめてみよう！"
]
PROFILES={"A-original":(1.05,1.0),"B-natural":(.95,.85),"C-crisp":(.90,.75)}
def tune(q,text,profile):
    q=copy.deepcopy(q)
    intonation,ratio=PROFILES[profile]
    q.update(speedScale=.96,pitchScale=0,intonationScale=intonation,volumeScale=1.0,prePhonemeLength=.15,postPhonemeLength=.2,outputSamplingRate=24000,outputStereo=False)
    last=q["accent_phrases"][-1]["moras"][-1]
    before=last["vowel_length"]
    # Only shorten the final vowel of declarative sentences. Leave questions,
    # exclamations, vowel identity, and phoneme sequence unchanged.
    eligible=text.rstrip().endswith("。") and last["vowel"] in ("a","i","u","e","o")
    if eligible and ratio<1:
        last["vowel_length"]=min(before,max(.065,before*ratio))
    return q,{"ending":last["text"],"eligible":eligible,"before_seconds":before,"after_seconds":last["vowel_length"]}
def main():
    OUT.mkdir(exist_ok=True)
    ids=[s["id"] for sp in get("speakers") if sp["name"]=="春日部つむぎ" for s in sp["styles"] if s["name"]=="ノーマル"];assert len(ids)==1
    sid=ids[0];rows=[]
    queries=[json.loads(post("audio_query",{"text":spoken(t),"speaker":sid})) for t in TEXTS]
    for profile in PROFILES:
        paths=[];metrics=[]
        for i,(text,original) in enumerate(zip(TEXTS,queries)):
            q,m=tune(original,text,profile)
            a=verify_query(original,spoken(text));b=verify_query(q,spoken(text));assert a["engine_moras"]==b["engine_moras"]
            assert m["after_seconds"]<=m["before_seconds"]
            p=OUT/f"{profile}-{i}.wav";p.write_bytes(post("synthesis",{"speaker":sid},json.dumps(q,ensure_ascii=False).encode()))
            with wave.open(str(p),"rb") as w:
                assert w.getframerate()==24000 and w.getnchannels()==1 and w.getnframes()>0
            paths.append(p);metrics.append({"text":text,**m,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
        # Combine same passages with brief existing engine pauses; no time stretching.
        target=OUT/f"{profile}.mp3"
        cmd=["ffmpeg","-v","error","-y"]
        for p in paths:cmd+=["-i",str(p)]
        cmd+=["-filter_complex",f'concat=n={len(paths)}:v=0:a=1,loudnorm=I=-18:TP=-2:LRA=7',"-codec:a","libmp3lame","-b:a","128k",str(target)]
        subprocess.run(cmd,check=True)
        row={"profile":profile,"intonationScale":PROFILES[profile][0],"ending_ratio":PROFILES[profile][1],"mp3_sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"metrics":metrics}
        rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    (OUT/"report.json").write_text(json.dumps({"speaker":"春日部つむぎ","credit":"VOICEVOX:春日部つむぎ","profiles":rows,"listening_verified":False,"publication_allowed":False},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
