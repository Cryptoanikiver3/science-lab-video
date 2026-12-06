"""Reconstruct the owner-approved V14-H from the already published V13 artifact.
No voice generation or substitutions. Commit only after exact SHA256 equality.
"""
import hashlib, subprocess, tempfile, wave
from pathlib import Path
import sys
EXPECTED="4ac8f7263f84701793105a7672dd0a717310808d3985254d19be8de7a2d33872"
SOURCE=["9a72807f1267d544bd2a8f8fc471349a6edb70dfe016a86ec18fe14c350c05d2","ac1dc9430a49f123d200f5985ea2fe95038ebc4d4e21223cd9bc7e5cb703fa9c","3afcd5711db93b929367501c1e7622d813acedaadcaed0086eac1329581f3152","0f73b36a41e997f1cc320e7a47f28068b772501f05199cff7f60682d015b2673"]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def restore(src,dst):
    with tempfile.TemporaryDirectory() as td:
        wav=Path(td)/"restored.wav"
        mp3=Path(td)/"candidate.mp3"
        with wave.open(str(wav),"wb") as out:
            for i,expected in enumerate(SOURCE):
                p=src/f"E-{i}.wav"
                if sha(p)!=expected:raise RuntimeError(f"Source mismatch {i}")
                with wave.open(str(p),"rb") as w:
                    if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,24000):raise RuntimeError("Audio format mismatch")
                    if i==0:out.setparams(w.getparams())
                    b=w.readframes(w.getnframes())
                    if i in (0,1):b=b[:-2880]
                    out.writeframes(b)
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(wav),"-af","loudnorm=I=-18:TP=-2:LRA=11","-ar","48000","-c:a","libmp3lame","-b:a","128k",str(mp3)],check=True,timeout=20)
        actual=sha(mp3)
        print("RECONSTRUCTED_SHA256",actual,flush=True)
        if actual!=EXPECTED:raise RuntimeError("Approved sample hash mismatch; refusing output")
        dst.write_bytes(mp3.read_bytes())
        print("APPROVED_AUDIO_EXACT_MATCH",dst.stat().st_size,flush=True)
if __name__=="__main__":restore(Path(sys.argv[1]),Path(sys.argv[2]))
