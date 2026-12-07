"""V6 local RTMP ingest proof. Loopback only; no public target or secrets accepted."""
import argparse, array, fractions, hashlib, json, math, random, time, subprocess
from pathlib import Path
import adaptive_review as speech
import live

RATE=48000
FPS=30
SECONDS=60
EXPECTED={
 "intro":"35f7f124bf5d8b2cf3b7e8c864dfd7b87fba1f60571b5b926c9a01720a5d7769",
 "near":"8e7c7ad71a515e4ba867c4726cb74b161cac27a1baddf8ece420cfdcb37843c3",
 "high":"c7f62bd7fcfd811b0c378c2e053fde63e6b0e020e0fc1fb440613f95486e3021",
 "low":"fde0c9947a99eda5ad7e18557f2db6d5d038480ef54d2fdf3f9f7aa892127c95",
 "caution":"469d65df6f0d0b1754e4f80484fdd862d06135278f7b72f775709b4dc21687a4",
 "end":"29732129c5bc08a50e11e203e5166a003c9c372a638b75219946422b9438c008"
}
def audit_inputs(out,bank):
    import shutil
    report=json.loads((bank/"report.json").read_text())["clips"]
    for key,want in EXPECTED.items():
        p=bank/(key+".wav")
        assert report[key]["sha256"]==want==hashlib.sha256(p.read_bytes()).hexdigest(),key
        shutil.copyfile(p,out/(key+".wav"))
    return report

def main(out,bank):
    import av,numpy as np,subprocess
    from fractions import Fraction
    out.mkdir(parents=True,exist_ok=True)
    n_cases=speech.check()
    report=audit_inputs(out,bank)
    clips={}
    for k in EXPECTED:
        pcm=np.asarray(speech.wavread(out/(k+".wav")),dtype=np.int16)
        # Fixed factor resampling, same clip and duration; no new synthesis during playback.
        pcm=np.repeat(pcm,2)
        clips[k]=np.repeat(pcm[:,None],2,axis=1)
    path=out/"received.mp4";events=[];rows=[];history=[];h=0
    endpoint="rtmp://127.0.0.1:19350/live/science-local"
    receiver=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","error","-listen","1","-i",endpoint,"-map","0:v:0","-map","0:a:0","-c","copy","-y",str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    time.sleep(0.8)
    assert receiver.poll() is None,"receiver startup"
    seed=20261207;rng=random.Random(seed)
    active=None;cursor=0
    try:
        container=av.open(endpoint,"w",format="flv",options={"flvflags":"no_duration_filesize"},timeout=8)
    except BaseException:
        receiver.kill();receiver.communicate(timeout=5);raise
    try:
        video=container.add_stream("libx264",rate=FPS)
        video.width=1280;video.height=720;video.pix_fmt="yuv420p";video.bit_rate=2000000
        video.options={"preset":"ultrafast","tune":"zerolatency","threads":"2","g":"60","sc_threshold":"0","maxrate":"2000k","bufsize":"4000k","x264-params":"nal-hrd=cbr"}
        audio=container.add_stream("aac",rate=RATE)
        audio.layout="stereo";audio.bit_rate=96000
        start=time.monotonic()
        for sec in range(SECONDS):
            due=start+sec
            time.sleep(max(0,due-time.monotonic()))
            observed=time.monotonic()-start
            assert 0<=observed-sec<2.0,("tick_lag",sec,observed)
            h+=sum(rng.getrandbits(32).bit_count() for _ in range(1000))
            n=(sec+1)*32000
            history.append(100*h/n)
            verified=sec==SECONDS-1 and live.replay(seed,sec+1)==h
            if sec==SECONDS-1:assert verified
            key="intro" if sec==0 else speech.decision(n,h) if sec in (15,45) else "caution" if sec==30 else None
            if key:
                assert active is None,("overlap",sec)
                active=key;cursor=0
                events.append({"second":sec,"clip":key,"n":n,"heads":h,"observed_elapsed":round(observed,4)})
            # One real-time tick provides exactly one second of audio, using the current decision.
            block=np.zeros((RATE,2),dtype=np.int16)
            if active:
                part=clips[active][cursor:cursor+RATE]
                block[:len(part)]=part;cursor+=len(part)
                if cursor==len(clips[active]):active=None
            pixels=np.frombuffer(live.frame(n,h,history,sec+1,SECONDS,"offline",verified),dtype=np.uint8).reshape(720,1280,3)
            frame=av.VideoFrame.from_ndarray(pixels,format="rgb24").reformat(format="yuv420p")
            # Interleave audio with video. Each tick's packets are encoded before the next tick.
            for j in range(FPS):
                frame.pts=sec*FPS+j;frame.time_base=Fraction(1,FPS)
                for pkt in video.encode(frame):container.mux(pkt)
                part=block[j*(RATE//FPS):(j+1)*(RATE//FPS)]
                af=av.AudioFrame.from_ndarray(part.reshape(1,-1),format="s16",layout="stereo")
                af.sample_rate=RATE;af.pts=sec*RATE+j*(RATE//FPS);af.time_base=Fraction(1,RATE)
                for pkt in audio.encode(af):container.mux(pkt)
            finished=time.monotonic()-start
            assert finished-sec<2.0,("encode_lag",sec,finished)
            row={"second":sec,"trials":n,"heads":h,"tick_lag":round(observed-sec,4),"processing_seconds":round(finished-observed,4)}
            rows.append(row);print(json.dumps(row),flush=True)
        time.sleep(max(0,start+SECONDS-time.monotonic()))
        assert active is None
        for stream in (video,audio):
            for pkt in stream.encode(None):container.mux(pkt)
    finally:
        container.close()
        try:_,err=receiver.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            receiver.kill();receiver.communicate(timeout=5);raise
        assert receiver.returncode==0,("receiver failure",err.decode("utf-8","replace")[-400:])
    elapsed=time.monotonic()-start
    assert SECONDS-.05<=elapsed<=SECONDS+20,elapsed
    p=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=10))
    v=next(x for x in p["streams"] if x["codec_type"]=="video");a=next(x for x in p["streams"] if x["codec_type"]=="audio")
    assert (v["width"],v["height"],v["avg_frame_rate"],int(v["nb_frames"]),a["codec_name"],a["sample_rate"],a["channels"])==(1280,720,"30/1",1800,"aac","48000",2)
    assert abs(float(p["format"]["duration"])-60)<.15
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"],check=True,timeout=30)
    # Decode actual AAC and check selected clip signal at its presentation timestamp.
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-ac","1","-ar","48000","-f","s16le","-"],timeout=30)
    decoded=np.frombuffer(raw,dtype=np.int16).astype(np.float64)
    for e in events:
        expected=clips[e["clip"]][:,0].astype(np.float64)
        ix=e["second"]*RATE
        # RTMP/FLV uses millisecond timestamps; report any transport shift independently.
        # Padding covers the beginning of the first clip without dropping its samples.
        limit=2400
        padded=np.pad(decoded,(limit,limit))
        segment=padded[ix:ix+len(expected)+2*limit]
        assert len(segment)==len(expected)+2*limit
        size=1<<(len(segment)+len(expected)-2).bit_length()
        cross=np.fft.irfft(np.fft.rfft(segment,size)*np.conj(np.fft.rfft(expected,size)),size)[:2*limit+1]
        idx=int(np.argmax(cross))
        observed=segment[idx:idx+len(expected)]
        corr=float(np.dot(expected,observed)/math.sqrt(np.dot(expected,expected)*np.dot(observed,observed)))
        lag=idx-limit
        assert math.isfinite(corr) and corr>=.95 and abs(lag)<=limit,(e,corr,lag)
        e["decoded_audio_correlation"]=round(corr,6)
        e["transport_shift_ms"]=round(lag*1000/RATE,4)
        if e["clip"] in ("near","high","low"):assert speech.decision(e["n"],e["heads"])==e["clip"]
    assert len(rows)==60 and rows[-1]["trials"]==1920000
    result={"event":"LOCAL_RTMP_AV_PASS","receiver_verified":True,"transport":"rtmp_loopback","max_audio_transport_shift_ms":max(abs(e["transport_shift_ms"]) for e in events),"seconds":elapsed,"frames":1800,"trials":n,"heads":h,"tails":n-h,"replay_match":verified,"decision_cases_pass":n_cases,"audio_hashes_verified":len(EXPECTED),"max_tick_lag":max(x["tick_lag"] for x in rows),"max_processing_seconds":max(x["processing_seconds"] for x in rows),"events":events,"public_stream":False,"human_listening_verified":False}
    (out/"local-rtmp-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (out/"ticks.json").write_text(json.dumps(rows))
    print(json.dumps(result,ensure_ascii=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,default=Path("realtime-review"));p.add_argument("--bank",type=Path,required=True);a=p.parse_args()
    main(a.out,a.bank)
