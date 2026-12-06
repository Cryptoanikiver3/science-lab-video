"""Independent media QC and common timeline package. Never publishes."""
import argparse, json, math, re, subprocess, tempfile, unicodedata
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
import soundfile as sf
import video_engine_v7 as b
import video_engine_multilingual as ml
LANGS=('en','zh','hi','es')
SR=48000
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
def norm(s):
    s=unicodedata.normalize('NFKC',s).casefold()
    return ''.join(c for c in s if unicodedata.category(c)[0] in 'LMN')
def pcm(path,rate=SR):
    raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-vn','-ac','1','-ar',str(rate),'-f','f32le','-'])
    return np.frombuffer(raw,dtype='<f4')
def parse_srt(path,duration):
    def seconds(t):
        h,m,s=t.replace(',','.').split(':');return int(h)*3600+int(m)*60+float(s)
    cues=[]
    for block in re.split(r'\n\s*\n',Path(path).read_text(encoding='utf-8').strip()):
        lines=block.splitlines(); assert len(lines)>=3 and int(lines[0])==len(cues)+1
        a,z=map(seconds,lines[1].split(' --> '));assert 0<=a<z<=duration+.25
        assert not cues or a>=cues[-1][1]-.002
        cues.append((a,z,'\n'.join(lines[2:])))
    return cues
def inspect(folder,ep,cfg):
    from faster_whisper import WhisperModel
    folder=Path(folder);m=read(folder/'manifest.json');lang=m['language']
    assert m['technical_pass'] and m['media_integrity_pass']
    assert m['source_episode_sha256']==b.sha('episodes/coin-intuition-01.json')
    assert m['translation_sha256']==b.sha('episodes/coin-intuition-01.multilingual.json')
    model=WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
    times=m['scene_timings'];assert len(times)==len(ep['scenes'])==16
    summary={}; scenes=[]
    for kind in ('main','short'):
        path=folder/(kind+'.mp4');metric=m['metrics'][kind];assert b.sha(path)==metric['sha256']
        media=b.probe(path);a=next(s for s in media['streams'] if s['codec_type']=='audio')
        assert a.get('tags',{}).get('language')=={'en':'eng','zh':'zho','hi':'hin','es':'spa'}[lang]
        x=pcm(path,16000);assert np.isfinite(x).all() and abs(len(x)/16000-metric['duration'])<1
        peak=float(np.max(np.abs(x)));rms=float(np.sqrt(np.mean(x*x)))
        print(f'{lang} {kind}: decoded peak={peak:.6f}, rms={rms:.6f}',flush=True)
        assert .01<peak<=1.05 and rms>.001, (lang,kind,peak,rms)
        ja=parse_srt(folder/(kind+'.ja.srt'),metric['duration']);native=parse_srt(folder/(kind+'.'+lang+'.srt'),metric['duration'])
        indices=list(range(16)) if kind=='main' else m['short_origin']['indices']
        assert len(ja)==len(indices)
        for j,i in enumerate(indices):
            t=times[i];start=t[kind+'_start'];end=t[kind+'_end'];speech=t['speech_seconds']
            assert abs(ja[j][0]-start)<.01 and abs(ja[j][1]-end)<.01 and ja[j][2]==ep['scenes'][i][4]
            assert end-start>=speech+.65-.002
            if kind=='short':assert t['pcm_sha256']==t['short_pcm_sha256']
            if kind!='main':continue
            part=x[round(start*16000):round((start+speech)*16000)]
            segs,info=model.transcribe(part,language=lang,beam_size=3,condition_on_previous_text=False,vad_filter=False)
            got=' '.join(s.text for s in segs);expected=cfg['languages'][lang]['narration'][i]
            score=SequenceMatcher(None,norm(expected),norm(got),autojunk=False).ratio()
            scenes.append({'scene':i,'reference':expected,'asr':got,'character_similarity':score,'speech_seconds':speech,'rms':float(np.sqrt(np.mean(part*part)))})
        joined=''.join(norm(c[2]) for c in native)
        expected=''.join(norm(cfg['languages'][lang]['narration'][i]) for i in indices)
        assert joined==expected,('subtitle coverage',kind,lang)
        summary[kind]={'duration':metric['duration'],'peak':peak,'rms':rms,'ja_cues':len(ja),'native_cues':len(native),'sha256':metric['sha256']}
    scores=[s['character_similarity'] for s in scenes]
    # ASR disagreement is a screening signal, not proof of bad pronunciation.
    report={'language':lang,'technical_pass':True,'speech_recognition_model':'faster-whisper base multilingual int8','asr_mean_similarity':float(np.mean(scores)),'asr_min_similarity':min(scores),'asr_screen_pass':float(np.mean(scores))>=.80 and min(scores)>=.50,'media':summary,'scenes':scenes,'human_listening_or_equivalent_review_verified':False,'publish':False}
    write(folder/'quality_audit.json',report);print(json.dumps({k:v for k,v in report.items() if k!='scenes'},ensure_ascii=False),flush=True)
def align(root,out,ep):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    folders={l:root/l for l in LANGS};m={l:read(folders[l]/'manifest.json') for l in LANGS}
    q={l:read(folders[l]/'quality_audit.json') for l in LANGS}
    assert all(x['technical_pass'] for x in q.values())
    assert len({x['source_episode_sha256'] for x in m.values()})==1
    assert len({x['translation_sha256'] for x in m.values()})==1
    sim=b.simulation();assert all(x['experiment']==sim for x in m.values())
    all_pcm={l:pcm(folders[l]/'main.mp4') for l in LANGS}
    native={l:parse_srt(folders[l]/('main.'+l+'.srt'),m[l]['metrics']['main']['duration']) for l in LANGS}
    result={}
    for kind,ids in [('main',list(range(16))),('short',ep['short_indices'])]:
        offset=0;audio={l:[] for l in LANGS};subs={l:[] for l in LANGS};ja=[];times=[]
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);clips=[]
            for i in ids:
                ts={l:m[l]['scene_timings'][i] for l in LANGS}
                duration=math.ceil(max(t['speech_seconds']+.65+t['think_seconds'] for t in ts.values())*24)/24
                n=round(duration*SR)
                for l in LANGS:
                    t=ts[l];start=t['main_start'];sd=t['speech_seconds'];part=all_pcm[l][round(start*SR):round((start+sd)*SR)]
                    assert len(part)>0 and len(part)<=n and np.isfinite(part).all()
                    audio[l].append(np.pad(part,(0,n-len(part))))
                    for a,z,s in native[l]:
                        if start-.002<=a< t['main_end']-.002:
                            assert z<=t['main_end']+.002
                            subs[l].append((offset+max(0,a-start),offset+min(duration,z-start),s))
                ja.append((offset,offset+duration,ep['scenes'][i][4]))
                img=tmp/f'{i}.png';b.slide(ep,i,sim,kind=='short').save(img)
                wav=tmp/f'{i}.wav';sf.write(wav,audio['en'][-1],SR,subtype='PCM_16')
                clip=tmp/f'{i}.mp4';b.make_clip(img,wav,duration,clip);clips.append(clip)
                times.append({'scene':i,'start':offset,'end':offset+duration,'speech_seconds':{l:ts[l]['speech_seconds'] for l in LANGS}})
                offset+=duration
            if kind=='short':assert offset<=180
            b.concat(clips,out/(kind+'.mp4'))
        metric=b.verify(out/(kind+'.mp4'),(1920,1080) if kind=='main' else (1080,1920),1,180 if kind=='short' else 86400)
        assert abs(metric['duration']-offset)<1
        tracks={}
        for l in LANGS:
            path=out/f'{kind}.{l}.wav';sf.write(path,np.concatenate(audio[l]),SR,subtype='PCM_16')
            assert abs(sf.info(path).duration-offset)<.002
            (out/f'{kind}.{l}.srt').write_text(ml.srt(subs[l]),encoding='utf-8')
            parse_srt(out/f'{kind}.{l}.srt',metric['duration'])
            tracks[l]={'sha256':b.sha(path),'seconds':sf.info(path).duration,'file':path.name}
        (out/f'{kind}.ja.srt').write_text(ml.srt(ja),encoding='utf-8')
        parse_srt(out/f'{kind}.ja.srt',metric['duration'])
        result[kind]={'master':metric,'audio':tracks,'scene_timings':times}
    write(out/'aligned_manifest.json',{'episode_id':ep['id'],'schema_version':9,'shared_scene_timeline':True,'language_count':4,'technical_pass':True,'asr_screen_pass':all(x['asr_screen_pass'] for x in q.values()),'publish':False,'metrics':result,'quality_reports':{l:{k:v for k,v in q[l].items() if k!='scenes'} for l in LANGS},'note':'Audio-only WAV tracks for Studio; generated media still requires actual quality assessment and platform registration. No upload.'})
    print(json.dumps({k:{'duration':v['master']['duration'],'audio_seconds':{l:v['audio'][l]['seconds'] for l in LANGS}} for k,v in result.items()}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['inspect','align']);p.add_argument('--folder');p.add_argument('--root');p.add_argument('--out');a=p.parse_args()
    ep=read('episodes/coin-intuition-01.json');cfg=read('episodes/coin-intuition-01.multilingual.json')
    if a.mode=='inspect':inspect(a.folder,ep,cfg)
    else:align(a.root,a.out,ep)
