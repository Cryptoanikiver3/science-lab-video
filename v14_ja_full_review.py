"""Owner-approved H style, full Japanese QA only. No publication."""
import json,re,hashlib,tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
import v10_voice_quality_gate as qa
from v13_ja_reading_trial import speech_text,check
from v10_japanese_anime_preview import post
CFG=Path("episodes/coin-intuition-01.v14-audio.json")
def input_text(text):
    # Explicit contextual readings; fail closed on unreviewed occurrences of 次.
    t=speech_text(text).replace("次に","つぎに").replace("次の","つぎの")
    assert "次" not in t,t
    return t
def synth(text,config,sid,tmp):
    parts=[];cues=[];offset=0
    phrases=[x.strip() for x in re.findall(r"[^。！？!?]+[。！？!?]?",text) if x.strip()]
    assert qa.norm("".join(phrases),"ja")==qa.norm(text,"ja")
    for i,phrase in enumerate(phrases):
        speech=input_text(phrase);q=json.loads(post("audio_query",{"text":speech,"speaker":sid}));proof=check(q,speech)
        moras=proof["engine_moras"]
        for s,kana in [("つぎに","ツギニ"),("つぎの","ツギノ"),("つぎも","ツギモ"),("つぎわ","ツギワ")]:
            assert moras.count(kana)>=speech.count(s),(speech,moras,kana)
        question=phrase.endswith(("？","?"))
        q.update(speedScale=.96,pitchScale=0,intonationScale=1.0,volumeScale=1.0,prePhonemeLength=.10,postPhonemeLength=.90 if question else .48,outputSamplingRate=24000,outputStereo=False)
        for p in q["accent_phrases"]:
            if p.get("pause_mora"):p["pause_mora"]["vowel_length"]=.096
        check(q,speech)
        path=tmp/f"phrase-{i:02}.wav";path.write_bytes(post("synthesis",{"speaker":sid,"enable_interrogative_upspeak":"false"},json.dumps(q,ensure_ascii=False).encode()))
        x,rate=sf.read(path,dtype="int16");assert rate==24000 and x.ndim==1 and len(x)>1440
        trim=1440 if phrase.endswith("。") else 0
        if trim:
            # Only remove a quiet tail; never delete speech if the guard fails.
            tail=x[-trim:].astype(np.float64);assert np.max(np.abs(tail))<=32,("nonquiet tail",phrase,float(np.max(np.abs(tail))))
            x=x[:-trim]
        end=offset+len(x)/rate;cues.append([offset,end,phrase]);offset=end;parts.append(x)
        print(json.dumps({"phrase":phrase,"speech":speech,"moras":moras,"trim_samples":trim,"trim_seconds":trim/rate,"question_upspeak":False},ensure_ascii=False),flush=True)
    raw=tmp/"raw.wav";sf.write(raw,np.concatenate(parts),24000,subtype="PCM_16")
    return raw,cues
def main():
    qa.CFG=CFG;qa.synth_ja=synth
    cfg=qa.read(CFG);assert cfg["selected_japanese_voice"]["owner_approved_sample"]=="V14 H" and not cfg["publication"]
    for t in cfg["japanese_narration"]:input_text(t)
    out=Path("v14-ja-full");qa.scene_audit("ja",out)
    p=out/"report.json";r=qa.read(p);r.update(owner_approved_sample="V14 H",owner_approved_sample_sha256=cfg["selected_japanese_voice"]["owner_approved_sample_sha256"],pronunciation_rule_version="coin-ja-H-v14",full_listening_verified=False,publication_allowed=False)
    qa.write(p,r)
    # Review-only concatenation, not final video timeline.
    paths=[out/f"scene-{i:02}.wav" for i in range(16)]
    for p,s in zip(paths,r["scenes"]):assert qa.sha(p)==s["sha256"]
    xs=[sf.read(p,dtype="int16")[0] for p in paths]
    sf.write(out/"review.wav",np.concatenate(xs),48000,subtype="PCM_16")
    qa.ff(["-i",str(out/"review.wav"),"-codec:a","libmp3lame","-b:a","128k",str(out/"review.mp3")])
    r["review_mp3_sha256"]=qa.sha(out/"review.mp3");qa.write(out/"report.json",r)
    print(json.dumps({"machine_pass":r["technical_pass"] and r["asr_screen_pass"],"review_mp3_sha256":r["review_mp3_sha256"],"publication_allowed":False},ensure_ascii=False),flush=True)
    if not (r["technical_pass"] and r["asr_screen_pass"]):raise SystemExit(2)
if __name__=="__main__":main()
