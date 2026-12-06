#!/usr/bin/env python3
"""Multilingual review renders for an approved V7 lesson; never publishes.
Uses original graphics and Japanese captions; localized speech + optional SRT.
"""
import argparse, json, math, re, tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
import video_engine_v7 as base

FPS=24
HOLD=0.65
SPEED=0.95
def split_text(text):
    # Split on sentence boundaries for language front-ends without chunking.
    phrases=[x.strip() for x in re.split(r'(?<=[.!?。！？।])\s*',text) if x.strip()]
    result=[]
    for phrase in phrases:
        if len(phrase)>155:
            parts=[x.strip() for x in re.split(r'(?<=[,;:，；、：])\s*',phrase) if x.strip()]
            result.extend(parts)
        else:result.append(phrase)
    if any(len(x)>280 for x in result):raise ValueError('Oversized phonemizer input: split script manually')
    if not result:raise ValueError('Empty narration')
    return result

def srt(cues):
    return '\n\n'.join(f'{i+1}\n{base.stamp(a)} --> {base.stamp(b)}\n{txt}' for i,(a,b,txt) in enumerate(cues))+'\n'

def make_voice(pipe,text,voice,raw,wav):
    chunks=[]; cues=[]; off=0.0
    for phrase in split_text(text):
        a=[]
        for _,phones,part in pipe(phrase,voice=voice,speed=SPEED):
            if part is None or not phones:raise ValueError('Missing TTS output')
            if len(phones)>510:raise ValueError('Phoneme length exceeds model limit')
            x=np.asarray(part.detach().cpu().numpy() if hasattr(part,'detach') else part,dtype=np.float32).reshape(-1)
            if not len(x) or not np.isfinite(x).all() or np.max(np.abs(x))<.005:raise ValueError('Silent or invalid speech')
            a.append(x)
        if not a:raise ValueError('No chunks')
        x=np.concatenate(a);end=off+len(x)/24000
        cues.append((off,end,phrase));chunks.append(x)
        chunks.append(np.zeros(2400,dtype=np.float32));off=end+.1
    speech=np.concatenate(chunks[:-1]);sf.write(raw,speech,24000,subtype='PCM_16')
    base.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af','loudnorm=I=-18:TP=-2:LRA=7','-ar','24000','-ac','1','-c:a','pcm_s16le',str(wav)])
    x,sr=sf.read(wav);duration=len(x)/sr
    if abs(duration-len(speech)/24000)>.05:raise ValueError('Unexpected audio normalization timing change')
    assert duration>0 and np.isfinite(x).all()
    return duration,cues

def render(lang,episode,translations,out):
    from kokoro import KPipeline
    ep=json.loads(Path(episode).read_text(encoding='utf-8'))
    cfg=json.loads(Path(translations).read_text(encoding='utf-8'))
    assert cfg['episode_id']==ep['id'] and cfg['scene_order']==[x[0] for x in ep['scenes']]
    info=cfg['languages'][lang]; texts=info['narration']
    assert len(texts)==len(ep['scenes']) and all(texts)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    assert not (out/'main.mp4').exists()
    sim=base.simulation();(out/'experiment.json').write_text(json.dumps(sim,ensure_ascii=False,indent=2),encoding='utf-8')
    pipe=KPipeline(lang_code=info['lang_code'],repo_id='hexgrad/Kokoro-82M',device='cpu')
    times=[]; main_clips=[]; short_clips=[]; main_ja=[];main_native=[];short_ja=[];short_native=[]; offset=0;soff=0
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);scene_cues=[]
        for i,(_,_,_,_,ja,think) in enumerate(ep['scenes']):
            raw=p/f'{i}-raw.wav';wav=p/f'{i}.wav'
            sd,cues=make_voice(pipe,texts[i],info['voice'],raw,wav)
            dur=math.ceil((sd+HOLD+think)*FPS)/FPS
            assert HOLD-1e-6<=dur-sd-think<HOLD+1/FPS+1e-6
            img=p/f'{i}.png';base.slide(ep,i,sim).save(img)
            clip=p/f'{i}.mp4';base.make_clip(img,wav,dur,clip)
            main_clips.append(clip);main_ja.append((offset,offset+dur,ja))
            main_native.extend((offset+a,offset+b,txt) for a,b,txt in cues)
            times.append({'scene':i,'main_start':offset,'main_end':offset+dur,'speech_seconds':sd,'hold_seconds':dur-sd,'think_seconds':think,'pcm_sha256':base.sha(wav),'source_clip_sha256':base.sha(clip)})
            scene_cues.append(cues);offset+=dur
            print(f'{lang} scene {i+1}: voice={sd:.3f}s hold={dur-sd:.3f}s',flush=True)
        # Same contiguous opening as V7, extending by a scene if the language is shorter.
        indices=list(ep['short_indices'])
        assert indices==list(range(indices[0],indices[-1]+1))
        def span(seq):return sum(times[i]['main_end']-times[i]['main_start'] for i in seq)
        while span(indices)<30 and indices[-1]+1<len(times) and span(indices+[indices[-1]+1])<=60:
            indices.append(indices[-1]+1)
        while span(indices)>60 and len(indices)>1 and span(indices[:-1])>=30:indices.pop()
        for i in indices:
            ja=ep['scenes'][i][4];wav=p/f'{i}.wav';dur=times[i]['main_end']-times[i]['main_start']
            assert base.sha(wav)==times[i]['pcm_sha256']
            img=p/f'{i}-short.png';base.slide(ep,i,sim,True).save(img)
            clip=p/f'{i}-short.mp4';base.make_clip(img,wav,dur,clip);short_clips.append(clip)
            short_ja.append((soff,soff+dur,ja))
            short_native.extend((soff+a,soff+b,txt) for a,b,txt in scene_cues[i])
            times[i].update({'short_start':soff,'short_end':soff+dur,'short_pcm_sha256':base.sha(wav)})
            soff+=dur
        base.concat(main_clips,out/'main.mp4');base.concat(short_clips,out/'short.mp4')
    for stem,cues in [('main.ja',main_ja),('short.ja',short_ja),(f'main.{lang}',main_native),(f'short.{lang}',short_native)]:
        (out/(stem+'.srt')).write_text(srt(cues),encoding='utf-8')
    main=base.verify(out/'main.mp4',(1920,1080),1,float('inf'))
    short=base.verify(out/'short.mp4',(1080,1920),1,180)
    assert abs(main['duration']-offset)<1 and abs(short['duration']-soff)<1
    for kind in ('main','short'):
        # Tag audio stream language without changing encoded media.
        old=out/(kind+'.mp4');tagged=out/(kind+'.tagged.mp4')
        iso={'en':'eng','zh':'zho','hi':'hin','es':'spa'}[lang]
        # Rebuild monotonically increasing audio timestamps and reserve headroom
        # for AAC reconstruction/resampling. Never change narration speed.
        base.run(['ffmpeg','-v','error','-y','-i',str(old),'-map','0:v:0','-map','0:a:0','-c:v','copy','-af','aresample=48000:async=1:first_pts=0,asetpts=N/SR/TB,alimiter=limit=0.75:level=false:latency=true','-c:a','aac','-b:a','192k','-ar','48000','-ac','1','-metadata:s:a:0',f'language={iso}','-movflags','+faststart',str(tagged)])
        tagged.replace(old)
    main=base.verify(out/'main.mp4',(1920,1080),1,float('inf'));short=base.verify(out/'short.mp4',(1080,1920),1,180)
    duration_pass=270<=main['duration']<=360 and 30<=short['duration']<=60
    manifest={'schema_version':8,'episode_id':ep['id'],'language':lang,'voice':info['voice'],'speed':SPEED,'title':info['title'],'source':ep['source'],'source_episode':episode,'source_episode_sha256':base.sha(episode),'translation_sha256':base.sha(translations),'embedded_subtitle':'ja','optional_subtitles':['ja',lang],'metrics':{'main':main,'short':short},'duration_target_pass':duration_pass,'technical_pass':True,'duration_policy':'advisory target; platform Shorts maximum 180 seconds; quality review required','media_integrity_pass':True,'scene_timings':times,'short_origin':{'indices':indices,'method':'same PCM and scene graphics with vertical layout'},'experiment':sim,'translation_review_approved':False,'audio_review_approved':False,'publish':False,'notes':'Review actual speech, translation accuracy, Japanese timing and readability before release. No automatic publishing.'}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ('language','metrics','duration_target_pass','media_integrity_pass','technical_pass','short_origin','voice')},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--language',choices=['en','zh','hi','es'],required=True)
    p.add_argument('--episode',default='episodes/coin-intuition-01.json')
    p.add_argument('--translations',default='episodes/coin-intuition-01.multilingual.json')
    p.add_argument('--output',required=True)
    a=p.parse_args();render(a.language,a.episode,a.translations,a.output)
