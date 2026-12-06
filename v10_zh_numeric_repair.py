"""Targeted Chinese numeric narration repair; no platform writes.
Preserve mathematical meaning and voice. Two ASR models must corroborate numbers.
"""
import json,re,tempfile,hashlib
from pathlib import Path
from difflib import SequenceMatcher
from opencc import OpenCC
from faster_whisper import WhisperModel
from kokoro import KPipeline
import v10_voice_quality_gate as qa
from video_engine_multilingual import make_voice
OUT=Path("zh-number-repair")
C=OpenCC("t2s")
TEXTS=[
"现在增加每组抛掷的次数。正面所占比例的标准差，等于零点五除以样本量的平方根。当样本量增加到原来的一百倍时，标准差缩小为原来的百分之十。",
"现在增加每组抛掷的次数。正面所占比例的标准差，等于零点五除以样本量的平方根。如果样本量是原来的一百倍，那么标准差就是原来的零点一倍。"
]
def numeric_checks(s):
    s=C.convert(s).replace(" ","").replace("％","%").replace("．",".")
    half=bool(re.search(r"(?:零点五|0[.点]5|二分之一)(?:除以|除)",s))
    hundred=bool(re.search(r"(?:一百|100|百)倍",s))
    tenth=bool(re.search(r"(?:百分之十(?![一二三四五六七八九百])|(?<!\d)10%|零点一倍|0[.点]1倍|十分之一)",s))
    conflict=bool(re.search(r"(?<!\d)1%(?!\d)|百分之一(?![十百])",s))
    return {"half":half,"hundredfold":hundred,"tenth":tenth,"no_one_percent_error":not conflict}
def main():
    assert all(numeric_checks("零点五除以样本量的平方根。样本量一百倍，标准差原来的百分之十。").values())
    assert not all(numeric_checks("1%除以样本量的平方根。样本量100倍，标准差原来的1%。").values())
    OUT.mkdir(exist_ok=True)
    cfg=qa.read(qa.CFG);voice=cfg["voice_candidates"]["zh"]["preferred"];assert voice=="zf_xiaoxiao"
    pipe=KPipeline(lang_code="z",repo_id=cfg["model"],device="cpu")
    generated=[]
    for i,text in enumerate(TEXTS):
        path=OUT/f"candidate-{i+1}.wav"
        with tempfile.TemporaryDirectory() as t:
            t=Path(t);_,cues=make_voice(pipe,text,voice,t/"raw.wav",t/"speech.wav")
            qa.normalize(t/"speech.wav",path)
        lu,tp=qa.loudness(path)
        generated.append({"candidate":i+1,"reference":text,"file":path.name,"sha256":qa.sha(path),"lufs":lu,"true_peak":tp,"technical_pass":-21<=lu<=-15 and tp<=-1,"cues":cues,"recognition":{}})
    del pipe
    for name in ("small","medium"):
        model=WhisperModel(name,device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
        for row in generated:
            seg,_=model.transcribe(str(OUT/row["file"]),language="zh",beam_size=5,condition_on_previous_text=False,vad_filter=False)
            text=" ".join(s.text for s in seg);checks=numeric_checks(text)
            score=SequenceMatcher(None,qa.norm(row["reference"],"zh"),qa.norm(text,"zh"),autojunk=False).ratio()
            row["recognition"][name]={"text":text,"numeric_checks":checks,"raw_similarity":score,"pass":all(checks.values()) and score>=.8}
        del model
    for row in generated:
        row["numeric_screen_pass"]=row["technical_pass"] and all(x["pass"] for x in row["recognition"].values())
        print(json.dumps(row,ensure_ascii=False),flush=True)
    result={"scene":9,"voice":voice,"previous_run":47640293159,"candidates":generated,"any_numeric_screen_pass":any(r["numeric_screen_pass"] for r in generated),"scientific_meaning":"SD=0.5/sqrt(n); n*100 implies SD*0.1","listening_verified":False,"publication_allowed":False}
    qa.write(OUT/"report.json",result)
    if not result["any_numeric_screen_pass"]:raise SystemExit(2)
if __name__=="__main__":main()
