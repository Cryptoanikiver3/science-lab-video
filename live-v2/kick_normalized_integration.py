"""Normalize only the official KICK base URL; one bounded integration test."""
import os,sys,json,time
from pathlib import Path
from urllib.parse import urlsplit
import kick_preflight as pre
import live
def normalized(s):
    u=urlsplit(s)
    if u.scheme!="rtmps" or u.hostname!=pre.HOST or u.port not in (443,None) or u.username or u.password or u.query or u.fragment or u.path not in ("","/","/app","/app/"):
        raise ValueError("Unexpected ingest")
    return "rtmps://"+pre.HOST+":443/app"
def main():
    base="rtmps://"+pre.HOST+":443"
    for suffix in ("","/","/app","/app/"):
        assert normalized(base+suffix)==base+"/app"
    for s in (base+"/other",base+"/app/key",base+"?x=1","rtmps://example.com/app","rtmp://"+pre.HOST+"/app"):
        try:normalized(s)
        except ValueError:continue
        raise AssertionError("invalid URL accepted")
    print(json.dumps({"event":"KICK_NORMALIZATION_TEST_PASS","cases":9}),flush=True)
    os.environ["KICK_STREAM_URL"]=normalized(os.environ.get("KICK_STREAM_URL",""))
    pre.probe()
    if sys.argv[1:]==["--integration-test"]:
        audio=Path(__file__).resolve().parent/"approved.mp3"
        live.validate_audio(audio)
        if os.environ.get("GITHUB_RUN_ATTEMPT")!="1" or os.environ.get("GITHUB_EVENT_NAME")!="push":
            raise ValueError("One-time push test only")
        if os.environ.get("LIVE_APPROVAL")!="PUBLIC_TEST_60_SECONDS" or os.environ.get("COST_LIMIT_CONFIRMED")!="YES":
            raise ValueError("Approval gates")
        print(json.dumps({"event":"KICK_INTEGRATION_START","duration_limit_seconds":60,"audio_hash_verified":True}),flush=True)
        live.run("kick",60,Path("/tmp/unused.mp4"),20261207,audio)
        print(json.dumps({"event":"KICK_INTEGRATION_ENCODER_COMPLETE","external_playback_verified":False}),flush=True)
if __name__=="__main__":
    try:main()
    except Exception as e:
        print(json.dumps({"event":"KICK_INTEGRATION_STOP","error_type":type(e).__name__}),flush=True)
        sys.exit(1)
