"""V1.1 independent-channel assembly. Review only; no network writes to SNS."""
import argparse, hashlib, json, math, re, shutil, subprocess, tempfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import video_engine_v7 as base

ROOT=Path(__file__).resolve().parents[1]
INTRO=ROOT/"brand/SCIENCE_LAB_Opening_4p8s.mp4"
INTRO_SHA="f6e7d516d79ced7d930550c064b76fd19567529740d922cced032b25fa888cdb"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return json.loads(p.read_text(encoding="utf-8"))
def cmd(args):
    subprocess.run(args,check=True)
def probe(p):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(p)]))
def streams(p):
    x=probe(p);v=next(s for s in x["streams"] if s["codec_type"]=="video");a=next(s for s in x["streams"] if s["codec_type"]=="audio")
    return v,a,float(x["format"]["duration"])
def stamp(ms):
    h,r=divmod(ms,3600000);m,r=divmod(r,60000);s,r=divmod(r,1000)
    return f"{h:02}:{m:02}:{s:02},{r:03}"
PAT=re.compile(r"(\d{2,}):(\d{2}):(\d{2}),(\d{3})")
def ms(s):
    h,m,s,f=map(int,PAT.fullmatch(s).groups());return ((h*60+m)*60+s)*1000+f
def srt_shift(src,dst,shift,duration):
    txt=src.read_text(encoding="utf-8-sig");n=0
    def line(m):
        nonlocal n
        a,b=ms(m[1]),ms(m[2]);assert 0<=a<b<=duration*1000+100
        n+=1
        return stamp(a+shift)+" --> "+stamp(b+shift)
    result=re.sub(r"(?m)^("+PAT.pattern.replace("(", "(?:")+") --> ("+PAT.pattern.replace("(", "(?:")+")$",line,txt)
    assert n>0 and n==txt.count("-->"),str(src)
    dst.write_text(result,encoding="utf-8")
    return n
def write_srt(p,cues):
    p.write_text("\n\n".join(f"{i}\n{stamp(round(a*1000))} --> {stamp(round(b*1000))}\n{t}" for i,(a,b,t) in enumerate(cues,1))+"\n",encoding="utf-8")
def japanese_review_slide(ep,i,sim,portrait=False):
    """V1.1 editorial repair: COUNT explains six tosses, not the ten-toss experiment."""
    im=base.slide(ep,i,sim,portrait)
    if ep["scenes"][i][0]!="COUNT":
        return im
    from PIL import ImageDraw, ImageFont
    draw=ImageDraw.Draw(im)
    w,h=im.size
    top,bottom=355,1190 if portrait else 760
    draw.rounded_rectangle((70,top,w-70,bottom),25,fill="#172B3B")
    font=ImageFont.truetype(base.FONT,62 if portrait else 66,index=0)
    for y,label,color in [(top+(bottom-top)*.24,"C(6, 3) = 20","#3DDAC1"),(top+(bottom-top)*.65,"C(6, 6) = 1","#E0A45A")]:
        draw.text((w//2,int(y)),label,font=font,fill=color,anchor="mm")
    return im

def japanese(src,work):
    ep=read(ROOT/"episodes/coin-intuition-01.json");cfg=read(ROOT/"episodes/coin-intuition-01.v14-audio.json");r=read(src/"report.json")
    assert r["language"]=="ja" and r["owner_approved_sample"]=="V14 H" and r["technical_pass"] and r["asr_screen_pass"]
    assert r["episode_sha256"]==sha(ROOT/"episodes/coin-intuition-01.json") and r["config_sha256"]==sha(ROOT/"episodes/coin-intuition-01.v14-audio.json")
    assert sha(src/"review.mp3")==r["review_mp3_sha256"]
    assert [s["scene"] for s in r["scenes"]]==list(range(16))
    sim=base.simulation();work.mkdir();rows=[]
    for i,s in enumerate(r["scenes"]):
        wav=src/f"scene-{i:02}.wav";assert sha(wav)==s["sha256"] and s["reference"]==cfg["japanese_narration"][i]
        duration=math.ceil((s["duration"]+.65+ep["scenes"][i][5])*base.FPS)/base.FPS
        rows.append((wav,duration,s["cues"],s["duration"]))
    indices=list(ep["short_indices"])
    while sum(rows[i][1] for i in indices)<30 and indices[-1]+1<len(rows) and sum(rows[i][1] for i in indices+[indices[-1]+1])<=60:indices.append(indices[-1]+1)
    for kind,seq in [("main",list(range(16))),("short",indices)]:
        clips=[];cues=[];offset=0
        for i in seq:
            wav,duration,sc,sd=rows[i];img=work/f"{kind}-{i}.png";clip=work/f"{kind}-{i}.mp4"
            japanese_review_slide(ep,i,sim,kind=="short").save(img);base.make_clip(img,wav,duration,clip);clips.append(clip)
            for a,b,t in sc:
                assert 0<=a<min(b,sd)<=sd
                cues.append((offset+a,offset+min(b,sd),t))
            offset+=duration
        base.concat(clips,work/f"{kind}.mp4");write_srt(work/f"{kind}.ja.srt",cues)
        for p in clips:p.unlink()
        for p in work.glob(f"{kind}-*.png"):p.unlink()
    base.slide(ep,0,sim).save(work/"thumbnail.jpg",quality=92)
    return {"episode_id":ep["id"],"language":"ja","metrics":{k:base.verify(work/f"{k}.mp4",(1920,1080) if k=="main" else (1080,1920),1,180 if k=="short" else 1000) for k in ("main","short")},"short_origin":{"indices":indices},"source_review_mp3_sha256":r["review_mp3_sha256"],"source_report_sha256":sha(src/"report.json"),"experiment":sim,"publish":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--lang",choices=["ja","en","zh","es"],required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--source-artifact",required=True);a=p.parse_args()
    assert sha(INTRO)==INTRO_SHA and INTRO.stat().st_size==1551431
    v,au,d=streams(INTRO);assert (v["width"],v["height"])==(1920,1080) and abs(d-4.8)<.06
    a.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as td:
        src=a.source
        if a.lang=="ja":
            original=src;src=Path(td)/"ja";m=japanese(original,src)
        else:
            m=read(src/"manifest.json")
            assert m["schema_version"]==16 and m["review_only"] and m["visual_language"]==a.lang and m["language"]==a.lang and m["publish"] is False
        assert m["episode_id"]=="coin-intuition-01"
        for k in ("main","short"):assert sha(src/f"{k}.mp4")==m["metrics"][k]["sha256"]
        main=src/"main.mp4";short=src/"short.mp4";v,aud,old=streams(main)
        assert (v["width"],v["height"])==(1920,1080)
        # Make a frame-aligned body; both sound streams get a common sample rate and
        # explicit duration. No speech speed change; intro precedes body once.
        body=math.ceil(old*30)/30
        filt=f"[0:v]fps=30,format=yuv420p,tpad=stop_mode=clone:stop_duration=0.1,trim=duration=4.8,setpts=PTS-STARTPTS[v0];[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono,apad,atrim=duration=4.8,asetpts=PTS-STARTPTS[a0];[1:v]fps=30,format=yuv420p,tpad=stop_mode=clone:stop_duration=0.1,trim=duration={body},setpts=PTS-STARTPTS[v1];[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono,apad,atrim=duration={body},asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
        iso={"ja":"jpn","en":"eng","zh":"zho","es":"spa"}[a.lang]
        cmd(["ffmpeg","-v","error","-nostdin","-i",str(INTRO),"-i",str(main),"-filter_complex_threads","2","-filter_complex",filt,"-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","20","-threads","2","-c:a","aac","-b:a","192k","-metadata:s:a:0",f"language={iso}","-movflags","+faststart",str(a.out/"main.mp4")])
        shutil.copyfile(short,a.out/"short.mp4");shutil.copyfile(src/"thumbnail.jpg",a.out/"thumbnail.jpg")
        vc,ac,new=streams(a.out/"main.mp4")
        assert abs(new-old-4.8)<.15 and abs(float(vc["duration"])-float(ac["duration"]))<.15
        assert sha(a.out/"short.mp4")==sha(short)
        counts={}
        for pth in sorted(src.glob("main.*.srt")):counts[pth.name]=srt_shift(pth,a.out/pth.name,4800,old)
        for pth in sorted(src.glob("short.*.srt")):counts[pth.name]=srt_shift(pth,a.out/pth.name,0,streams(short)[2])
        assert f"main.{a.lang}.srt" in counts and f"short.{a.lang}.srt" in counts
        for k in ("main","short"):
            cmd(["ffmpeg","-v","error","-xerror","-threads","2","-i",str(a.out/f"{k}.mp4"),"-f","null","-"])
        report={"schema":"V1.1-review-assembly","episode_id":m["episode_id"],"language":a.lang,"source_artifact":a.source_artifact,"source_main_sha256":sha(main),"source_short_sha256":sha(short),"source_intro_sha256":INTRO_SHA,"intro_seconds":4.8,"source_main_duration":old,"output_main_duration":new,"subtitle_counts":counts,"short_origin":m["short_origin"],"files":{p.name:sha(p) for p in sorted(a.out.iterdir()) if p.is_file()},"assembly_technical_pass":True,"scientific_editorial_review_verified":False,"final_listening_verified":False,"publication_allowed":False,"publish":False}
        (a.out/"assembly-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
