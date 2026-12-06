"""One-shot cloud preflight: no RTMP publish, no speech fallback, no key transmission."""
import json, os, random, signal, socket, ssl, subprocess, tempfile, time
from pathlib import Path
from urllib.parse import urlsplit
import live

def log(event, **fields):
    print(json.dumps(dict(event=event, **fields),ensure_ascii=True),flush=True)

def deadline(*_):
    raise TimeoutError("preflight deadline")

def check_encoder():
    seed=20261207
    seconds=6
    rng=random.Random(seed); history=[]; heads=0
    clean={k:v for k,v in os.environ.items() if not k.startswith("KICK_")}
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)/"check.mp4"
        cmd=["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-y",
             "-f","rawvideo","-pixel_format","rgb24","-video_size","1280x720","-framerate","1","-i","pipe:0",
             "-f","lavfi","-i","anullsrc=r=44100:cl=stereo",
             "-vf","fps=30","-c:v","libx264","-preset","ultrafast","-threads","1","-pix_fmt","yuv420p",
             "-b:v","2000k","-maxrate","2000k","-bufsize","4000k","-g","60",
             "-c:a","aac","-b:a","96k","-t",str(seconds),str(dest)]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=clean)
        try:
            for i in range(1,seconds+1):
                heads+=sum(rng.getrandbits(32).bit_count() for _ in range(1000))
                n=i*live.BATCH
                history.append(100*heads/n)
                verified=i==seconds and live.replay(seed,i)==heads
                if i==seconds and not verified:raise RuntimeError("Replay mismatch")
                proc.stdin.write(live.frame(n,heads,history,i,seconds,"offline",verified))
            proc.stdin.close()
            if proc.wait(timeout=15)!=0:raise RuntimeError("Encoder failed")
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=3)
        report=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(dest)],timeout=6,env=clean))
        v=next(s for s in report["streams"] if s["codec_type"]=="video")
        a=next(s for s in report["streams"] if s["codec_type"]=="audio")
        duration=float(report["format"]["duration"])
        assert (v["width"],v["height"],v["codec_name"],v["avg_frame_rate"],a["codec_name"])==(1280,720,"h264","30/1","aac")
        assert abs(duration-seconds)<0.15
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(dest),"-f","null","-"],check=True,timeout=8,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=clean)
        log("ENCODER_PASS",seconds=duration,frames=int(v["nb_frames"]),width=v["width"],height=v["height"],fps=v["avg_frame_rate"],video=v["codec_name"],audio=a["codec_name"],audio_kind="silent diagnostic only",trials=n,heads=heads,tails=n-heads,replay_match=verified,bytes=dest.stat().st_size)
def check_tls():
    # Validate only the configured ingest URL. Do not read, send, or print the key.
    u=urlsplit(os.environ.get("KICK_STREAM_URL",""))
    if u.scheme!="rtmps" or u.hostname!=live.HOST or u.port not in (None,443) or u.path.rstrip("/")!="/app" or u.username or u.password or u.query or u.fragment:
        log("INGEST_FORMAT_FAIL",public_stream=False)
        raise ValueError("Ingest URL mismatch")
    log("INGEST_FORMAT_PASS", key_present=bool(os.environ.get("KICK_STREAM_KEY")),public_stream=False)
    if not os.environ.get("KICK_STREAM_KEY"):
        log("KEY_MISSING",public_stream=False)
        raise ValueError("Key variable empty")
    context=ssl.create_default_context()
    with socket.create_connection((u.hostname,443),timeout=5) as raw:
        raw.settimeout(5)
        with context.wrap_socket(raw,server_hostname=u.hostname) as secured:
            log("TLS_PASS",protocol=secured.version(),certificate_verified=True,rtmp_publish=False,key_sent=False)
if __name__=="__main__":
    signal.signal(signal.SIGALRM,deadline);signal.signal(signal.SIGTERM,deadline)
    signal.alarm(45)
    try:
        log("PREFLIGHT_START",public_stream=False,deadline_seconds=45)
        if "--tls-only" not in __import__("sys").argv:
            check_encoder()
        check_tls()
        log("PREFLIGHT_PASS",public_stream=False)
    except Exception as err:
        log("PREFLIGHT_STOP",error_type=type(err).__name__,public_stream=False)
        raise SystemExit(1)
    finally:
        signal.alarm(0)
