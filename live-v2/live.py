import argparse, hashlib, json, os, random, re, signal, subprocess, time
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageDraw, ImageFont
SHA='4ac8f7263f84701793105a7672dd0a717310808d3985254d19be8de7a2d33872'
BATCH=32000
HOST='fa723fc1b171.global-contribute.live-video.net'
def validate_audio(p):
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=SHA: raise ValueError('Approved audio unavailable')
def target(env):
    if env.get('LIVE_APPROVAL')!='PUBLIC_TEST_60_SECONDS' or env.get('COST_LIMIT_CONFIRMED')!='YES': raise ValueError('Approval missing')
    u=urlsplit(env.get('KICK_STREAM_URL','')); k=env.get('KICK_STREAM_KEY','')
    if u.scheme!='rtmps' or u.hostname!=HOST or u.port not in (None,443) or u.path.rstrip('/')!='/app' or u.username or u.password or u.query or u.fragment or not re.fullmatch(r'[A-Za-z0-9_-]{8,512}',k): raise ValueError('Invalid ingest')
    return u.geturl().rstrip('/')+'/'+k
def replay(seed,seconds):
    r=random.Random(seed)
    return sum(bin(r.getrandbits(32)).count('1') for _ in range(seconds*1000))
def frame(n,h,history,i,seconds,mode,verified):
    im=Image.new('RGB',(1280,720),'#081521');d=ImageDraw.Draw(im)
    def t(x,y,s,size=24,c='#e1edf5',bold=False):
        d.text((x,y),s,font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',size),fill=c)
    t(48,28,'SCIENCE LAB',45,bold=True);t(48,88,'HUMAN x AI / LIVE RESEARCH',22,'#65d9e8');t(930,48,'OFFLINE REVIEW' if mode=='offline' else 'PUBLIC TEST',25,'#65d9e8',True)
    d.line((48,126,1232,126),fill='#315064',width=2);t(48,150,'Does the frequency converge to 50%?',34,bold=True);t(48,202,'Independent fair coin model | pseudorandom simulation',23,'#9ab3c5')
    for x,label,value,sub in [(48,'TRIALS',f'{n:,}',f'Heads: {h:,}'),(645,'OBSERVED HEADS',f'{100*h/n:.4f}%',f'Tails: {n-h:,} | Theory: 50%')]:
        d.rounded_rectangle((x,250,x+587,375),radius=12,fill='#142b3b');t(x+20,261,label,19,'#91b8cc');t(x+20,290,value,40,'#74e0d3',True);t(x+20,340,sub,19)
    lo=min(48,min(history));hi=max(52,max(history));left,top,right,bottom=105,416,1220,590
    for p in (48,49,50,51,52):
        y=bottom-(p-lo)*(bottom-top)/(hi-lo);d.line((left,y,right,y),fill='#9e8450' if p==50 else '#254154',width=2 if p==50 else 1);t(48,int(y)-10,f'{p}%',15,'#9ab3c5')
    pts=[(left+(right-left)*j/max(seconds-1,1),bottom-(p-lo)*(bottom-top)/(hi-lo)) for j,p in enumerate(history)]
    if len(pts)>1:d.line(pts,fill='#74e0d3',width=4)
    x,y=pts[-1];d.ellipse((x-5,y-5,x+5,y+5),fill='#74e0d3');t(48,610,f'Second {i}/{seconds} | '+('REPLAY MATCH' if verified else 'Calculating'),20)
    t(48,655,'Connect. Discover.',28,'#74e0d3',True);t(425,661,'VOICEVOX: Kasukabe Tsumugi | simulation, not a discovery',19,'#9ab3c5')
    return im.tobytes()
def run(mode,seconds,out,seed,audio):
    if not 16<=seconds<=60 or (mode=='kick' and seconds!=60):raise ValueError('Duration outside test limit')
    validate_audio(audio);dest=target(os.environ) if mode=='kick' else str(out)
    rng=random.Random(seed);h=0;history=[];proc=None
    def stop(*_):raise TimeoutError('Stopped')
    signal.signal(signal.SIGALRM,stop);signal.signal(signal.SIGTERM,stop);signal.alarm(seconds+25)
    try:
        cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-f','rawvideo','-pixel_format','rgb24','-video_size','1280x720','-framerate','1','-i','pipe:0','-i',str(audio),'-af','apad','-vf','fps=30','-c:v','libx264','-preset','ultrafast','-threads','2','-pix_fmt','yuv420p','-b:v','2000k','-minrate','2000k','-maxrate','2000k','-bufsize','4000k','-x264-params','nal-hrd=cbr','-g','60','-keyint_min','60','-sc_threshold','0','-c:a','aac','-b:a','96k','-ar','44100','-ac','2','-t',str(seconds),'-f','flv' if mode=='kick' else 'mp4',dest]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env={k:v for k,v in os.environ.items() if not k.startswith('KICK_') and k!='LIVE_APPROVAL'})
        start=time.monotonic()
        for i in range(1,seconds+1):
            if proc.poll() is not None:raise RuntimeError('Encoder stopped')
            h+=sum(rng.getrandbits(32).bit_count() for _ in range(1000));n=i*BATCH;history.append(100*h/n)
            verified=i==seconds and replay(seed,i)==h
            if i==seconds and not verified:raise RuntimeError('Replay mismatch')
            proc.stdin.write(frame(n,h,history,i,seconds,mode,verified));proc.stdin.flush()
            print(json.dumps(dict(second=i,trials=n,heads=h,tails=n-h,replay_match=verified)),flush=True)
            if mode=='kick':
                delay=start+i-time.monotonic()
                if delay>0:time.sleep(delay)
                elif delay < -3:raise RuntimeError('Realtime lag')
        proc.stdin.close()
        if proc.wait(timeout=12)!=0:raise RuntimeError('Encode failed')
        print(json.dumps(dict(status='completed',mode=mode,trials=n,heads=h,tails=n-h,seed=seed,replay_match=verified)),flush=True)
    finally:
        signal.alarm(0)
        if proc is not None and proc.poll() is None:proc.kill();proc.wait(timeout=5)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['check','offline','kick'],default='check');p.add_argument('--seconds',type=int,default=20);p.add_argument('--out',type=Path,default=Path('/tmp/science-preview.mp4'));p.add_argument('--audio',type=Path,default=Path('/app/approved.mp3'));p.add_argument('--seed',type=int,default=20261207);a=p.parse_args()
    try:
        if a.mode=='check':
            r=random.Random(a.seed);assert replay(a.seed,1)==sum(r.getrandbits(32).bit_count() for _ in range(1000));print('CHECK OK: no stream')
        else:run(a.mode,a.seconds,a.out,a.seed,a.audio)
    except Exception as e:print('STOP:',type(e).__name__,flush=True);raise SystemExit(1)
