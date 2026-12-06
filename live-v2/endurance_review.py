"""2700-second offline endurance harness reusing the accepted V4 renderer."""
import argparse, hashlib, json, math, os, random, resource, subprocess, time
from pathlib import Path
from fractions import Fraction
import av, numpy as np
import live, adaptive_review as speech
from realtime_review import EXPECTED, audit_inputs
SECONDS=2700
RATE=48000
FPS=30
def read_int(p):
    return int(Path(p).read_text().strip())
def main(out,bank):
    # Linux cgroup limits are accounted in OS pages. Never accept a larger limit.
    requested=500000000
    page=os.sysconf("SC_PAGE_SIZE")
    memory_limit_raw=Path("/sys/fs/cgroup/memory.max").read_text().strip()
    swap_limit_raw=Path("/sys/fs/cgroup/memory.swap.max").read_text().strip()
    cpu_raw=Path("/sys/fs/cgroup/cpu.max").read_text().strip()
    print(json.dumps({"event":"RESOURCE_LIMIT_OBSERVED","requested_memory_bytes":requested,"memory_max":memory_limit_raw,"page_size":page,"swap_max":swap_limit_raw,"cpu_max":cpu_raw}),flush=True)
    assert page>0 and memory_limit_raw.isdecimal(),("invalid memory limit",memory_limit_raw,page)
    memory_limit=int(memory_limit_raw)
    assert requested-page<memory_limit<=requested,("unsafe or unexpected memory cap",memory_limit,requested,page)
    assert swap_limit_raw=="0",("swap must be disabled",swap_limit_raw)
    quota,period=cpu_raw.split()
    assert quota.isdecimal() and int(quota)==int(period)>0,("CPU limit",cpu_raw)
    print(json.dumps({"event":"RESOURCE_LIMIT_PASS","effective_memory_limit_bytes":memory_limit,"cpu_limit":1,"swap_limit_bytes":0}),flush=True)
    out.mkdir(parents=True,exist_ok=True)
    report=audit_inputs(out,bank)
    clips={}
    for key in EXPECTED:
        pcm=np.asarray(speech.wavread(out/(key+".wav")),dtype=np.int16)
        clips[key]=np.repeat(np.repeat(pcm,2)[:,None],2,axis=1)
    path=out/"endurance.mp4"
    seed=20261207;rng=random.Random(seed);h=0;history=[];events=[];rows=[]
    active=None;cursor=0
    with av.open(str(path),"w",format="mp4") as container:
        v=container.add_stream("libx264",rate=FPS)
        v.width=1280;v.height=720;v.pix_fmt="yuv420p";v.bit_rate=2000000
        v.options={"preset":"ultrafast","tune":"zerolatency","threads":"2","g":"60","sc_threshold":"0"}
        a=container.add_stream("aac",rate=RATE);a.layout="stereo";a.bit_rate=96000
        start=time.monotonic()
        for sec in range(SECONDS):
            time.sleep(max(0,start+sec-time.monotonic()))
            observed=time.monotonic()-start
            assert 0<=observed-sec<2.0,("tick_lag",sec,observed)
            h+=sum(rng.getrandbits(32).bit_count() for _ in range(1000));n=(sec+1)*32000
            history.append(100*h/n)
            verified=sec==SECONDS-1 and live.replay(seed,sec+1)==h
            if sec==SECONDS-1:assert verified
            key="intro" if sec==0 else "caution" if sec%300==30 else speech.decision(n,h) if sec%60==15 else None
            if key:
                assert active is None
                active=key;cursor=0
                events.append({"second":sec,"clip":key,"n":n,"heads":h,"observed_elapsed":round(observed,4)})
            block=np.zeros((RATE,2),dtype=np.int16)
            if active:
                part=clips[active][cursor:cursor+RATE];block[:len(part)]=part;cursor+=len(part)
                if cursor==len(clips[active]):active=None
            pixels=np.frombuffer(live.frame(n,h,history,sec+1,SECONDS,"offline",verified),dtype=np.uint8).reshape(720,1280,3)
            frame=av.VideoFrame.from_ndarray(pixels,format="rgb24").reformat(format="yuv420p")
            for j in range(FPS):
                frame.pts=sec*FPS+j;frame.time_base=Fraction(1,FPS)
                for pkt in v.encode(frame):container.mux(pkt)
                part=block[j*(RATE//FPS):(j+1)*(RATE//FPS)]
                af=av.AudioFrame.from_ndarray(part.reshape(1,-1),format="s16",layout="stereo")
                af.sample_rate=RATE;af.pts=sec*RATE+j*(RATE//FPS);af.time_base=Fraction(1,RATE)
                for pkt in a.encode(af):container.mux(pkt)
            finished=time.monotonic()-start
            assert finished-sec<2.0,("encode_lag",sec,finished)
            row={"second":sec,"trials":n,"heads":h,"tick_lag":round(observed-sec,4),"processing_seconds":round(finished-observed,4)}
            rows.append(row)
            if sec%60==0 or sec==SECONDS-1:print(json.dumps(row),flush=True)
            if sec%60==0:assert path.stat().st_size<1000000000,"disk safety cap"
        time.sleep(max(0,start+SECONDS-time.monotonic()))
        assert active is None
        for stream in (v,a):
            for pkt in stream.encode(None):container.mux(pkt)
    elapsed=time.monotonic()-start
    assert SECONDS-.05<=elapsed<=SECONDS+4,elapsed
    p=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=20))
    v=next(x for x in p["streams"] if x["codec_type"]=="video");a=next(x for x in p["streams"] if x["codec_type"]=="audio")
    assert (v["width"],v["height"],v["avg_frame_rate"],int(v["nb_frames"]),a["codec_name"],a["sample_rate"],a["channels"])==(1280,720,"30/1",81000,"aac","48000",2)
    assert abs(float(p["format"]["duration"])-SECONDS)<.15
    # Decode in a bounded stream, never accumulate the 45-minute PCM in RAM.
    by_second={e["second"]:e for e in events};active_e=None;pieces=[]
    proc=subprocess.Popen(["ffmpeg","-v","error","-xerror","-i",str(path),"-map","0:a:0","-ac","1","-ar","48000","-f","s16le","-"],stdout=subprocess.PIPE)
    try:
        for sec in range(SECONDS):
            data=proc.stdout.read(RATE*2)
            assert len(data)==RATE*2,("short audio",sec)
            if sec in by_second:
                assert active_e is None
                active_e=by_second[sec];pieces=[]
            if active_e:
                pieces.append(data)
                expected=clips[active_e["clip"]][:,0].astype(np.float64)
                if sum(map(len,pieces))>=2*len(expected):
                    observed=np.frombuffer(b"".join(pieces),dtype=np.int16)[:len(expected)].astype(np.float64)
                    corr=float(np.dot(expected,observed)/math.sqrt(np.dot(expected,expected)*np.dot(observed,observed)))
                    assert math.isfinite(corr) and corr>=.95,(active_e,corr)
                    active_e["decoded_audio_correlation"]=round(corr,6)
                    if active_e["clip"] in ("near","high","low"):assert speech.decision(active_e["n"],active_e["heads"])==active_e["clip"]
                    active_e=None;pieces=[]
        assert active_e is None
        extra=proc.stdout.read(4096);assert len(extra)<=4096
        assert proc.wait(timeout=20)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    subprocess.run(["ffmpeg","-v","error","-xerror","-threads","2","-i",str(path),"-map","0:v:0","-f","null","-"],check=True,timeout=600)
    peak=read_int("/sys/fs/cgroup/memory.peak")
    assert peak<=memory_limit and len(rows)==SECONDS and n==86400000
    result={"event":"ENDURANCE_45M_PASS","seconds":elapsed,"frames":81000,"trials":n,"heads":h,"tails":n-h,"replay_match":verified,"voice_hashes_verified":6,"audio_events":events,"min_audio_correlation":min(e["decoded_audio_correlation"] for e in events),"max_tick_lag":max(x["tick_lag"] for x in rows),"max_processing_seconds":max(x["processing_seconds"] for x in rows),"memory_peak_bytes":peak,"cpu_limit":1,"memory_limit_bytes":memory_limit,"requested_memory_limit_bytes":requested,"page_size":page,"swap_limit_bytes":0,"public_stream":False,"human_listening_verified":False}
    (out/"endurance-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (out/"ticks.json").write_text(json.dumps(rows))
    print(json.dumps(result,ensure_ascii=False),flush=True)
    path.unlink()
    for k in EXPECTED:(out/(k+".wav")).unlink()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--bank",type=Path,required=True);a=p.parse_args()
    main(a.out,a.bank)
