"""Bounded independent CTC screening of existing source artifacts, not a release gate."""
import os,json,hashlib,zipfile,subprocess,unicodedata,re,datetime
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
import imageio_ffmpeg
import torch
from huggingface_hub import HfApi,snapshot_download
from transformers import AutoProcessor,AutoModelForCTC
LANG=os.environ["LANG_CODE"]
SOURCES={"en":(16071610547,"bea9cba56b27508d26adcf829cbb81b9b99fcc3293230181fbe0b43fd02ae2d9","facebook/wav2vec2-base-960h"),"zh":(16070653894,"d1daf0b7a03be4148273b5e2b67c1357ad09a99a80eec33e3cf11a2e32986b8a","wbbbbb/wav2vec2-large-chinese-zh-cn"),"es":(16071011410,"1334771f866d5feb079265b187343206684862e187c6cabcfdeaba14cdb147be","facebook/wav2vec2-large-xlsr-53-spanish")}
TARGETS={"en":[("main",5,0,9925,4150,56,66),("main",7,4525,11850,8383,46,41)],"zh":[("main",11,4150,14500,9112,23,21)],"es":[("main",1,0,8775,4390,66,59),("main",5,0,5650,2902,39,37),("main",7,4325,13050,9430,61,60),("main",9,10325,17100,13548,45,46),("main",14,2600,8950,4997,39,46),("main",14,9050,16050,12542,49,45),("short",1,0,8775,4390,66,59)]}
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(t):return "".join(c for c in unicodedata.normalize("NFKC",t).casefold() if unicodedata.category(c)[0] in "LMN")
def ms(t):
    h,m,s=t.replace(",",".").split(":")
    return round((int(h)*3600+int(m)*60+float(s))*1000)
def frame_runs(ids,blank,special,token):
    # Preserve ORIGINAL logits frame indices, including blank runs.
    result=[];start=0
    while start<len(ids):
        end=start+1
        while end<len(ids) and ids[end]==ids[start]:end+=1
        if ids[start]!=blank and ids[start] not in special:
            result.append({"char":token(ids[start]),"start_offset":start,"end_offset":end})
        start=end
    return result
def main():
    assert frame_runs([0,0,1,1,0,0,1,0,2],0,{0},str)==[{"char":"1","start_offset":2,"end_offset":4},{"char":"1","start_offset":6,"end_offset":7},{"char":"2","start_offset":8,"end_offset":9}]
    print("CTC_BLANK_TEST_V10 pass",flush=True)
    aid,digest,model_id=SOURCES[LANG]
    with open("source.zip","wb") as f:subprocess.run(["gh","api",f"repos/Cryptoanikiver3/science-lab-video/actions/artifacts/{aid}/zip"],stdout=f,check=True)
    assert sha(Path("source.zip").read_bytes())==digest
    with zipfile.ZipFile("source.zip") as z:
        assert z.testzip() is None
        manifest=json.loads(z.read("manifest.json"))
        assert manifest["language"]==LANG
        cues={}
        for kind in {r[0] for r in TARGETS[LANG]}:
            b=z.read(kind+".mp4");assert sha(b)==manifest["metrics"][kind]["sha256"];Path(kind+".mp4").write_bytes(b)
            cues[kind]=[(ms(q.splitlines()[1].split(" --> ")[0]),ms(q.splitlines()[1].split(" --> ")[1]),"".join(q.splitlines()[2:])) for q in re.split(r"\n\s*\n",z.read(f"{kind}.{LANG}.srt").decode().strip())]
    revision={"en":"22aad52d435eb6dbaf354bdad9b0da84ce7d6156","es":"65e19a31a6b1c3570da09e477f728930a0152e9c","zh":"b654b5f3df69725df32808de454a1b865c829e4c"}.get(LANG)
    info=HfApi().model_info(model_id,revision=revision)
    license_name=info.card_data.get("license") if info.card_data else None
    assert license_name=="apache-2.0","model license gate"
    assert re.fullmatch(r"[0-9a-f]{40}",info.sha)
    # Never load pickled remote code or weights; if safe weights absent, stop.
    assert any(x.rfilename=="model.safetensors" for x in info.siblings),"safe weights unavailable"
    p=Path(snapshot_download(model_id,revision=info.sha,allow_patterns=["config.json","preprocessor_config.json","tokenizer_config.json","special_tokens_map.json","vocab.json","model.safetensors"]))
    model_hash=sha((p/"model.safetensors").read_bytes())
    assert model_hash=={"en":"8aa76ab2243c81747a1f832954586bc566090c83a0ac167df6f31f0fa917d74a","es":"e4c1fba968f49ecc5b3dc62d37643248ce0129a68bd2776df857708d05bbcb3a","zh":"40dc8eaaef20377a3ed6bd97b0a61daf10f6499d1f27994f8a0f1ce9cf70cfec"}[LANG]
    print("CTC_MODEL_V10 "+json.dumps({"lang":LANG,"revision":info.sha,"weights_sha256":model_hash,"license":license_name}),flush=True)
    torch.set_num_threads(2)
    proc=AutoProcessor.from_pretrained(str(p),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCTC.from_pretrained(str(p),local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
    rows=[]
    for kind,scene,a,b,old,left,right in TARGETS[LANG]:
        off=round(manifest["scene_timings"][scene][kind+"_start"]*1000)
        match=[t for start,end,t in cues[kind] if abs(start-off-a)<=2 and abs(end-off-b)<=2]
        assert len(match)==1
        ref=norm(match[0]);assert len(ref)==left+right
        raw=subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(),"-v","error","-ss",str((off+a)/1000),"-i",kind+".mp4","-t",str((b-a)/1000),"-vn","-ac","1","-ar","16000","-f","f32le","-"])
        wave=np.frombuffer(raw,np.float32).copy()
        inputs=proc(wave,sampling_rate=16000,return_tensors="pt")
        with torch.inference_mode():ids=model(**inputs).logits.argmax(dim=-1)[0].tolist()
        result=proc.tokenizer.decode(ids,output_char_offsets=True,skip_special_tokens=True)
        tok=proc.tokenizer
        blank=model.config.pad_token_id
        assert blank==tok.pad_token_id and blank is not None
        # Cross-check BEFORE filtering specials: filtered decode can collapse repeated
        # letters separated by blanks, changing both text and time. Never use its offsets.
        full_frames=frame_runs(ids,blank,{blank},tok.convert_ids_to_tokens)
        lib=tok.decode(ids,output_char_offsets=True,skip_special_tokens=False)
        def canonical(c):
            return " " if c==tok.word_delimiter_token else unicodedata.normalize("NFKC",c).casefold()
        lib_agreement=(len(lib.char_offsets)==len(full_frames) and all(canonical(x["char"])==canonical(y["char"]) and x["start_offset"]==y["start_offset"] and x["end_offset"]==y["end_offset"] for x,y in zip(lib.char_offsets,full_frames)))
        assert lib_agreement,"unfiltered raw-frame and library offset disagreement"
        specials=set(tok.all_special_tokens)
        unknown_spans=[x for x in full_frames if x["char"] in specials]
        frames=[x for x in full_frames if x["char"] not in specials]
        manual="".join(norm(x["char"]) for x in frames)
        filtered_text_agreement=manual=="".join(norm(x["char"]) for x in result.char_offsets)
        chars=[];positions=[]
        for i,item in enumerate(frames):
            s=norm(item["char"]);chars.extend(s);positions.extend([i]*len(s))
        got="".join(chars)
        sm=SequenceMatcher(None,ref,got,autojunk=False)
        mapping={x+j:y+j for x,y,n in sm.get_matching_blocks() for j in range(n)}
        row={"format":kind,"scene":scene,"cue_start_ms":a,"cue_end_ms":b,"old_ms":old,"similarity":round(sm.ratio(),6),"normalized_recognized_chars":len(got),"status":"unresolved_anchor","raw_frames":len(ids),"blank_frames":sum(x==blank for x in ids),"frame_span_crosscheck":lib_agreement,"filtered_decoder_text_agreement":filtered_text_agreement,"special_spans":len(unknown_spans)}
        lo=left-3;hi=left+3
        if lo>=0 and hi<=len(ref) and all(j in mapping for j in range(lo,hi)):
            idx=[mapping[j] for j in range(lo,hi)]
            if idx==list(range(idx[0],idx[0]+6)) and positions[mapping[left-1]]!=positions[mapping[left]]:
                t1=frames[positions[mapping[left-1]]];t2=frames[positions[mapping[left]]]
                dt=model.config.inputs_to_logits_ratio/16
                end=a+round(t1["end_offset"]*dt);start=a+round(t2["start_offset"]*dt)
                if start>=end and not any(x["start_offset"]<frames[positions[mapping[left+2]]]["end_offset"] and x["end_offset"]>frames[positions[mapping[left-3]]]["start_offset"] for x in unknown_spans):
                    row.update(status="ctc_candidate_only",left_end_ms=end,right_start_ms=start,candidate_mid_ms=round((end+start)/2),distance_to_gap_ms=max(end-old,old-start,0))
        rows.append(row)
        print("CTC_ROW_V10 "+json.dumps(row),flush=True)
    print("CTC_RESULT_V10 "+json.dumps({"language":LANG,"source_artifact":aid,"source_zip_sha256":digest,"model_id":model_id,"model_revision":info.sha,"weights_sha256":model_hash,"rows":rows,"count":len(rows),"actual_listening":False,"lexical_alignment_verified":False,"publish":False}),flush=True)
if __name__=="__main__":main()
