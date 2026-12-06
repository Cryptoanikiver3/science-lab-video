"""Japanese anime-style voice audition. Local engine only; no platform write."""
import json, hashlib, subprocess, wave, time
from v10_ja_pronunciation import spoken, verify_query
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
BASE="http://127.0.0.1:50021/"
OUT=Path("anime-voice-preview")
SCRIPT="ねえ、知ってた？ コインを五回投げて、全部表だったら、次は裏が出やすいと思う？ 実は、公平なコインで、一回一回が独立なら、次も表と裏は半分ずつなんだよ。さあ、一緒に科学で確かめてみよう！"
VOICES=[("metan-sweet","四国めたん","あまあま",.96,.025,1.15),("hau","雨晴はう","ノーマル",.96,.015,1.1),("tsumugi","春日部つむぎ","ノーマル",.96,0,1.05)]
def post(endpoint,params,body=b""):
    req=Request(BASE+endpoint+"?"+urlencode(params),data=body,headers={"Content-Type":"application/json"},method="POST")
    with urlopen(req,timeout=120) as r:return r.read()
def get(endpoint):
    with urlopen(BASE+endpoint,timeout=30) as r:return json.load(r)
def main():
    OUT.mkdir(exist_ok=True)
    speakers=get("speakers");results=[]
    for key,name,style,speed,pitch,intonation in VOICES:
        if key!="tsumugi":continue
        styles=[s for sp in speakers if sp["name"]==name for s in sp["styles"] if s["name"]==style]
        assert len(styles)==1, "voice unavailable"
        sid=styles[0]["id"]
        speech=spoken(SCRIPT)
        query=json.loads(post("audio_query",{"text":speech,"speaker":sid}))
        pronunciation=verify_query(query,speech)
        query.update(speedScale=speed,pitchScale=pitch,intonationScale=intonation,volumeScale=1.0,prePhonemeLength=.15,postPhonemeLength=.2,outputSamplingRate=24000,outputStereo=False)
        path=OUT/(key+".wav")
        path.write_bytes(post("synthesis",{"speaker":sid},json.dumps(query,ensure_ascii=False).encode()))
        with wave.open(str(path),"rb") as w:
            assert w.getnchannels()==1 and w.getframerate()==24000
            duration=w.getnframes()/w.getframerate()
            assert 5<duration<60
        mp3=OUT/(key+".mp3")
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(path),"-af","loudnorm=I=-18:TP=-2:LRA=7","-codec:a","libmp3lame","-b:a","128k",str(mp3)],check=True)
        row={"pronunciation":pronunciation,"spoken_text":speech,"candidate":key,"speaker":name,"style":style,"credit":"VOICEVOX:"+name,"seconds":duration,"wav_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"mp3_sha256":hashlib.sha256(mp3.read_bytes()).hexdigest(),"speed":speed,"pitch":pitch,"intonation":intonation}
        results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    (OUT/"README.txt").write_text("SCIENCE LAB 日本語アニメ声 試聴用。公開不可・試作のみ。\n"+SCRIPT+"\n"+"\n".join(r["candidate"]+" — "+r["credit"]+" ("+r["style"]+")" for r in results),encoding="utf-8")
    (OUT/"manifest.json").write_text(json.dumps({"engine_version":get("version"),"script":SCRIPT,"candidates":results,"publish":False,"listening_verified":False,"creator_rank_verified":False},ensure_ascii=False,indent=2),encoding="utf-8")
if __name__=="__main__":main()
