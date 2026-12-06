"""KICK preflight: validate configuration privately; TLS handshake only; never publish."""
import json, os, re, signal, socket, ssl, time
from urllib.parse import urlsplit

HOST = "fa723fc1b171.global-contribute.live-video.net"
def validate(env):
    try:
        u=urlsplit(env.get("KICK_STREAM_URL",""))
        k=env.get("KICK_STREAM_KEY","")
        ok=(u.scheme=="rtmps" and u.hostname==HOST and u.port in (None,443)
            and u.path.rstrip("/") == "/app" and not any((u.username,u.password,u.query,u.fragment))
            and re.fullmatch(r"[A-Za-z0-9_-]{8,512}",k) is not None)
    except (TypeError,ValueError):
        ok=False
    if not ok: raise ValueError("Invalid ingest configuration")
def self_test():
    base={"KICK_STREAM_URL":"rtmps://"+HOST+":443/app","KICK_STREAM_KEY":"synthetic_test_key"}
    validate(base)
    bad=[{},dict(base,KICK_STREAM_KEY=""),dict(base,KICK_STREAM_KEY="bad/key"),dict(base,KICK_STREAM_URL="rtmps://example.com/app"),dict(base,KICK_STREAM_URL="rtmp://"+HOST+"/app"),dict(base,KICK_STREAM_URL="rtmps://"+HOST+":444/app"),dict(base,KICK_STREAM_URL="rtmps://"+HOST+"/app?secret=x"),dict(base,KICK_STREAM_URL="rtmps://"+HOST+"/wrong"),dict(base,KICK_STREAM_URL="rtmps://user@"+HOST+"/app")]
    for env in bad:
        try:validate(env)
        except ValueError:continue
        raise AssertionError("Invalid configuration accepted")
    print(json.dumps({"event":"PREFLIGHT_SELF_TEST_PASS","cases":1+len(bad),"public_stream":False}),flush=True)
def probe():
    self_test()
    validate(os.environ)
    start=time.monotonic()
    ctx=ssl.create_default_context()
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    with socket.create_connection((HOST,443),timeout=7) as raw:
        with ctx.wrap_socket(raw,server_hostname=HOST) as tls:
            tls.settimeout(5)
            print(json.dumps({"event":"KICK_TLS_PASS","tls_version":tls.version(),"elapsed_seconds":round(time.monotonic()-start,3),"url_shape_valid":True,"key_shape_valid":True,"key_sent":False,"rtmp_publish_attempted":False,"public_stream":False}),flush=True)
    # No RTMP handshake, authentication, media or application bytes are sent.
if __name__=="__main__":
    import sys
    def deadline(*_):raise TimeoutError("Deadline")
    signal.signal(signal.SIGALRM,deadline)
    signal.alarm(20)
    try:
        if sys.argv[1:]==["--probe"]:probe()
        elif not sys.argv[1:]:self_test()
        else:raise ValueError("Unknown command")
    except Exception as e:
        print(json.dumps({"event":"PREFLIGHT_STOP","error_type":type(e).__name__,"public_stream":False}),flush=True)
        raise SystemExit(1)
    finally:signal.alarm(0)
