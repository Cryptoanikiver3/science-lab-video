"""V10 production voice QA: synthesize all approved scene scripts, inspect actual audio.
Fail closed: machine QA is screening, not editorial or listening approval.
No publishing, no secrets, no paid API.
"""
import argparse, hashlib, json, math, re, subprocess, unicodedata, tempfile
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel
from opencc import OpenCC
from v10_japanese_anime_preview import get,post
from v10_ja_pronunciation import spoken, verify_query, RULE_VERSION
from video_engine_multilingual import make_voice,split_text,srt
from quality_multilingual import parse_srt
LANGS=("ja","en","zh","hi")
SR=48000
CFG=Path("episodes/coin-intuition-01.v10-audio.json")
EP=Path("episodes/coin-intuition-01.json")
TR=Path("episodes/coin-intuition-01.multilingual.json")
C=OpenCC("t2s")
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def write(p,obj):Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(s,lang):
    s=unicodedata.normalize("NFKC",s).casefold()
    if lang=="zh":s=C.convert(s)
    return "".join(c for c in s if unicodedata.category(c)[0] in "LMN")
def reading(s,lang):
    if lang!="ja":return norm(s,lang)
    from kanjize import number2kanji
    from pykakasi import kakasi
    def convert(m):
        v=m.group().replace(",","")
        if "." in v:
            a,b=v.split(".");return number2kanji(int(a))+"点"+"".join("零一二三四五六七八九"[int(x)] for x in b)
        return number2kanji(int(v))
    s=re.sub(r"[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?",convert,unicodedata.normalize("NFKC",s))
    s=s.replace("%","パーセント").replace("0","零")
    return norm("".join(x["hira"] for x in kakasi().convert(s)),lang)
def ff(args):return subprocess.run(["ffmpeg","-nostdin","-hide_banner","-y"]+args,check=True,capture_output=True,text=True)
def loudness(path):
    p=ff(["-i",str(path),"-af","loudnorm=I=-18:TP=-2:LRA=7:print_format=json","-f","null","-"])
    r=json.loads(p.stderr[p.stderr.rfind("{"):p.stderr.rfind("}")+1])
    return float(r["input_i"]),float(r["input_tp"])
def normalize(raw,out):
    ff(["-i",str(raw),"-af","loudnorm=I=-18:TP=-2:LRA=7","-ar",str(SR),"-ac","1","-c:a","pcm_s16le",str(out)])
def synth_ja(text,config,sid,tmp):
    parts=[];cues=[];offset=0
    for phrase in split_text(text):
        speech=spoken(phrase)
        q=json.loads(post("audio_query",{"text":speech,"speaker":sid}))
        proof=verify_query(q,speech)
        print(json.dumps({"pronunciation":proof,"source":phrase,"speech":speech},ensure_ascii=False),flush=True)
        for k in ("speedScale","pitchScale","intonationScale","volumeScale","prePhonemeLength","postPhonemeLength","outputSamplingRate","outputStereo"):q[k]=config[k]
        p=tmp/"phrase.wav";p.write_bytes(post("synthesis",{"speaker":sid},json.dumps(q,ensure_ascii=False).encode()))
        x,rate=sf.read(p,dtype="float32");assert rate==24000 and x.ndim==1 and len(x)>0 and np.isfinite(x).all()
        parts.append(x);end=offset+len(x)/rate;cues.append([offset,end,phrase]);offset=end
    raw=tmp/"raw.wav";sf.write(raw,np.concatenate(parts),24000,subtype="PCM_16")
    return raw,cues
def scene_audit(lang,out):
    cfg,ep,tr=map(read,(CFG,EP,TR));assert cfg["audio_languages"]==list(LANGS) and not cfg["publication"]
    texts=cfg["japanese_narration"] if lang=="ja" else tr["languages"][lang]["narration"]
    assert len(texts)==len(ep["scenes"])==16
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if lang=="ja":
        v=cfg["selected_japanese_voice"];assert v["owner_selected"] and v["speaker"]=="春日部つむぎ" and v["style"]=="ノーマル"
        ids=[s["id"] for sp in get("speakers") if sp["name"]==v["speaker"] for s in sp["styles"] if s["name"]==v["style"]];assert len(ids)==1
        engine=get("version");voice=v["speaker"];sid=ids[0]
    else:
        from kokoro import KPipeline
        v=cfg["voice_candidates"][lang];voice=v["preferred"];assert re.fullmatch(r"[azh]f_[a-z]+",voice)
        pipe=KPipeline(lang_code=v["lang_code"],repo_id=cfg["model"],device="cpu");engine=cfg["model"]
    model=WhisperModel("small",device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
    rows=[]
    for i,text in enumerate(texts):
        path=out/f"scene-{i:02}.wav"
        with tempfile.TemporaryDirectory() as t:
            t=Path(t)
            if lang=="ja":raw,cues=synth_ja(text,v,sid,t)
            else:
                raw=t/"speech.wav";_,cues=make_voice(pipe,text,voice,t/"raw.wav",raw)
            normalize(raw,path)
        x,sr=sf.read(path,dtype="float32");duration=len(x)/sr
        assert sr==SR and x.ndim==1 and np.isfinite(x).all() and duration>1
        assert abs(cues[-1][1]-duration)<.08
        assert norm("".join(c[2] for c in cues),lang)==norm(text,lang)
        peak=float(np.max(np.abs(x)));rms=float(np.sqrt(np.mean(x*x)));lu,tp=loudness(path)
        segments,_=model.transcribe(str(path),language=lang,task="transcribe",beam_size=5,condition_on_previous_text=False,vad_filter=False)
        actual=" ".join(seg.text for seg in segments)
        raw_score=SequenceMatcher(None,norm(text,lang),norm(actual,lang),autojunk=False).ratio()
        score=SequenceMatcher(None,reading(spoken(text) if lang=="ja" else text,lang),reading(actual,lang),autojunk=False).ratio()
        technical=bool(.01<peak<.99 and rms>.001 and -21<=lu<=-15 and tp<=-1)
        row={"scene":i,"reference":text,"recognized":actual,"raw_similarity":raw_score,"similarity":score,"duration":duration,"lufs":lu,"true_peak_dbtp":tp,"peak":peak,"rms":rms,"technical_pass":technical,"sha256":sha(path),"cues":cues}
        rows.append(row);print(json.dumps({k:v for k,v in row.items() if k!="cues"},ensure_ascii=False),flush=True)
    scores=[r["similarity"] for r in rows];mean=float(np.mean(scores));low=min(scores)
    report={"pronunciation_rule_version":RULE_VERSION if lang=="ja" else None,"language":lang,"voice":voice,"engine":engine,"config_sha256":sha(CFG),"episode_sha256":sha(EP),"translation_sha256":sha(TR),"asr_model":"faster-whisper small int8","asr_mean":mean,"asr_min":low,"technical_pass":all(r["technical_pass"] for r in rows),"asr_screen_pass":mean>=.90 and low>=.80,"needs_editorial_review":True,"listening_verified":False,"publish":False,"scenes":rows}
    write(out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="scenes"},ensure_ascii=False),flush=True)
def align(root,out):
    cfg,ep,tr=map(read,(CFG,EP,TR));root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    reports={l:read(root/l/"report.json") for l in LANGS}
    for l,r in reports.items():
        assert r["language"]==l and r["config_sha256"]==sha(CFG) and r["episode_sha256"]==sha(EP) and r["translation_sha256"]==sha(TR)
        assert [s["scene"] for s in r["scenes"]]==list(range(16))
    result={}
    for kind,indices in [("main",list(range(16))),("short",ep["short_indices"])]:
        audio={l:[] for l in LANGS};subs={l:[] for l in (*LANGS,"es")};times=[];n=0
        for i in indices:
            rows={l:reports[l]["scenes"][i] for l in LANGS}
            frames=math.ceil(max(r["duration"] for r in rows.values())*24+(.65+ep["scenes"][i][5])*24)
            size=frames*(SR//24);offset=n/SR
            for l,r in rows.items():
                path=root/l/f"scene-{i:02}.wav";assert sha(path)==r["sha256"]
                x,rate=sf.read(path,dtype="int16");assert rate==SR and len(x)<=size
                audio[l].append(np.pad(x,(0,size-len(x))))
                for a,b,txt in r["cues"]:
                    assert 0<=a<b<=r["duration"]+.08
                    subs[l].append((offset+a,offset+min(b,r["duration"]),txt))
            subs["es"].append((offset,offset+size/SR,tr["languages"]["es"]["narration"][i]))
            times.append({"scene":i,"start":offset,"end":(n+size)/SR,"speech_seconds":{l:r["duration"] for l,r in rows.items()}})
            n+=size
        duration=n/SR
        assert kind!="short" or duration<=180
        files={}
        for l in LANGS:
            p=out/f"{kind}.{l}.wav";sf.write(p,np.concatenate(audio[l]),SR,subtype="PCM_16")
            assert sf.info(p).frames==n
            # Validate exact scene samples, including identical speech in main/short.
            saved,_=sf.read(p,dtype="int16")
            assert np.array_equal(saved,np.concatenate(audio[l]))
            files[p.name]=sha(p)
        for l in subs:
            p=out/f"{kind}.{l}.srt";p.write_text(srt(subs[l]),encoding="utf-8")
            parsed=parse_srt(p,duration)
            expected="".join(reports[l]["scenes"][i]["reference"] if l in LANGS else tr["languages"]["es"]["narration"][i] for i in indices)
            assert norm("".join(x[2] for x in parsed),l)==norm(expected,l)
            files[p.name]=sha(p)
        result[kind]={"duration":duration,"scenes":times,"files":files}
    machine=all(r["technical_pass"] and r["asr_screen_pass"] for r in reports.values())
    write(out/"qa_manifest.json",{"schema":10,"episode":ep["id"],"config_sha256":sha(CFG),"audio_languages":list(LANGS),"subtitle_languages":[*LANGS,"es"],"media":result,"machine_screen_pass":machine,"scientific_editorial_review_verified":False,"full_listening_verified":False,"video_render_and_platform_verified":False,"publication_allowed":False,"status":"HOLD_REVIEW_REQUIRED" if machine else "HOLD_QA_FAILED","voice_reports":{l:{k:v for k,v in r.items() if k!="scenes"} for l,r in reports.items()}})
    print("MACHINE_SCREEN_PASS",machine,"PUBLICATION_ALLOWED",False,flush=True)
    if not machine:raise SystemExit(2)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["scene","align"]);p.add_argument("--language",choices=LANGS);p.add_argument("--out",required=True);p.add_argument("--root");a=p.parse_args()
    if a.mode=="scene":scene_audit(a.language,a.out)
    else:align(a.root,a.out)
