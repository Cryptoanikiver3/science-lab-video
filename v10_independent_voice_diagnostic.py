"""Independent diagnostic on exact earlier WAVs; never overrides publication gates."""
import argparse,json,hashlib,unicodedata,re
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
from faster_whisper import WhisperModel
from opencc import OpenCC
C=OpenCC("t2s")
def norm(s,lang):
    s=unicodedata.normalize("NFKC",s).casefold()
    if lang=="zh":s=C.convert(s)
    return "".join(c for c in s if unicodedata.category(c)[0] in "LMN")
def number_normalized(s,lang):
    if lang=="zh":
        import cn2an
        return norm(cn2an.transform(C.convert(s),"cn2an"),lang)
    return norm(s,lang)
def score(a,b):return SequenceMatcher(None,a,b,autojunk=False).ratio()
def main(lang,folder,out):
    folder=Path(folder);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    old=json.loads((folder/"report.json").read_text())
    assert old["language"]==lang and [s["scene"] for s in old["scenes"]]==list(range(16))
    model=WhisperModel("medium",device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
    rows=[]
    for r in old["scenes"]:
        i=r["scene"];p=folder/f"scene-{i:02}.wav";sha=hashlib.sha256(p.read_bytes()).hexdigest();assert sha==r["sha256"]
        seg,_=model.transcribe(str(p),language=lang,beam_size=5,condition_on_previous_text=False,vad_filter=False)
        actual=" ".join(s.text for s in seg)
        new=score(norm(r["reference"],lang),norm(actual,lang))
        numeric=score(number_normalized(r["reference"],lang),number_normalized(actual,lang))
        row={"scene":i,"sha256":sha,"reference":r["reference"],"small_recognition":r["recognized"],"medium_recognition":actual,"small_similarity":r["similarity"],"medium_similarity":new,"number_normalized_diagnostic":numeric,"critical_numeric_or_source_scene":i in (0,1,3,4,5,7,8,9,11,14),"manual_review_required":True}
        rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    scores=[r["medium_similarity"] for r in rows]
    report={"language":lang,"model":"faster-whisper medium int8","mean":float(np.mean(scores)),"minimum":min(scores),"diagnostic_screen_pass":float(np.mean(scores))>=.9 and min(scores)>=.8,"numeric_equivalence_is_diagnostic_only":True,"all_audio_sha_verified":True,"old_report_sha256":hashlib.sha256((folder/"report.json").read_bytes()).hexdigest(),"scenes":rows,"publication_allowed":False,"listening_verified":False}
    (out/"independent_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!="scenes"},ensure_ascii=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--language",choices=["zh","hi"],required=True);p.add_argument("--folder",required=True);p.add_argument("--out",required=True);a=p.parse_args();main(a.language,a.folder,a.out)
