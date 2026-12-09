"""V16 Mandarin character-level checkpoint comparison with additional cue-only window. No threshold relaxation or release authorization."""
import os,json,hashlib,zipfile,subprocess,unicodedata,re
from pathlib import Path
from difflib import SequenceMatcher
from functools import lru_cache
import numpy as np
import imageio_ffmpeg
import torch
from huggingface_hub import snapshot_download, HfApi
from transformers import AutoProcessor,AutoModelForCTC
from faster_whisper import WhisperModel
from opencc import OpenCC
from coin_caption_ctc_v10 import SOURCES,TARGETS,LANG,sha,norm,ms,frame_runs
REVISIONS={"en":"22aad52d435eb6dbaf354bdad9b0da84ce7d6156","es":"65e19a31a6b1c3570da09e477f728930a0152e9c","zh":"b654b5f3df69725df32808de454a1b865c829e4c"}
WEIGHTS={"en":"8aa76ab2243c81747a1f832954586bc566090c83a0ac167df6f31f0fa917d74a","es":"e4c1fba968f49ecc5b3dc62d37643248ce0129a68bd2776df857708d05bbcb3a","zh":"40dc8eaaef20377a3ed6bd97b0a61daf10f6499d1f27994f8a0f1ce9cf70cfec"}
WREV="536b0662742c02347bc0e980a01041f333bce120"
WHASH="3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"
CC=OpenCC("t2s") if LANG=="zh" else None
# Pre-specified literal equivalence only. Never change numeric values, infer missing
# words, allow partial decimal matches, or split a recognized number's time span.
NUMBERS={"es":{"1974":"mil novecientos setenta y cuatro"},
         "zh":{"95":"九十五","47.5":"四十七点五","52.5":"五十二点五","50":"五十","5":"五"}}
PATTERN=re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)?(?!\d|[.,]\d)")
def raw_normal(t):
    t=unicodedata.normalize("NFKC",t).casefold()
    return CC.convert(t) if CC else t
def replacement(m):
    key=m.group().replace(",",".") if LANG=="zh" else m.group()
    return NUMBERS[LANG].get(key,m.group())
def normal(t):return norm(PATTERN.sub(replacement,raw_normal(t)))
def measure(ref,pos,tokens,window_start,window_end):
    # Preserve original token identity; expanded numeric spans are one virtual token.
    raw=[];origin=[]
    for i,t in enumerate(tokens):
        v=raw_normal(t["text"]);raw.extend(v);origin.extend([i]*len(v))
    raw="".join(raw);chars=[];mapping=[];all_tokens=list(tokens);p=0
    def emit(v,i):
        z=norm(v);chars.extend(z);mapping.extend([i]*len(z))
    for m in PATTERN.finditer(raw):
        v=replacement(m)
        if v==m.group():continue
        for k in range(p,m.start()):emit(raw[k],origin[k])
        a,b=origin[m.start()],origin[m.end()-1]
        all_tokens.append({"text":v,"start":tokens[a]["start"],"end":tokens[b]["end"],"special":any(x.get("special") for x in tokens[a:b+1])})
        emit(v,len(all_tokens)-1);p=m.end()
    for k in range(p,len(raw)):emit(raw[k],origin[k])
    tokens=all_tokens
    got="".join(chars)
    matcher=SequenceMatcher(None,ref,got,autojunk=False)
    match={a+k:b+k for a,b,n in matcher.get_matching_blocks() for k in range(n)}
    out={"similarity":round(matcher.ratio(),6),"status":"unresolved_anchor","reference_chars":len(ref),"recognized_chars":len(got),"edit_spans": [{"op":op,"ref_chars":b-a,"got_chars":d-c} for op,a,b,c,d in matcher.get_opcodes() if op!="equal"]}
    lo,hi=pos-3,pos+3
    if lo<0 or hi>len(ref) or any(i not in match for i in range(lo,hi)):return out
    anchor=ref[lo:hi]
    if sum(ref.startswith(anchor,i) for i in range(len(ref)-len(anchor)+1))!=1 or sum(got.startswith(anchor,i) for i in range(len(got)-len(anchor)+1))!=1:return {**out,"status":"ambiguous_anchor"}
    ix=[match[i] for i in range(lo,hi)]
    if ix!=list(range(ix[0],ix[0]+6)):return out
    x,y=mapping[match[pos-1]],mapping[match[pos]]
    if x==y:return {**out,"status":"inside_token"}
    if any(t.get("special") and t["start"]<tokens[mapping[ix[-1]]]["end"] and t["end"]>tokens[mapping[ix[0]]]["start"] for t in tokens):return {**out,"status":"special_token_anchor"}
    end=tokens[x]["end"];start=tokens[y]["start"]
    if not window_start<=end<=start<=window_end:return {**out,"status":"invalid_interval"}
    return {**out,"status":"candidate","left_end_ms":end,"right_start_ms":start,"mid_ms":round((end+start)/2)}
def main():
    # Independent synthetic check of unique vs ambiguous normalized anchors.
    test=[{"text":c,"start":i*100,"end":i*100+80} for i,c in enumerate("abcdefgh")]
    assert measure("abcdefgh",4,test,0,800)["mid_ms"]==390
    assert measure("abcabcabc",3,[{"text":c,"start":i*10,"end":i*10+8} for i,c in enumerate("abcabcabc")],0,100)["status"]=="ambiguous_anchor"
    if LANG=="es":
        assert normal("1974")==normal("mil novecientos setenta y cuatro")
        assert normal("1975")!=normal("1974")
    else:
        assert normal("47.5")==normal("四十七点五")
        assert normal("47.6")!=normal("47.5") and normal("147.5")!=normal("47.5")
        assert normal("95")==normal("九十五")
        assert normal("52.5")==normal("五十二点五")
        assert normal("50")==normal("五十")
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
    # A different fine-tuned checkpoint, selected before observing its results.
    # Resolve once to immutable revision, then match publisher LFS SHA before loading.
    assert LANG=="zh"
    model_id="jonatasgrosman/wav2vec2-large-xlsr-53-chinese-zh-cn"
    info=HfApi().model_info(model_id,revision="87ddee02b32f2fd3e11780d308efbd9bffa7342d",files_metadata=True)
    rev=info.sha
    assert re.fullmatch(r"[0-9a-f]{40}",rev)
    license_name=info.card_data.license if info.card_data else None
    assert license_name=={"es":"cc-by-4.0","zh":"apache-2.0"}[LANG], "unexpected license"
    files=[f for f in info.siblings if f.rfilename=="model.safetensors"]
    assert len(files)==1 and files[0].lfs and files[0].lfs.sha256
    expected=files[0].lfs.sha256
    assert expected=="30cb9fb8c9e2f6b8782bd115fcdd206cbbb9e390cfbf78e56450005fb2d537c3" and expected!=WEIGHTS[LANG]
    p=Path(snapshot_download(model_id,revision=rev,allow_patterns=["config.json","preprocessor_config.json","tokenizer_config.json","special_tokens_map.json","vocab.json","model.safetensors"]))
    assert sha((p/"model.safetensors").read_bytes())==expected
    vocab=json.loads((p/"vocab.json").read_text())
    han=sum(any("\u4e00"<=c<="\u9fff" for c in token) for token in vocab)
    assert han>=1000, "not a character-level Mandarin vocabulary"
    print("HAN_VOCAB_V16 "+json.dumps({"han_tokens":han,"vocab_size":len(vocab)}),flush=True)
    WEIGHTS[LANG]=expected
    config=json.loads((p/"config.json").read_text())
    assert config.get("model_type")=="wav2vec2" and "Wav2Vec2ForCTC" in config.get("architectures",[])
    print("ALT_MODEL_V16 "+json.dumps({"language":LANG,"id":model_id,"revision":rev,"sha256":expected,"license":license_name}),flush=True)
    w=Path(snapshot_download("Systran/faster-whisper-small",revision=WREV,allow_patterns=["config.json","model.bin","tokenizer.json","vocabulary.*","preprocessor_config.json"]))
    assert sha((w/"model.bin").read_bytes())==WHASH
    torch.set_num_threads(2)
    proc=AutoProcessor.from_pretrained(str(p),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCTC.from_pretrained(str(p),local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
    whisper=WhisperModel(str(w),device="cpu",compute_type="int8",cpu_threads=2,num_workers=1)
    print("RESPLIT_MODELS_V16 "+json.dumps({"language":LANG,"ctc_sha":WEIGHTS[LANG],"whisper_sha":WHASH}),flush=True)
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
    # Fixed phrase-boundary candidates selected from exact original reference, not ASR scores.
    candidates={"es":{5:[19,28,46]},"zh":{11:[12,32]}}
    results=[]
    for kind,scene,a,b,old,left,right in TARGETS[LANG]:
        if scene not in candidates[LANG]:continue
        sc=m["scene_timings"][scene];off=round(sc[kind+"_start"]*1000);stop=round(sc[kind+"_end"]*1000)
        seq=[(x-off,y-off,t) for x,y,t in cues[kind] if off-2<=x<stop-2]
        ix=[i for i,(x,y,t) in enumerate(seq) if abs(x-a)<=2 and abs(y-b)<=2];assert len(ix)==1;i=ix[0]
        original=seq[i][2];assert len(normal(original))==left+right
        windows={"full":seq,"adjacent":seq[max(0,i-1):i+2],"target":[seq[i]]}
        row={"language":LANG,"format":kind,"scene":scene,"old_ms":old,"cue_start_ms":a,"cue_end_ms":b,"alternatives":[]}
        for split in candidates[LANG][scene]:
            assert 0<split<left+right and split!=left
            # Find a literal word/punctuation break, preserving original punctuation and all text.
            idx=[j for j in range(1,len(original)) if len(normal(original[:j]))==split and (LANG=="zh" and original[j-1] in "，、；。" or LANG!="zh" and original[j].isspace() and not original[j-1].isspace())]
            assert len(idx)==1,"fixed literal split mismatch"
            j=idx[0];ltext=original[:j].strip();rtext=original[j:].strip()
            assert normal(ltext+rtext)==normal(original)
            item={"split_normalized_chars":split,"left_chars":len(ltext),"right_chars":len(rtext),"windows":{}}
            for name,part in windows.items():
                start=max(0,part[0][0]);end=min(stop-off,part[-1][1]);ref="".join(normal(x[2]) for x in part)
                pos=sum(len(normal(x[2])) for x in part if x[0]<a)+split
                ct,wh=recognize(kind,scene,start,end)
                item["windows"][name]={"start_ms":start,"end_ms":end,"ctc":measure(ref,pos,ct,start,end),"whisper":measure(ref,pos,wh,start,end)}
            # Require all four anchor detections; model interval distance <=150ms, and
            # CTC midpoints stable to <=100ms. Do not use a candidate outside original cue.
            data=list(item["windows"].values());ct=[x["ctc"] for x in data];wh=[x["whisper"] for x in data]
            item["status"]="hold"
            if all(x["status"]=="candidate" for x in ct+wh):
                gap=max(max(0,x["left_end_ms"]-y["right_start_ms"],y["left_end_ms"]-x["right_start_ms"]) for x,y in zip(ct,wh))
                delta=max(abs(ct[0]["mid_ms"]-x["mid_ms"]) for x in ct)
                cut=ct[0]["mid_ms"]
                cps=max(len(ltext)*1000/max(1,cut-a),len(rtext)*1000/max(1,b-cut))
                item.update(model_interval_gap_ms=gap,ctc_midpoint_change_ms=delta,cut_ms=cut,max_cps=round(cps,6))
                if gap<=150 and delta<=100 and min(x["similarity"] for x in ct)>=.90 and min(x["similarity"] for x in wh)>=.80 and a+1200<=cut<=b-1200 and cps<=20 and max(len(ltext),len(rtext))<=84:
                    item["status"]="candidate_only"
            row["alternatives"].append(item)
        results.append(row);print("RESPLIT_ROW_V16 "+json.dumps(row),flush=True)
    print("RESPLIT_RESULT_V16 "+json.dumps({"language":LANG,"source_sha256":digest,"rows":results,"count":len(results),"ctc_sha":WEIGHTS[LANG],"whisper_sha":WHASH,"actual_listening":False,"lexical_alignment_verified":False,"publish":False}),flush=True)
if __name__=="__main__":main()
