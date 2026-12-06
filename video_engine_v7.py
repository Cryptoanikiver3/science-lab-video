#!/usr/bin/env python3
"""V7 review-first lesson renderer. No publication or credentials."""
import argparse, hashlib, json, math, random, subprocess, tempfile, textwrap
from pathlib import Path
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

FONT='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
FPS=24
VOICE='af_heart'
SPEED=0.95
HOLD=0.65
SEED=20261206
def run(a): subprocess.run(a,check=True)
def probe(p):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)]))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def simulation():
    rng=random.Random(SEED)
    hist=[0]*11
    for _ in range(10000):
        hist[sum(rng.randrange(2) for _ in range(10))]+=1
    assert sum(hist)==10000
    theory=[math.comb(10,k)/1024 for k in range(11)]
    assert abs(sum(theory)-1)<1e-12
    return {'seed':SEED,'groups':10000,'tosses_per_group':10,'histogram':hist,'theory':theory,'exact_five_count':hist[5],'exact_five_fraction':hist[5]/10000,'exact_five_theory':theory[5]}
def stamp(s):
    ms=round(s*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'
def wrap(d,s,f,limit):
    lines=[]; cur=''
    for ch in s:
        if cur and d.textlength(cur+ch,font=f)>limit:lines.append(cur);cur=''
        cur+=ch
    if cur:lines.append(cur)
    return lines
def slide(ep,i,sim,portrait=False):
    sec,title,sub,en,ja,think=ep['scenes'][i]
    W,H=(1080,1920) if portrait else (1920,1080)
    im=Image.new('RGB',(W,H),'#101923');d=ImageDraw.Draw(im)
    C='#3DDAC1'; T='#F1F7FA'; M='#B4C8D5'; G='#E0A45A'; P='#172B3B'
    def f(z):return ImageFont.truetype(FONT,z,index=0)
    def t(x,y,s,z=45,col=T,anchor='lt'):d.text((x,y),s,font=f(z),fill=col,anchor=anchor)
    def center(y,s,z=45,col=T):
        size=z
        while size>22 and d.textlength(s,font=f(size))>W-150:size-=2
        t(W//2,y,s,size,col,'mt')
    def line(x,c=M,w=3):d.line(x,fill=c,width=w)
    def panel(xy):d.rounded_rectangle(xy,25,fill=P)
    t(70,54,'SCIENCE LAB',46,C);t(W-65,64,f'{i+1:02d} / {sec}',30,M,'rt');line((70,118,W-70,118),C)
    center(165,title,66,C);center(255,sub,38,M)
    top=355;bottom=1190 if portrait else 760
    panel((70,top,W-70,bottom))
    if sec in ('QUESTION','ANSWER','EXAMPLE'):
        xs=[W*(.13+.148*j) for j in range(6)]
        y=top+(bottom-top)*.34;r=min(64,(W-160)/14)
        for j,x in enumerate(xs):
            d.ellipse((x-r,y-r,x+r,y+r),fill=P if j==5 else '#AD8348',outline=C if j==5 else G,width=5)
            t(x,y,'?' if j==5 else '表',int(r*.8),C if j==5 else T,'mm')
        center(int(top+(bottom-top)*.68),'次も50% / 50%' if sec!='QUESTION' else 'あなたの予想は？',58,C)
    elif sec in ('RESULT','EXPERIMENT','COUNT'):
        x0=130;x1=W-130;y0=bottom-90;y1=top+70
        values=sim['histogram']; maxv=max(max(values)/10000,max(sim['theory']))*1.16
        bw=(x1-x0)/11
        for k in range(11):
            x=x0+k*bw;v=values[k]/10000;th=sim['theory'][k]
            y=y0-(y0-y1)*v/maxv;yt=y0-(y0-y1)*th/maxv
            d.rectangle((x+3,y,x+bw*.47,y0),fill=C)
            d.rectangle((x+bw*.50,yt,x+bw*.92,y0),fill=G)
            t(x+bw*.5,y0+10,str(k),24,M,'mt')
        center(top+12,'青：模擬　金：理論',30)
        center(bottom-45,f"表5回：模擬 {sim['exact_five_fraction']*100:.2f}% ／ 理論 24.61%",30,C)
    elif sec in ('VARIATION','LAW'):
        ns=[10,100,1000,10000];vals=[50/math.sqrt(n) for n in ns]
        base=bottom-95;left=130;right=W-130;bw=(right-left)/4
        for k,v in enumerate(vals):
            x=left+k*bw+bw*.18; y=base-v/16*(base-top-100)
            d.rectangle((x,y,x+bw*.55,base),fill=C);t(x+bw*.275,y-40,f'{v:.2f}%',29,T,'mt');t(x+bw*.275,base+15,f'{ns[k]:,}回',28,M,'mt')
        center(top+15,'表の割合の標準偏差（理論）',32)
    elif sec=='SEQUENCES':
        center(top+60,'表 表 表 表 表 表',63,G);center(top+170,'表 裏 表 裏 表 裏',63,C);center(bottom-100,'どちらも 1 / 64',50)
    elif sec=='PAPER':
        center(top+65,'Tversky & Kahneman',56,C);center(top+155,'Science 185 (1974)',44);center(bottom-100,'DOI: 10.1126/science.185.4157.1124',30,M)
    else:
        concepts={'MODEL':('公平 ≠ 独立','仮定を明示する'),'BIAS':('見た目 ≠ 確率','短い標本にはばらつきがある'),'APPLICATION':('結果 ≠ 原因','比較条件・標本数・再検証'),'LIMIT':('モデル ≠ 実測','公平性と独立性は検証が必要'),'TRY':('予想 → 実験 → 比較','全結果を記録する'),'NEXT':('問い → 仮説 → 検証','何が反証になるか？')}
        a,b=concepts.get(sec,(title,sub));center(top+int((bottom-top)*.28),a,58,C);center(top+int((bottom-top)*.58),b,38,T)
    cy=1270 if portrait else 795; ch=280 if portrait else 208
    d.rounded_rectangle((70,cy,W-70,cy+ch),24,fill='#0B1520',outline='#304758',width=2)
    font=f(41 if portrait else 39); lines=wrap(d,ja,font,W-190)
    if len(lines)> (4 if portrait else 3):raise ValueError(f'Subtitle overflows: {i}')
    for j,l in enumerate(lines):t(W//2,cy+22+j*55,l,font.size,T,'mt')
    t(72,cy+ch+20,'SIMULATION / SCIENCE LAB / Original illustrations',24,M)
    return im
def make_clip(img,wav,duration,target):
    run(['ffmpeg','-v','error','-y','-loop','1','-framerate',str(FPS),'-i',str(img),'-i',str(wav),'-t',f'{duration:.8f}','-c:v','libx264','-preset','veryfast','-tune','stillimage','-crf','23','-threads','2','-pix_fmt','yuv420p','-r',str(FPS),'-c:a','aac','-ar','48000','-ac','1','-b:a','128k','-af','apad','-movflags','+faststart',str(target)])
def concat(clips,out):
    listing=out.parent/(out.stem+'.concat.txt')
    listing.write_text('\n'.join(f"file '{p.resolve()}'" for p in clips))
    try:run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy','-movflags','+faststart',str(out)])
    finally:listing.unlink(missing_ok=True)
def verify(path,wh,low,high):
    x=probe(path);v=next(s for s in x['streams'] if s['codec_type']=='video');a=next(s for s in x['streams'] if s['codec_type']=='audio')
    duration=float(x['format']['duration'])
    assert (v['width'],v['height'])==wh and v['codec_name']=='h264' and a['codec_name']=='aac'
    assert low<=duration<=high,(path,duration)
    assert abs(float(v['duration'])-float(a['duration']))<1.0
    return {'sha256':sha(path),'duration':duration,'width':wh[0],'height':wh[1]}
def render(ep,out):
    from kokoro import KPipeline
    out.mkdir(parents=True,exist_ok=True);sim=simulation()
    (out/'experiment.json').write_text(json.dumps(sim,ensure_ascii=False,indent=2))
    pipe=KPipeline(lang_code='a',repo_id='hexgrad/Kokoro-82M',device='cpu')
    clips=[];shorts=[];srt=[];ssrt=[];times=[];off=soff=0;indices=ep['short_indices']
    assert indices==list(range(indices[0],indices[-1]+1))
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        for i,(_,_,_,en,ja,think) in enumerate(ep['scenes']):
            chunks=[]
            for _,_,a in pipe(en,voice=VOICE,speed=SPEED):
                if a is not None:chunks.append(np.asarray(a.detach().cpu().numpy() if hasattr(a,'detach') else a,dtype=np.float32).reshape(-1))
            assert chunks
            speech=np.concatenate(chunks)
            assert np.isfinite(speech).all() and np.max(np.abs(speech))>.01
            raw=p/f'{i}-raw.wav';wav=p/f'{i}.wav'
            sf.write(raw,speech,24000,subtype='PCM_16')
            run(['ffmpeg','-v','error','-y','-i',str(raw),'-af','loudnorm=I=-18:TP=-2:LRA=7','-ar','24000','-ac','1','-c:a','pcm_s16le',str(wav)])
            samples,sr=sf.read(wav);sd=len(samples)/sr;dur=math.ceil((sd+HOLD+think)*FPS)/FPS
            assert 0<=think<=5 and HOLD-1e-6<=dur-sd-think<HOLD+1/FPS+1e-6
            pic=p/f'{i}.png';slide(ep,i,sim).save(pic)
            clip=p/f'{i}.mp4';make_clip(pic,wav,dur,clip);clips.append(clip)
            srt.append(f'{i+1}\n{stamp(off)} --> {stamp(off+dur)}\n{ja}\n')
            record={'scene':i,'main_start':off,'main_end':off+dur,'speech_seconds':sd,'hold_seconds':dur-sd,'think_seconds':think,'audio_pcm_sha256':sha(wav),'source_clip_sha256':sha(clip)}
            if i in indices:
                # Same original scene and narration, re-layout only; no second TTS.
                pic2=p/f'{i}-short.png';slide(ep,i,sim,True).save(pic2)
                clip2=p/f'{i}-short.mp4';make_clip(pic2,wav,dur,clip2);shorts.append(clip2)
                ssrt.append(f'{len(shorts)}\n{stamp(soff)} --> {stamp(soff+dur)}\n{ja}\n')
                record.update({'short_start':soff,'short_end':soff+dur,'short_audio_pcm_sha256':sha(wav),'short_clip_sha256':sha(clip2)});soff+=dur
            times.append(record);off+=dur
            print(f'Scene {i+1}: {sd:.3f}s voice, {dur-sd:.3f}s hold',flush=True)
        main=out/'main.mp4';short=out/'short.mp4';concat(clips,main);concat(shorts,short)
    (out/'main.srt').write_text('\n'.join(srt),encoding='utf-8');(out/'short.srt').write_text('\n'.join(ssrt),encoding='utf-8')
    slide(ep,0,sim).save(out/'thumbnail.jpg',quality=92)
    metrics={'main':verify(main,(1920,1080),270,360),'short':verify(short,(1080,1920),30,60)}
    assert abs(metrics['main']['duration']-off)<1 and abs(metrics['short']['duration']-soff)<1
    for t in times:
        if 'short_start' in t:assert t['audio_pcm_sha256']==t['short_audio_pcm_sha256']
    manifest={'schema_version':7,'episode_id':ep['id'],'title':ep['title'],'instagram_theme':ep['instagram_theme'],'source':ep['source'],'experiment':sim,'technical_pass':True,'audio_review_approved':False,'publish':False,'voice':VOICE,'speed':SPEED,'hold_target':HOLD,'metrics':metrics,'scene_timings':times,'short_origin':{'indices':indices,'main_start':times[indices[0]]['main_start'],'main_end':times[indices[-1]]['main_end'],'method':'same original scene data and exact PCM files, vertical relayout; no regenerated speech'},'review_required':['scientific accuracy','actual audio','subtitle timing and readability','visual clarity','publication approval']}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'technical_pass':True,'metrics':metrics,'experiment':sim,'short_origin':manifest['short_origin']},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--episode',default='episodes/coin-intuition-01.json');p.add_argument('--output',default='out-v7');a=p.parse_args();render(json.loads(Path(a.episode).read_text(encoding='utf-8')),Path(a.output))
