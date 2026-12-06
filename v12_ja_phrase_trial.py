"""V12 targeted Japanese phrase and interrogative audit. No publication."""
import copy,json,hashlib,subprocess,wave
from pathlib import Path
from v10_japanese_anime_preview import get,post
from v10_ja_pronunciation import spoken,verify_query
OUT=Path("v12-ja-phrasing")
ORIGINAL=["コインを五回投げて、すべて表が出たとします。","次は裏が出やすくなるのでしょうか？","公平なコインなら、次も表と裏が出る確率は同じです。"]
REVISED=["コインを五回投げたとします。","五回とも表が出ました。","次は裏が出やすくなるのでしょうか？","公平なコインなら、毎回の結果が独立している限り、次も表と裏が出る確率は同じです。"]
# Control question correction separately from phrase-boundary repair.
PROFILES=[("A-control",ORIGINAL,True,.28),("B-no-upspeak",ORIGINAL,False,.28),("C-short-boundary",ORIGINAL,False,.10),("D-spoken-script",REVISED,False,.15)]
SR=24000
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    OUT.mkdir(exist_ok=True)
    ids=[s["id"] for sp in get("speakers") if sp["name"]=="春日部つむぎ" for s in sp["styles"] if s["name"]=="ノーマル"]
    assert len(ids)==1
    sid=ids[0];rows=[]
    queries={}
    for text in set(ORIGINAL+REVISED):
        queries[text]=json.loads(post("audio_query",{"text":spoken(text),"speaker":sid}))
    for key,texts,upspeak,pause in PROFILES:
        clips=[];metrics=[]
        for i,text in enumerate(texts):
            q=copy.deepcopy(queries[text]);proof=verify_query(q,spoken(text))
            question=text.endswith("？")
            q.update(speedScale=.96,pitchScale=0,intonationScale=1.0,volumeScale=1.0,prePhonemeLength=.10,postPhonemeLength=.90 if question else .48,outputSamplingRate=SR,outputStereo=False)
            # Apply only to actual pauses predicted by the engine; never cut vowels.
            pauses=[]
            for ph in q["accent_phrases"]:
                if ph.get("pause_mora"):
                    before=ph["pause_mora"]["vowel_length"]
                    ph["pause_mora"]["vowel_length"]=pause*q["speedScale"]
                    pauses.append({"preceding_moras":"".join(m["text"] for m in ph["moras"]),"before":before,"after":ph["pause_mora"]["vowel_length"]})
            assert verify_query(q,spoken(text))["engine_moras"]==proof["engine_moras"]
            params={"speaker":sid,"enable_interrogative_upspeak":str(upspeak).lower()}
            p=OUT/f"{key}-{i:02}.wav"
            p.write_bytes(post("synthesis",params,json.dumps(q,ensure_ascii=False).encode()))
            with wave.open(str(p),"rb") as w:
                assert w.getframerate()==SR and w.getnchannels()==1 and w.getnframes()>0
                dur=w.getnframes()/SR
            clips.append(p)
            last=q["accent_phrases"][-1]["moras"][-1]
            metrics.append({"text":text,"question":question,"enable_interrogative_upspeak":upspeak,"query_last_mora":last,"phrase_pauses":pauses,"duration":dur,"sha256":sha(p),"pronunciation":proof})
        mp3=OUT/f"{key}.mp3";cmd=["ffmpeg","-v","error","-y"]
        for p in clips:cmd+=["-i",str(p)]
        cmd+=["-filter_complex",f"concat=n={len(clips)}:v=0:a=1,loudnorm=I=-18:TP=-2:LRA=7","-codec:a","libmp3lame","-b:a","128k",str(mp3)]
        subprocess.run(cmd,check=True)
        row={"profile":key,"mp3_sha256":sha(mp3),"sentences":metrics}
        rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    qa=next(x for x in rows[0]["sentences"] if x["question"])
    qb=next(x for x in rows[1]["sentences"] if x["question"])
    # The flag is the only difference for this identical question.
    delta=qa["duration"]-qb["duration"]
    assert qa["sha256"]!=qb["sha256"] and delta>0,("No measured upspeak effect",delta)
    report={"engine":get("version"),"speaker":"春日部つむぎ","credit":"VOICEVOX:春日部つむぎ","rows":rows,"same_question_duration_difference_seconds":delta,"question_flag_effect_verified":True,"listening_verified":False,"publication_allowed":False}
    (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
