"""Offline AV acceptance on cloud; no network publishing, no fallback speech."""
import array, hashlib, json, math, os, subprocess, tempfile
from pathlib import Path
import live
def pcm(path,env):
    return array.array("h",subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(path),"-map","0:a:0","-ac","1","-ar","8000","-f","s16le","-"],timeout=8,env=env))
def main():
    audio=Path("/app/approved.mp3")
    live.validate_audio(audio)
    clean={k:v for k,v in os.environ.items() if not k.startswith("KICK_") and k not in ("LIVE_APPROVAL","COST_LIMIT_CONFIRMED")}
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/"av.mp4"
        subprocess.run(["python","live.py","--mode","offline","--seconds","20","--audio",str(audio),"--out",str(out)],env=clean,check=True,timeout=48)
        report=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(out)],env=clean,timeout=6))
        v=next(x for x in report["streams"] if x["codec_type"]=="video")
        a=next(x for x in report["streams"] if x["codec_type"]=="audio")
        duration=float(report["format"]["duration"])
        assert (v["width"],v["height"],v["codec_name"],v["avg_frame_rate"],int(v["nb_frames"]),a["codec_name"])==(1280,720,"h264","30/1",600,"aac")
        assert abs(duration-20)<0.15
        x=pcm(audio,clean)[::4]; y=pcm(out,clean)[::4][:len(x)]
        assert len(x)==len(y) and len(x)>20000
        correlation=sum(i*j for i,j in zip(x,y))/math.sqrt(sum(i*i for i in x)*sum(j*j for j in y))
        assert correlation>=0.98
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out),"-f","null","-"],check=True,timeout=10,env=clean)
        print(json.dumps(dict(event="AV_PASS",seconds=duration,frames=int(v["nb_frames"]),width=v["width"],height=v["height"],fps=v["avg_frame_rate"],audio=a["codec_name"],approved_audio_sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),audio_correlation=round(correlation,6),audio_kind="approved fixed sample",public_stream=False)),flush=True)
if __name__=="__main__":
    try:main()
    except Exception as e:
        print(json.dumps(dict(event="AV_STOP",error_type=type(e).__name__,public_stream=False)),flush=True)
        raise SystemExit(1)
