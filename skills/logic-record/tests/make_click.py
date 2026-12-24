"""A third made-up bass, written by the independent checker: inharmonic partials with pick clicks. "legato" overlaps its notes,
"noisy" adds fret buzz, hiss and a finger squeak 65 ms before every third note."""
import numpy as np
from scipy.signal import butter, sosfiltfilt

R = 48000


def hp(x,lo,hi): return sosfiltfilt(butter(2,(lo,hi),'bandpass',fs=R,output='sos'),x)
def note(f,dur,rng,bright=1.0,B=9e-5,click=1.0,buzz=0.0):
    t=np.arange(int(dur*R))/R; y=0
    for k in range(1,17):
        fk=k*f*np.sqrt(1+B*k*k)
        a=(0.8 if k==1 else 1.0 if k==2 else 1.5/k**1.2)*rng.uniform(.6,1.2)*(bright if k>4 else 1)
        y=y+a*np.sin(2*np.pi*fk*t+rng.uniform(0,6.28))*np.exp(-t*(0.9+0.35*k))
    a_=int(.002*R); y[:a_]*=np.linspace(0,1,a_)
    y/=np.sqrt(np.mean(y[:int(.25*R)]**2))
    if click:
        n=int(.003*R); c=hp(rng.normal(size=n+400),1500,5000)[200:200+n]*np.linspace(1,0,n); y[:n]+=c*1.6*click
    if buzz:
        n=min(len(y),int(.09*R)); z=np.maximum(y[:n]-0.8,0); y[:n]+=buzz*hp(z,800,4000)*np.linspace(1,0,n)*3
    return y*0.09
def make(seed,bpm,var,bars=8,late=None,cents=None,gain=None,behind=0.0,jit=2.0,notes=(23,28,31,33,36,38,43),pattern=None,trim=False):
    rng=np.random.default_rng(seed); late=late or {}; cents=cents or {}; gain=gain or {}
    beat=60/bpm; pat=pattern or [0,.5,1,1.75,2,2.5,3,3.5]
    slots=[4*b+p for b in range(bars) for p in pat]; lead=0.5
    n=int((lead+bars*4*beat+2)*R); out=np.zeros(n); T=[]; G=[]; prev_end=0
    starts=[lead+s*beat+(behind+late.get(i,0)+rng.normal()*jit)/1000 for i,s in enumerate(slots)]
    cur=None
    for i,s in enumerate(slots):
        if i%2==0: cur=int(rng.choice(notes))
        f=440*2**((cur-69)/12)*2**((cents.get(i,0)+rng.normal()*1.5)/1200)
        t=starts[i]; nxt=starts[i+1] if i+1<len(slots) else lead+bars*4*beat
        gapn=(nxt-t)
        dur=gapn+0.03 if var=='legato' else gapn*rng.uniform(.7,.9)
        y=note(f,dur,rng,buzz=0.8 if var=='noisy' else 0)*10**((gain.get(i,0)+rng.normal()*.5)/20)
        fd=int((.02 if var=='legato' else .012)*R); y[-fd:]*=np.linspace(1,0,fd)
        at=int(round(t*R)); e=min(n,at+len(y)); out[at:e]+=y[:e-at]; T.append(at/R); G.append(lead+s*beat)
        if var=='noisy' and i%3==1:
            m=int(.05*R); sq=hp(rng.normal(size=m+400),900,3000)[200:200+m]*np.hanning(m); a=at-int(.065*R)
            out[a:a+m]+=sq*0.09*0.12
    if var=='noisy': out+=rng.normal(size=n)*2e-4
    return out,np.array(T),np.array(G)
