"""Original, procedural SCIENCE LAB opening sound. No external samples or melodies.
Creates a 9-second 48 kHz mono PCM WAV, using integer-only synthesis.
"""
import hashlib, math, struct, sys, wave
from pathlib import Path
RATE=48000
N=RATE*9
Q=32767
# Fixed integer triangular-wave primitives, smoothed with one-pole filters.
# No samples, recordings, or third-party audio inputs.
def tri(phase):
    p=(phase>>16)&65535
    return (p*2-Q) if p<32768 else (98303-p*2)
def step(hz): return (hz<<32)//RATE
def env(i,start,attack,hold,release):
    t=i-start
    if t<0 or t>=attack+hold+release:return 0
    if t<attack:return t*Q//attack
    if t<attack+hold:return Q
    return (attack+hold+release-t)*Q//release

def render(path):
    phases=[0]*6; increments=[step(f) for f in (43,64,98,293,440,587)]
    low=[0]*6; seed=0x519ce321; wind=0; smooth=0; out=bytearray(); peak=0; sq=0
    for i in range(N):
        for k in range(6):
            phases[k]=(phases[k]+increments[k])&0xffffffff
            low[k]+=(tri(phases[k])-low[k])//(22 if k<3 else 7)
        seed=(1664525*seed+1013904223)&0xffffffff
        wind+=(((seed>>16)-32768)-wind)//80
        swell=env(i,0,72000,96000,168000)
        bass=env(i,12000,36000,36000,144000)
        bell=env(i,144000,2400,9600,240000)
        tail=env(i,249600,3600,4800,172800)
        v=((low[0]*2200+low[1]*1000+wind*1600)*swell//Q + low[2]*1700*bass//Q + (low[3]*1500+low[4]*900)*bell//Q + low[5]*700*tail//Q)//Q
        smooth+=(v-smooth)//5
        fade=min(Q,i*Q//4800,(N-1-i)*Q//4800)
        sample=max(-32768,min(32767,smooth*fade//Q))
        peak=max(peak,abs(sample)); sq+=sample*sample;out.extend(struct.pack('<h',sample))
    with wave.open(str(path),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(out)
    return {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'duration_seconds':N/RATE,'samples':N,'peak_pcm':peak,'rms_pcm':math.sqrt(sq/N),'bytes':path.stat().st_size}
if __name__=='__main__':
    p=Path(sys.argv[1] if len(sys.argv)>1 else 'SCIENCE_LAB_original_sfx_candidate.wav')
    print(render(p))
