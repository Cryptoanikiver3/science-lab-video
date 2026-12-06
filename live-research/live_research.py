import argparse, json, os, random, re, signal, subprocess, tempfile, time, wave
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageDraw, ImageFont

W,H=1280,720
BATCH=32000
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def font(size,bold=False): return ImageFont.truetype(BOLD if bold else FONT,size)
def target():
    if os.environ.get('LIVE_APPROVAL')!='PUBLIC_TEST_60_SECONDS': raise ValueError('Public test not authorized')
    u=urlsplit(os.environ.get('KICK_STREAM_URL',''))
    k=os.environ.get('KICK_STREAM_KEY','')
    if (u.scheme!='rtmps' or not (u.hostname or '').endswith('.global-contribute.live-video.net') or u.port not in (None,443) or u.path.rstrip('/')!='/app' or u.username or u.password or u.query or u.fragment or not re.fullmatch(r'[A-Za-z0-9_-]{8,512}',k)): raise ValueError('Invalid ingest configuration')
    return u.geturl().rstrip('/')+'/'+k

def reproduce(seed,seconds):
    rng=random.Random(seed)
    return sum(bin(rng.getrandbits(32)).count('1') for _ in range(seconds*(BATCH//32)))

def frame(n,heads,history,seed,elapsed,duration,mode,verified):
    im=Image.new('RGB',(W,H),'#081521'); d=ImageDraw.Draw(im)
    def t(x,y,s,size=24,c='#dbeafe',b=False): d.text((x,y),s,font=font(size,b),fill=c)
    t(48,28,'SCIENCE LAB',45,'#f1f5f9',True); t(48,86,'HUMAN x AI  /  LIVE RESEARCH',21,'#65d9e8')
    t(960,40,'PUBLIC TEST' if mode=='kick' else 'OFFLINE TEST',25,'#65d9e8',True)
    d.line((48,125,1232,125),fill='#315064',width=2)
    t(48,145,'Does the frequency converge to 50%?',34,b=True)
    t(48,195,'Fair independent simulated coin tosses | pseudorandom experiment',21,'#9ab3c5')
    for x,label,value,sub in [(48,'TRIALS',f'{n:,}',f'Heads: {heads:,}'),(645,'OBSERVED HEADS',f'{100*heads/n:.4f}%',f'Tails: {n-heads:,} | Theory: 50%')]:
        d.rounded_rectangle((x,245,x+587,365),radius=12,fill='#142b3b');t(x+20,255,label,19,'#91b8cc');t(x+20,281,value,40,'#74e0d3',True);t(x+20,332,sub,19)
    left,top,right,bottom=105,406,1220,586
    for p in (48,49,50,51,52):
        y=bottom-(p-48)*(bottom-top)/4
        d.line((left,y,right,y),fill='#9e8450' if p==50 else '#254154',width=2 if p==50 else 1);t(48,int(y)-10,f'{p}%',15,'#9ab3c5')
    pts=[]
    for i,p in enumerate(history):
        x=left+(right-left)*i/max(duration-1,1);y=bottom-(max(48,min(52,p))-48)*(bottom-top)/4;pts.append((x,y))
    if len(pts)>1:d.line(pts,fill='#74e0d3',width=4)
    x,y=pts[-1];d.ellipse((x-5,y-5,x+5,y+5),fill='#74e0d3')
    t(48,605,f'Second {elapsed}/{duration}  |  Seed: {seed}  |  '+('REPLAY MATCH' if verified else 'Calculating'),20)
    t(48,655,'Connect. Discover.',28,'#74e0d3',True);t(470,663,'Chart range: 48-52%; simulation, not a new discovery.',18,'#9ab3c5')
    return im.tobytes()

def narration(path,duration):
    import shutil
    voice=shutil.which('espeak-ng') or shutil.which('espeak')
    if not voice: raise RuntimeError('Speech synthesizer missing')
    rate=22050; buf=bytearray(duration*rate*2)
    lines=[(0,'Science Lab. We simulate independent fair coin tosses.'),(12,'Each result has probability one half. The observed fraction can fluctuate.'),(34,'With more trials, large deviations become less likely. This does not predict the next toss.'),(51,'We replay the same seed using another counting method to check the calculation.')]
    for offset,msg in lines:
        if offset>=duration:continue
        p=path.parent/f'voice{offset}.wav';subprocess.run([voice,'-v','en-us','-s','155','-w',str(p),msg],check=True,timeout=8,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        with wave.open(str(p),'rb') as f:
            if (f.getframerate(),f.getnchannels(),f.getsampwidth())!=(rate,1,2):raise RuntimeError('Unexpected speech format')
            data=f.readframes(f.getnframes());start=offset*rate*2;end=min(len(buf),start+len(data));buf[start:end]=data[:end-start]
    with wave.open(str(path),'wb') as f:f.setparams((1,2,rate,0,'NONE','not compressed'));f.writeframes(buf)

def run(mode,duration,out,seed):
    if not 1<=duration<=60:raise ValueError('V1 limit: 60 seconds')
    dest=target() if mode=='kick' else str(out)
    if mode=='kick' and duration!=60:raise ValueError('Public test must be 60 seconds')
    rng=random.Random(seed);heads=0;history=[];proc=None
    def timeout(*_):raise TimeoutError('Session deadline')
    signal.signal(signal.SIGALRM,timeout);signal.signal(signal.SIGTERM,timeout);signal.alarm(duration+35)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            audio=Path(tmp)/'narration.wav';narration(audio,duration)
            cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}','-framerate','1','-i','pipe:0','-i',str(audio),'-vf','fps=30','-c:v','libx264','-preset','ultrafast','-threads','2','-pix_fmt','yuv420p','-b:v','2500k','-minrate','2500k','-maxrate','2500k','-bufsize','5000k','-x264-params','nal-hrd=cbr','-g','60','-keyint_min','60','-sc_threshold','0','-c:a','aac','-b:a','96k','-ar','44100','-ac','2','-t',str(duration),'-f','flv' if mode=='kick' else 'mp4',dest]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env={k:v for k,v in os.environ.items() if not k.startswith('KICK_') and k!='LIVE_APPROVAL'})
            start=time.monotonic();verified=False
            for i in range(1,duration+1):
                if proc.poll() is not None:raise RuntimeError('Encoder stopped early')
                heads+=sum(rng.getrandbits(32).bit_count() for _ in range(BATCH//32));n=i*BATCH;history.append(100*heads/n)
                if i==duration:
                    verified=reproduce(seed,i)==heads
                    if not verified:raise RuntimeError('Replay mismatch')
                proc.stdin.write(frame(n,heads,history,seed,i,duration,mode,verified));proc.stdin.flush()
                print(json.dumps({'second':i,'trials':n,'heads':heads,'tails':n-heads,'replay_match':verified}),flush=True)
                delay=start+i-time.monotonic()
                if delay>0:time.sleep(delay)
                elif delay < -3:raise RuntimeError('Encoder fell behind realtime')
            proc.stdin.close()
            if proc.wait(timeout=12)!=0:raise RuntimeError('Encoder failed')
            print(json.dumps({'status':'completed','mode':mode,'trials':n,'heads':heads,'tails':n-heads,'seed':seed,'replay_match':verified}),flush=True)
    finally:
        signal.alarm(0)
        if proc is not None and proc.poll() is None:
            proc.kill();proc.wait(timeout=5)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['offline','kick'],default='offline');p.add_argument('--seconds',type=int,default=12);p.add_argument('--out',type=Path,default=Path('/tmp/science-preview.mp4'));p.add_argument('--seed',type=int,default=20261207);a=p.parse_args()
    try:run(a.mode,a.seconds,a.out,a.seed)
    except Exception as e:print('STOP:',type(e).__name__,flush=True);raise SystemExit(1)
