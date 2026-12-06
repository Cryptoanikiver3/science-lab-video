"""Independent diagnostic of existing V8 media; no re-render or network writes."""
import json, argparse, re, unicodedata
from pathlib import Path
from difflib import SequenceMatcher
from collections import Counter
import numpy as np
from opencc import OpenCC
from faster_whisper import WhisperModel
import quality_multilingual as q
C=OpenCC("t2s")
def norm(text, lang):
    text=unicodedata.normalize("NFKC",text).casefold()
    if lang=="zh": text=C.convert(text)
    return "".join(c for c in text if unicodedata.category(c)[0] in "LMN")
def scripts(text):
    return dict(Counter("devanagari" if 0x900<=ord(c)<=0x97f else "han" if 0x3400<=ord(c)<=0x9fff else "arabic" if 0x600<=ord(c)<=0x6ff else "latin" if "LATIN" in unicodedata.name(c,"") else "other" for c in text if c.isalpha()))
def score(expected, actual, lang):
    return SequenceMatcher(None,norm(expected,lang),norm(actual,lang),autojunk=False).ratio()
def audit(folder,lang):
    p=Path(folder)
    m=q.read(p/"manifest.json"); old=q.read(p/"quality_audit.json")
    cfg=q.read("episodes/coin-intuition-01.multilingual.json")
    assert m["language"]==lang and old["language"]==lang
    assert m["translation_sha256"]==q.b.sha("episodes/coin-intuition-01.multilingual.json")
    assert m["metrics"]["main"]["sha256"]==q.b.sha(p/"main.mp4")==old["media"]["main"]["sha256"]
    model=WhisperModel("small",device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
    pcm=q.pcm(p/"main.mp4",16000); results=[]
    for i,t in enumerate(m["scene_timings"]):
        start=t["main_start"]; sd=t["speech_seconds"]
        part=pcm[round(start*16000):round((start+sd)*16000)]
        assert len(part)>0 and np.isfinite(part).all()
        expected=cfg["languages"][lang]["narration"][i]
        seg,info=model.transcribe(part,language=lang,task="transcribe",beam_size=5,condition_on_previous_text=False,vad_filter=False)
        actual=" ".join(s.text for s in seg)
        previous=old["scenes"][i]["asr"]
        result={"scene":i,"expected":expected,"old_asr":previous,"new_asr":actual,
                "old_raw":old["scenes"][i]["character_similarity"],"old_normalized":score(expected,previous,lang),
                "new_normalized":score(expected,actual,lang),"old_scripts":scripts(previous),"new_scripts":scripts(actual)}
        results.append(result)
        print(json.dumps({k:v for k,v in result.items() if k not in ("expected","old_asr","new_asr")},ensure_ascii=False),flush=True)
    scores=[r["new_normalized"] for r in results]
    report={"language":lang,"input_sha256":m["metrics"]["main"]["sha256"],"model":"faster-whisper small int8","normalization":"NFKC; Chinese traditional-to-simplified; retain letters marks numbers","old_mean_raw":old["asr_mean_similarity"],"old_mean_normalized":float(np.mean([r["old_normalized"] for r in results])),"new_mean":float(np.mean(scores)),"new_min":min(scores),"screen_pass":float(np.mean(scores))>=.80 and min(scores)>=.50,"human_listening_verified":False,"publish":False,"scenes":results}
    q.write(p/"independent_asr_audit.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="scenes"},ensure_ascii=False),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--folder",required=True);a.add_argument("--language",choices=["zh","hi"],required=True);v=a.parse_args();audit(v.folder,v.language)
