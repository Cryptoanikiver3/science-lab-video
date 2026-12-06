#!/usr/bin/env python3
"""V6 deployment: original educational simulation; Kokoro speech only; no upload."""
import argparse, hashlib, json, math, random, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import soundfile as sf

W,H=1080,1920
FONT='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
VOICE='af_heart'
SPEED=0.95
# V6.1: user requested another half second after narration.
POST_SPEECH_HOLD=0.65
def run(args): subprocess.run(args,check=True)
def probe(path): return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
def ts(s):
    ms=round(s*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'
def experiment(seed):
    rng=random.Random(seed); c=[0]
    for _ in range(1000): c.append(c[-1]+rng.randrange(2))
    return c
def script(c):
    p=lambda n:f'{c[n]/n*100:g}'
    return [
      ('PURPOSE / 目的','コインを1,000回投げたら？','表の割合は、試行回数を増やすと50%に近づくのでしょうか？','Does the proportion of heads approach fifty percent as we toss a coin more and more times?'),
      ('METHOD / 方法','公平・独立なコイン','表と裏が等確率で、各試行は独立と仮定。コンピューターで1,000回模擬実験します。','We simulate one thousand independent fair coin tosses on a computer. Heads and tails each have a fifty percent probability.'),
      ('RESULT / 結果','今回の模擬実験',f'10回で{p(10)}%、100回で{p(100)}%、1,000回で{p(1000)}%が表でした。',f'In this simulation, heads occurred {p(10)} percent of the time after ten tosses, {p(100)} percent after one hundred, and {p(1000)} percent after one thousand.'),
      ('CONCLUSION / 結論','大数の法則','大数の法則により表の割合は50%に近づきます。ただし次の1回は依然50%です。','The law of large numbers says the proportion approaches fifty percent in the long run. But the next toss still has a fifty percent chance of heads.')]
def frame(c,i,caption,progress=1):
    bg='#101923';cyan='#3DDAC1';white='#F1F7FA';muted='#B4C8D5';gold='#E0A45A';panel='#172B3B'
    im=Image.new('RGB',(W,H),bg);d=ImageDraw.Draw(im)
    def f(s):return ImageFont.truetype(FONT,s,index=0)
    def t(x,y,s,z=45,col=white,anchor='lt'): d.text((x,y),s,font=f(z),fill=col,anchor=anchor)
    def center(y,s,z=45,col=white):t(510,y,s,z,col,'mt')
    def line(x,col='#304758',width=3):d.line(x,fill=col,width=width)
    t(72,100,'SCIENCE LAB',57,cyan);t(72,175,'AUTONOMOUS SCIENTIFIC RESEARCH',28,muted);line((72,230,980,230),cyan)
    t(72,265,f'{i+1:02d} / {script(c)[i][0]}',32,muted)
    if i==0:
        center(400,'コインを1,000回',70);center(510,'投げたら？',92,cyan)
        for x,label,col in [(300,'表',cyan),(720,'裏',gold)]:
            d.ellipse((x-140,700,x+140,980),fill=panel,outline=col,width=8);t(x,840,label,106,col,'mm')
        center(1090,'コンピューター模擬実験',42,muted)
    elif i==1:
        n=min(1000,max(10,round(10*100**progress)))
        center(350,f'{n:,} 回',90,cyan);center(480,f'表の割合 {c[n]/n*100:.1f}%',50)
        x0,x1,y0,y1=180,910,1050,620
        px=lambda k:x0+(math.log10(k)-1)/2*(x1-x0)
        py=lambda p:y0-p/100*(y0-y1)
        d.rounded_rectangle((70,570,970,1150),30,fill=panel)
        for p in (0,25,50,75,100):
            y=py(p);line((x0,y,x1,y),gold if p==50 else '#304758');t(x0-14,y,f'{p}%',26,muted,'rm')
        for k in (10,100,1000): t(px(k),1080,f'{k:,}',28,muted,'mt')
        pts=[(px(k),py(c[k]/k*100)) for k in range(10,n+1)]
        if len(pts)>1:d.line(pts,fill=cyan,width=6)
        x,y=pts[-1];d.ellipse((x-8,y-8,x+8,y+8),fill=cyan)
        center(1180,'青：模擬実験　金：理論値50%',35,muted)
    elif i==2:
        center(340,'今回の模擬実験',65)
        for j,n in enumerate((10,100,1000)):
            y=455+j*230;d.rounded_rectangle((80,y,960,y+192),30,fill=panel)
            t(135,y+30,f'{n:,} 回',53,muted);t(900,y+30,f'{c[n]/n*100:.1f}%',74,cyan,'rt');t(135,y+115,f'表 {c[n]} 回',38)
        center(1190,'1回の模擬実験。結果は毎回異なる。',33,muted)
    else:
        center(380,'大数の法則',80,cyan);center(510,'割合は安定しやすい',60)
        d.rounded_rectangle((80,650,960,1050),32,fill=panel)
        center(720,'次の1回は',59);center(845,'依然として50%',82,cyan)
        center(1140,'公平・独立という仮定',38,muted)
    d.rounded_rectangle((70,1260,960,1530),24,fill='#0B1520',outline='#304758',width=2)
    lines=[];s=''
    for ch in caption:
        if s and d.textlength(s+ch,font=f(42))>810:lines.append(s);s=''
        s+=ch
    if s:lines.append(s)
    if len(lines)>4:raise ValueError('Subtitle does not fit')
    for j,s in enumerate(lines):center(1290+j*55,s,42)
    line((72,1590,970,1590),cyan);t(72,1620,'@autonomous_science_lab',32,muted)
    t(72,1680,'SIMULATION / English voice: Kokoro-82M',25,muted)
    return im
def generate(output,seed):
    from kokoro import KPipeline
    pipe=KPipeline(lang_code='a',repo_id='hexgrad/Kokoro-82M',device='cpu')
    out=Path(output).resolve();out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():raise FileExistsError(out)
    c=experiment(seed);scenes=script(c);offset=0;srt=[];timings=[]
    with tempfile.TemporaryDirectory() as temp:
        tmp=Path(temp);clips=[]
        for i,(_,_,ja,en) in enumerate(scenes):
            samples=[]
            for _,_,a in pipe(en,voice=VOICE,speed=SPEED):
                if a is None:raise RuntimeError('No neural speech')
                a=np.asarray(a.detach().cpu().numpy() if hasattr(a,'detach') else a,dtype=np.float32).reshape(-1)
                if not a.size or not np.isfinite(a).all():raise RuntimeError('Invalid speech')
                samples.append(a)
            if not samples:raise RuntimeError('No speech')
            raw=tmp/f'{i}-raw.wav';wav=tmp/f'{i}.wav'
            sf.write(raw,np.concatenate(samples),24000,subtype='PCM_16')
            run(['ffmpeg','-v','error','-y','-i',str(raw),'-af','loudnorm=I=-18:TP=-2:LRA=7','-ar','24000','-ac','1','-c:a','pcm_s16le',str(wav)])
            x,sr=sf.read(wav);speech_duration=len(x)/sr;duration=math.ceil((speech_duration+POST_SPEECH_HOLD)*24)/24
            timings.append({'scene':i+1,'start':offset,'speech_seconds':speech_duration,'end':offset+duration,'hold_seconds':duration-speech_duration})
            if not 1<=duration<=25 or np.max(np.abs(x))<0.01:raise ValueError('Invalid speech duration/level')
            folder=tmp/f'frames{i}';folder.mkdir()
            nframes=max(2,math.ceil(duration*2)) if i==1 else 1
            for j in range(nframes):frame(c,i,ja,min(1,j/max(1,nframes-1)*duration/speech_duration)).save(folder/f'{j:03d}.png')
            clip=tmp/f'{i}.mp4';clips.append(clip)
            run(['ffmpeg','-v','error','-y','-framerate',str(nframes/duration),'-i',str(folder/'%03d.png'),'-i',str(wav),'-vf','fps=24,format=yuv420p','-af','apad','-t',str(duration),'-c:v','libx264','-preset','veryfast','-threads','2','-crf','21','-c:a','aac','-ar','48000','-ac','1','-b:a','128k',str(clip)])
            srt.append(f'{i+1}\n{ts(offset)} --> {ts(offset+duration)}\n{ja}\n');offset+=duration
        if not 30<=offset<=60:raise ValueError(f'Duration outside 30–60s: {offset}')
        (tmp/'concat.txt').write_text('\n'.join(f"file '{p}'" for p in clips))
        run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(tmp/'concat.txt'),'-c','copy','-movflags','+faststart',str(out)])
    out.with_suffix('.srt').write_text('\n'.join(srt),encoding='utf-8')
    frame(c,0,scenes[0][2]).save(out.with_suffix('.jpg'),quality=93)
    meta={'schema_version':6,'render_revision':'6.1','post_speech_hold_target':POST_SPEECH_HOLD,'scene_timings':timings,'seed':seed,'counts':{str(n):c[n] for n in (10,100,1000)},'speaker_id':VOICE,'speech_speed':SPEED,'audio_language':'en-US','subtitle_language':'ja','experiment':'One seeded computer simulation of 1000 independent fair coin tosses; no physical measurement','script':[{'section':a,'ja':j,'en':e} for a,_,j,e in scenes],'duration':float(probe(out)['format']['duration']),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'publish':False,'quality_gate':'human_audio_review_required','title':'コインを1000回投げると？｜確率の科学 #Shorts','description':f'目的：試行回数と表の割合の関係を調べる。\n方法：公平・独立なコインを仮定した疑似乱数（seed={seed}）で1000回模擬実験。\n結果：10回で{c[10]}回、100回で{c[100]}回、1000回で{c[1000]}回が表。\n結論：大数の法則の一例。実測値ではなく、毎回同じ結果にはなりません。\n英語音声：Kokoro-82M\n#科学 #数学 #統計学 #Shorts'}
    out.with_suffix('.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(meta,ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='out/short.mp4');p.add_argument('--seed',type=int,default=20261206);a=p.parse_args();generate(a.output,a.seed)
