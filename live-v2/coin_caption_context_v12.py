"""Contextual independent CTC + Whisper audit of existing original artifacts; no release authorization."""
import os,json,hashlib,zipfile,subprocess,unicodedata,re
from pathlib import Path
from difflib import SequenceMatcher
from functools import lru_cache
import numpy as np
import imageio_ffmpeg
import torch
from huggingface_hub import snapshot_download
from transformers import AutoProcessor,AutoModelForCTC
from faster_whisper import WhisperModel
from opencc import OpenCC
from coin_caption_ctc_v10 import SOURCES,TARGETS,LANG,sha,norm,ms,frame_runs
REVISIONS={"en":"22aad52d435eb6dbaf354bdad9b0da84ce7d6156","es":"65e19a31a6b1c3570da09e477f728930a0152e9c","zh":"b654b5f3df69725df32808de454a1b865c829e4c"}
WEIGHTS={"en":"8aa76ab2243c81747a1f832954586bc566090c83a0ac167df6f31f0fa917d74a","es":"e4c1fba968f49ecc5b3dc62d37643248ce0129a68bd2776df857708d05bbcb3a","zh":"40dc8eaaef20377a3ed6bd97b0a61daf10f6499d1f27994f8a0f1ce9cf70cfec"}
WREV="536b0662742c02347bc0e980a01041f333bce120"
WHASH="3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"
CC=OpenCC("t2s") if LANG=="zh" else None
def normal(t):return norm(CC.convert(t) if CC else t)
def measure(ref,pos,tokens,window_start,window_end):
    # Exact contiguous six-character anchor, unique on each side, in whole-scene context.
    chars=[];mapping=[]
    for i,t in enumerate(tokens):
        s=normal(t["text"]);chars.extend(s);mapping.extend([i]*len(s))
    got="".join(chars)
    matcher=SequenceMatcher(None,ref,got,autojunk=False)
    match={a+k:b+k for a,b,n in matcher.get_matching_blocks() for k in range(n)}
    out={"similarity":round(matcher.ratio(),6),"status":"unresolved_anchor","reference_chars":len(ref),"recognized_chars":len(got)}
    lo,hi=pos-3,pos+3
    if lo<0 or hi>len(ref) or any(i not in match for i in range(lo,hi)):return out
    anchor=ref[lo:hi]
    if sum(ref.startswith(anchor,i) for i in range(len(ref)-len(anchor)+1))!=1 or sum(got.startswith(anchor,i) for i in range(len(got)-len(anchor)+1))!=1:return {**out,"status":"ambiguous_anchor"}
    ix=[match[i] for i in range(lo,hi)]
    if ix!=list(range(ix[0],ix[0]+6)):return out
    x,y=mapping[match[pos-1]],mapping[match[pos]]
    if x==y:return {**out,"status":"inside_token"}
    if any(tokens[i].get("special") for i in range(mapping[ix[0]],mapping[ix[-1]]+1)):return {**out,"status":"special_token_anchor"}
    end=tokens[x]["end"];start=tokens[y]["start"]
    if not window_start<=end<=start<=window_end:return {**out,"status":"invalid_interval"}
    return {**out,"status":"candidate","left_end_ms":end,"right_start_ms":start,"mid_ms":round((end+start)/2)}
def main():
    # Independent synthetic check of unique vs ambiguous normalized anchors.
    test=[{"text":c,"start":i*100,"end":i*100+80} for i,c in enumerate("abcdefgh")]
    assert measure("abcdefgh",4,test,0,800)["mid_ms"]==390
    assert measure("abcabcabc",3,[{"text":c,"start":i*10,"end":i*10+8} for i,c in enumerate("abcabcabc")],0,100)["status"]=="ambiguous_anchor"
    aid,digest,model_id=SOURCES[LANG]
    with open("source.zip","wb") as f:subprocess.run(["gh","api",f"repos/Cryptoanikiver3/science-lab-video/actions/artifacts/{aid}/zip"],stdout=f,check=True)
    assert sha(Path("source.zip").read_bytes())==digest
    with zipfile.ZipFile("source.zip") as z:
        assert z.testzip() is None
        m=json.loads(z.read("manifest.json"));assert m["language"]==LANG
        cues={}
        for kind in {x[0] for x in TARGETS[LANG]}:
            b=z.read(kind+".mp4");assert sha(b)==m["metrics"][kind]["sha256"];Path(kind+".mp4").write_bytes(b)
            cues[kind]=[(ms(q.splitlines()[1].split(" --> ")[0]),ms(q.splitlines()[1].split(" --> ")[1])," ".join(q.splitlines()[2:])) for q in re.split(r"\n\s*\n",z.read(f"{kind}.{LANG}.srt").decode().strip())]
    p=Path(snapshot_download(model_id,revision=REVISIONS[LANG],allow_patterns=["config.json","preprocessor_config.json","tokenizer_config.json","special_tokens_map.json","vocab.json","model.safetensors"]))
    assert sha((p/"model.safetensors").read_bytes())==WEIGHTS[LANG]
    w=Path(snapshot_download("Systran/faster-whisper-small",revision=WREV,allow_patterns=["config.json","model.bin","tokenizer.json","vocabulary.*","preprocessor_config.json"]))
    assert sha((w/"model.bin").read_bytes())==WHASH
    torch.set_num_threads(2)
    proc=AutoProcessor.from_pretrained(str(p),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCTC.from_pretrained(str(p),local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
    whisper=WhisperModel(str(w),device="cpu",compute_type="int8",cpu_threads=2,num_workers=1)
    print("CONTEXT_MODELS_V12 "+json.dumps({"language":LANG,"ctc_sha":WEIGHTS[LANG],"whisper_sha":WHASH}),flush=True)
    @lru_cache(maxsize=16)
    def recognize(kind,scene,start,end):
        off=round(m["scene_timings"][scene][kind+"_start"]*1000)
        raw=subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(),"-v","error","-ss",str((off+start)/1000),"-i",kind+".mp4","-t",str((end-start)/1000),"-vn","-ac","1","-ar","16000","-f","f32le","-"])
        audio=np.frombuffer(raw,np.float32).copy();assert abs(len(audio)/16-(end-start))<=50
        with torch.inference_mode():ids=model(**proc(audio,sampling_rate=16000,return_tensors="pt")).logits.argmax(dim=-1)[0].tolist()
        tok=proc.tokenizer;blank=model.config.pad_token_id;assert blank==tok.pad_token_id
        runs=frame_runs(ids,blank,{blank},tok.convert_ids_to_tokens)
        lib=tok.decode(ids,output_char_offsets=True,skip_special_tokens=False)
        def canonical(c):return " " if c==tok.word_delimiter_token else unicodedata.normalize("NFKC",c).casefold()
        assert len(runs)==len(lib.char_offsets) and all(canonical(a["char"])==canonical(b["char"]) and a["start_offset"]==b["start_offset"] and a["end_offset"]==b["end_offset"] for a,b in zip(runs,lib.char_offsets))
        step=model.config.inputs_to_logits_ratio/16
        ctc=[{"text":"" if r["char"] in tok.all_special_tokens else r["char"],"start":start+round(r["start_offset"]*step),"end":start+round(r["end_offset"]*step),"special":r["char"] in tok.all_special_tokens} for r in runs]
        segs,_=whisper.transcribe(audio,language=LANG,beam_size=5,word_timestamps=True,condition_on_previous_text=False,vad_filter=False,temperature=0)
        wt=[{"text":v.word,"start":start+round(v.start*1000),"end":start+round(v.end*1000)} for s in segs for v in (s.words or [])]
        return ctc,wt
    results=[]
    for kind,scene,a,b,old,left,right in TARGETS[LANG]:
        sc=m["scene_timings"][scene];off=round(sc[kind+"_start"]*1000)
        stop=round(sc[kind+"_end"]*1000)
        seq=[(x-off,y-off,t) for x,y,t in cues[kind] if off-2<=x<stop-2]
        ix=[i for i,(x,y,t) in enumerate(seq) if abs(x-a)<=2 and abs(y-b)<=2]
        assert len(ix)==1;i=ix[0];assert len(normal(seq[i][2]))==left+right
        # Use whole scene and adjacent complete cue context; no cut-off words.
        windows={"full":seq,"adjacent":seq[max(0,i-1):i+2]}
        row={"language":LANG,"format":kind,"scene":scene,"old_ms":old,"cue_start_ms":a,"windows":{}}
        for name,part in windows.items():
            start=max(0,part[0][0]);end=min(stop-off,part[-1][1])
            ref="".join(normal(x[2]) for x in part)
            pos=sum(len(normal(x[2])) for x in part if x[0]<a)+left
            ct,wh=recognize(kind,scene,start,end)
            row["windows"][name]={"start_ms":start,"end_ms":end,"ctc":measure(ref,pos,ct,start,end),"whisper":measure(ref,pos,wh,start,end)}
        results.append(row);print("CONTEXT_ROW_V12 "+json.dumps(row),flush=True)
    print("CONTEXT_RESULT_V12 "+json.dumps({"language":LANG,"source_sha256":digest,"rows":results,"count":len(results),"ctc_sha":WEIGHTS[LANG],"whisper_sha":WHASH,"actual_listening":False,"lexical_alignment_verified":False,"publish":False}),flush=True)
if __name__=="__main__":main()
