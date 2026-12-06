"""Explicit short-lived launch authorization for one 60-second public test.
Default is offline gate self-test. This never authorizes cost or public streaming itself.
An expired authorization must fail closed on redeploy.
"""
import argparse, json, os, time
from pathlib import Path
import live

def window(expires, now):
    if not 0 < expires-now <= 180:
        raise ValueError("Missing, expired, or excessive launch window")

def self_test():
    now=100000
    window(now+1,now)
    window(now+180,now)
    for expires in (now-1,now,now+181):
        try:window(expires,now)
        except ValueError:continue
        raise AssertionError("Invalid window accepted")
    live.validate_audio(Path("/app/approved.mp3"))
    print(json.dumps({"event":"LAUNCH_GUARD_PASS","window_cases":5,"audio_verified":True,"public_stream":False}),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--launch",action="store_true")
    p.add_argument("--expires",type=int)
    a=p.parse_args()
    if not a.launch:
        self_test()
        return
    window(a.expires or 0,time.time())
    # Both independent gates must already be supplied by the operator.
    if os.getenv("LIVE_APPROVAL")!="PUBLIC_TEST_60_SECONDS" or os.getenv("COST_LIMIT_CONFIRMED")!="YES":
        raise ValueError("Public and budget authorization required")
    live.validate_audio(Path("/app/approved.mp3"))
    live.target(os.environ)
    window(a.expires,time.time())
    print(json.dumps({"event":"PUBLIC_TEST_BEGIN","max_media_seconds":60,"authorization_expires":a.expires}),flush=True)
    live.run("kick",60,Path("/tmp/unused.mp4"),20261207,Path("/app/approved.mp3"))
    print(json.dumps({"event":"PUBLIC_TEST_ENCODER_FINISHED","receiver_playback_verified":False}),flush=True)

if __name__=="__main__":
    try:main()
    except Exception as e:
        print(json.dumps({"event":"LAUNCH_STOP","error_type":type(e).__name__}),flush=True)
        raise SystemExit(1)
