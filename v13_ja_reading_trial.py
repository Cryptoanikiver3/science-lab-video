"""V13: explicitly verify readings of 次 and topic particle, and preserve revised script.
Trial only; no production changes or publication."""
import copy,json,hashlib,subprocess,wave
from pathlib import Path
from v10_japanese_anime_preview import get,post
from v10_ja_pronunciation import spoken,verify_query
OUT=Path("v13-ja-reading")
SCRIPT=["コインを五回投げたとします。","五回とも表が出ました。","次は、裏が出やすくなるのでしょうか？","公平なコインなら、毎回の結果が独立している限り、次も表と裏が出る確率は同じです。"]
def speech_text(text):
    # Speech input only, captions preserve standard written Japanese.
    return spoken(text).replace("次は、","つぎわ、").replace("次は","つぎわ、").replace("次も","つぎも")
def check(q,speech):
    proof=verify_query(q,speech)
    mora=proof["engine_moras"]
    if "つぎわ、うらが" in speech:
        assert "ツギワウラガ" in mora, mora
        boundaries=["".join(m["text"] for m in p["moras"]) for p in q["accent_phrases"] if p.get("pause_mora")]
        assert any(x.endswith("ツギワ") for x in boundaries),boundaries
    if "つぎも" in speech:assert "ツギモ" in mora,mora
    assert "ジハウラ" not in mora and "ツギハウラ" not in mora,mora
    return proof
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    assert speech_text(SCRIPT[2])=="つぎわ、うらが出やすくなるのでしょうか？"
    OUT.mkdir(exist_ok=True)
    ids=[s["id"] for sp in get("speakers") if sp["name"]=="春日部つむぎ" for s in sp["styles"] if s["name"]=="ノーマル"];assert len(ids)==1
    sid=ids[0];results=[]
    for key,target in [("E",.10),("F",.18)]:
        paths=[];rows=[]
        for i,text in enumerate(SCRIPT):
            speech=speech_text(text)
            q=json.loads(post("audio_query",{"text":speech,"speaker":sid}))
            proof=check(q,speech)
            question=text.endswith("？")
            q.update(speedScale=.96,pitchScale=0,intonationScale=1.0,volumeScale=1.0,prePhonemeLength=.10,postPhonemeLength=.90 if question else .48,outputSamplingRate=24000,outputStereo=False)
            pauses=[]
            for p in q["accent_phrases"]:
                if p.get("pause_mora"):
                    boundary="".join(m["text"] for m in p["moras"])
                    p["pause_mora"]["vowel_length"]=(target if boundary.endswith("ツギワ") else .10)*q["speedScale"]
                    pauses.append({"preceding_moras":boundary,"query_pause_seconds":p["pause_mora"]["vowel_length"]})
            check(q,speech)
            wav=OUT/f"{key}-{i}.wav"
            wav.write_bytes(post("synthesis",{"speaker":sid,"enable_interrogative_upspeak":"false"},json.dumps(q,ensure_ascii=False).encode()))
            with wave.open(str(wav),"rb") as w:
                assert w.getnchannels()==1 and w.getframerate()==24000 and w.getnframes()>0
                duration=w.getnframes()/24000
            paths.append(wav);rows.append({"text":text,"speech_input":speech,"moras":proof["engine_moras"],"pauses":pauses,"duration":duration,"sha256":sha(wav)})
        mp3=OUT/f"{key}.mp3";cmd=["ffmpeg","-v","error","-y"]
        for p in paths:cmd+=["-i",str(p)]
        cmd+=["-filter_complex",f"concat=n={len(paths)}:v=0:a=1,loudnorm=I=-18:TP=-2:LRA=7","-codec:a","libmp3lame","-b:a","128k",str(mp3)]
        subprocess.run(cmd,check=True)
        row={"profile":key,"target_pause_after_tsugiwa":target,"mp3_sha256":sha(mp3),"sentences":rows}
        results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    (OUT/"report.json").write_text(json.dumps({"rows":results,"engine":get("version"),"speaker":"春日部つむぎ","credit":"VOICEVOX:春日部つむぎ","old_engine_moras":"ジハウラガ","listening_verified":False,"publication_allowed":False},ensure_ascii=False,indent=2),encoding="utf-8")
if __name__=="__main__":main()
