"""Technical validation; human review is required for fluency."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
def check(root):
    p=Path(root);v=p/'short.mp4';m=json.loads((p/'short.json').read_text());srt=(p/'short.srt').read_text()
    sha=hashlib.sha256(v.read_bytes()).hexdigest()
    assert m['sha256']==sha and m['publish'] is False
    assert m['speaker_id']=='af_heart' and m['audio_language']=='en-US' and m['subtitle_language']=='ja'
    assert 'computer simulation' in m['experiment'] and len(m['script'])==4
    assert all(x['en'] and x['ja'] and x['ja'] in srt for x in m['script'])
    assert len(re.findall(r' --> ',srt))==4
    if m.get('render_revision')=='6.1':
        timings=m['scene_timings']
        assert len(timings)==4 and m['post_speech_hold_target']==0.65
        for i,t in enumerate(timings):
            assert t['scene']==i+1 and t['speech_seconds']>0
            assert 0.65-1e-6<=t['hold_seconds']<0.65+1/24+1e-6
            assert abs(t['end']-t['start']-t['speech_seconds']-t['hold_seconds'])<1e-6
            assert abs(t['start']-(timings[i-1]['end'] if i else 0))<1e-6
        assert abs(timings[-1]['end']-m['duration'])<0.5
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(v)]))
    vs=next(x for x in data['streams'] if x['codec_type']=='video');au=next(x for x in data['streams'] if x['codec_type']=='audio')
    assert (vs['width'],vs['height'],vs['codec_name'],au['codec_name'])==(1080,1920,'h264','aac')
    duration=float(data['format']['duration'])
    assert 30<=duration<=60 and abs(float(vs['duration'])-float(au['duration']))<0.5
    r=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(v),'-vn','-af','volumedetect','-f','null','-'],capture_output=True,text=True,check=True)
    mean=float(re.search(r'mean_volume: ([-\d.]+) dB',r.stderr)[1]);peak=float(re.search(r'max_volume: ([-\d.]+) dB',r.stderr)[1])
    assert -40<mean<-8 and -30<peak<0,(mean,peak)
    return {'technical_pass':True,'sha256':sha,'duration':duration,'mean_dB':mean,'peak_dB':peak,'naturalness':'human review required'}
if __name__=='__main__':print(json.dumps(check(sys.argv[1]),ensure_ascii=False))
