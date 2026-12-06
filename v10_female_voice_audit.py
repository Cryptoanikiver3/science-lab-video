"""V10 female narrator comparisons. No video or platform writes."""
import argparse,json,re,unicodedata,hashlib
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
import soundfile as sf
from opencc import OpenCC
from faster_whisper import WhisperModel
from kokoro import KPipeline
from video_engine_multilingual import make_voice
C=OpenCC("t2s")
def norm(s,lang):
    s=unicodedata.normalize("NFKC",s).casefold()
    if lang=="zh":s=C.convert(s)
    return "".join(c for c in s if unicodedata.category(c)[0] in "LMN")
def main(lang,out):
    cfg=json.loads(Path("episodes/coin-intuition-01.v10-audio.json").read_text())
    prev=json.loads(Path("episodes/coin-intuition-01.multilingual.json").read_text())
    ep=json.loads(Path(cfg["source"]).read_text())
    assert cfg["audio_languages"]==["ja","en","zh","hi"] and cfg["publication"] is False
    assert cfg["episode_id"]==ep["id"]==prev["episode_id"]
    v=cfg["voice_candidates"][lang]
    texts=cfg["japanese_narration"] if lang=="ja" else prev["languages"][lang]["narration"]
    assert len(texts)==len(ep["scenes"])==16
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    pipe=KPipeline(lang_code=v["lang_code"],repo_id=cfg["model"],device="cpu")
    asr=WhisperModel("small",device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
    results=[]
    for voice in v["voices"]:
        assert re.fullmatch(r"[ajzh]f_[a-z]+",voice)
        rows=[];voice_dir=out/voice;voice_dir.mkdir(exist_ok=True)
        for i in cfg["trial_scenes"]:
            path=voice_dir/f"scene-{i:02}.wav";raw=voice_dir/"temp.wav"
            seconds,_=make_voice(pipe,texts[i],voice,raw,path)
            raw.unlink()
            audio,sr=sf.read(path,dtype="float32")
            assert sr==24000 and np.isfinite(audio).all() and len(audio)>0
            peak=float(np.max(np.abs(audio)));rms=float(np.sqrt(np.mean(audio*audio)))
            seg,_=asr.transcribe(str(path),language=lang,task="transcribe",beam_size=5,condition_on_previous_text=False,vad_filter=False)
            actual=" ".join(s.text for s in seg)
            ratio=SequenceMatcher(None,norm(texts[i],lang),norm(actual,lang),autojunk=False).ratio()
            rows.append({"scene":i,"reference":texts[i],"asr":actual,"similarity":ratio,"seconds":seconds,"peak":peak,"rms":rms,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        mean=float(np.mean([x["similarity"] for x in rows]));low=min(x["similarity"] for x in rows)
        screen=mean>=.8 and low>=.5 and all(.005<x["peak"]<=1 and x["rms"]>.001 for x in rows)
        r={"voice":voice,"mean":mean,"min":low,"screen_pass":screen,"scenes":rows}
        results.append(r)
        print(json.dumps({"language":lang,**{k:v for k,v in r.items() if k!="scenes"}},ensure_ascii=False),flush=True)
    report={"language":lang,"preferred":v["preferred"],"model":cfg["model"],"asr":"faster-whisper small int8","results":results,"comparison_only":True,"creator_rank_verified":False,"listening_verified":False,"publish":False}
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--language",choices=["ja","en","zh","hi"],required=True);p.add_argument("--out",required=True);a=p.parse_args();main(a.language,a.out)
