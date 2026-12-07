"""V15 pacing experiment: approved Japanese voice, no publication.
Expand the opening to restore the existing English question/prediction meaning.
Do not change speed, pitch or the original V14 evidence.
"""
import json,sys,tempfile,hashlib
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel
import v10_voice_quality_gate as qa
from v14_ja_full_review import synth
from v10_japanese_anime_preview import get
from v10_ja_pronunciation import spoken

# The English source asks the viewer to predict before the maths.
# V14 Japanese omitted that last instruction. Restore it, no new scientific claim.
CANDIDATES={
"A":"コインを五回投げたとします。五回とも表が出ました。もう一度、同じコインを投げます。今度は裏が出そうだと感じますか？ 数学で答えを確かめる前に、自分の予想を決めてみましょう。",
"B":"コインを五回投げて、五回とも表が出たとします。もう一度投げるとき、そろそろ裏が出るはずだと感じるでしょうか？ 表か裏か、数学で答えを確かめる前に、あなた自身の予想を立ててみてください。",
"C":"コインを五回投げたとします。五回とも表が出ました。そして、もう一度コインを投げることにします。そろそろ裏が出る番だと思って、裏を選びますか？ 数学で考える前に、あなたならどちらを予想するか決めてみましょう。"
}
def main():
    cfg=qa.read("episodes/coin-intuition-01.v14-audio.json")
    voice=cfg["selected_japanese_voice"]
    assert voice["speaker"]=="春日部つむぎ" and voice["style"]=="ノーマル" and not cfg["publication"]
    ids=[s["id"] for sp in get("speakers") if sp["name"]==voice["speaker"] for s in sp["styles"] if s["name"]==voice["style"]];assert len(ids)==1
    assert get("version")=="0.26.2"
    # Reference to exact old common timeline; retain 2s as intentional thinking
    # and 0.65s minimum transition. Do not speed up speech to fit.
    scene_seconds=22.833333333333332
    target_min=scene_seconds-3.0
    target_max=scene_seconds-.65
    out=Path("../v15-ja-pacing");out.mkdir(exist_ok=False)
    model=WhisperModel("small",device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
    rows=[]
    for name,text in CANDIDATES.items():
        p=out/(name+".wav")
        with tempfile.TemporaryDirectory() as d:
            raw,cues=synth(text,voice,ids[0],Path(d))
            qa.normalize(raw,p)
        x,sr=sf.read(p,dtype="float32")
        dur=len(x)/sr
        assert sr==48000 and x.ndim==1 and np.isfinite(x).all() and abs(dur-cues[-1][1])<.08
        assert qa.norm("".join(c[2] for c in cues),"ja")==qa.norm(text,"ja")
        lu,tp=qa.loudness(p)
        seg,_=model.transcribe(str(p),language="ja",task="transcribe",beam_size=5,condition_on_previous_text=False,vad_filter=False)
        recognized=" ".join(s.text for s in seg)
        score=SequenceMatcher(None,qa.reading(spoken(text),"ja"),qa.reading(recognized,"ja"),autojunk=False).ratio()
        tech=bool(.01<float(np.max(np.abs(x)))<.99 and float(np.sqrt(np.mean(x*x)))>.001 and -21<=lu<=-15 and tp<=-1)
        row={"candidate":name,"text":text,"recognized":recognized,"seconds":dur,"padding_seconds":scene_seconds-dur,"asr":score,"lufs":lu,"true_peak_dbtp":tp,"technical_pass":tech,"fit_pass":target_min<=dur<=target_max,"asr_pass":score>=.90,"sha256":qa.sha(p),"cues":cues}
        rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    eligible=[r for r in rows if r["technical_pass"] and r["fit_pass"] and r["asr_pass"]]
    selected=min(eligible,key=lambda r:abs(r["padding_seconds"]-2.65))["candidate"] if eligible else None
    report={"event":"V15_JA_PACING_SCREEN","previous_padding_seconds":15.049333333333332,"target_padding_seconds":[.65,3.0],"rows":rows,"selected":selected,"machine_screen_pass":selected is not None,"editorial_listening_verified":False,"publication_allowed":False,"source_scope":"opening scene only","speed":.96}
    qa.write(out/"report.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},ensure_ascii=False),flush=True)
    # Failure to find an eligible candidate is an experiment result, not a publish permission.
    if selected is None:raise SystemExit(2)
if __name__=="__main__":main()
