"""A second made-up bass: a plucked-string model (Karplus-Strong), written by the independent checker, not by the author of
bass_check.py. Rhythms, rests, ghost notes and slides. Kept as it was, so the check is not tuned to one kind of sound."""
import numpy as np
from scipy.signal import butter, lfilter, sosfiltfilt

R = 48000


def freq(m): return 440*2**((m-69)/12)
def ks(f,dur,rng,bright=2500,t60=3.0,s=0.35,pick=0.17):
    w=2*np.pi*f/R; P=R/f
    lp=-np.angle((1-s)+s*np.exp(-1j*w))/w
    N=int(P-lp-0.3); d=P-lp-N
    # first-order allpass with exact phase delay d at w
    c=np.sin((1-d)*w/2)/np.sin((1+d)*w/2)
    g=10**(-3/(t60*f))
    b_lp=np.array([1-s,s]); ap_b=np.array([c,1.]); ap_a=np.array([1.,c])
    loop_b=g*np.convolve(b_lp,ap_b); loop_b=np.r_[np.zeros(N),loop_b]
    den=np.r_[ap_a,np.zeros(len(loop_b)-2)]-loop_b
    n=int(dur*R); x=np.zeros(n)
    L=int(P)+1
    e=sosfiltfilt(butter(2,bright,fs=R,output='sos'),rng.normal(size=L+200))[100:100+L]
    k=max(1,int(pick*L)); e=e-np.r_[np.zeros(k),e[:-k]]
    e-=e.mean(); x[:L]=e
    y=lfilter(ap_a,den,x)
    y=lfilter(*butter(1,20,'highpass',fs=R),y)
    a=int(.001*R); y[:a]*=np.linspace(0,1,a); f_=int(.015*R); y[-f_:]*=np.linspace(1,0,f_)
    return y/np.sqrt(np.mean(y[:int(.25*R)]**2))*0.09
def song(seed,bpm,bars=8,style='eighth',notes=(28,31,33,38,35,40),late=None,cents=None,gain=None,behind=0.0,ghost=False,slide=False,bright=2500,jit=2.0,lead=0.5):
    """returns x, times(true), slots(grid beat of each note), midis"""
    rng=np.random.default_rng(seed); late=late or {}; cents=cents or {}; gain=gain or {}
    beat=60/bpm; pats={'eighth':[0,.5,1,1.5,2,2.5,3,3.5],'quarter':[0,1,2,3],'mixed':[0,.75,1,1.5,2,2.25,2.5,3],
      'rests':[0,.5,1.5,2],'16th':[0,.25,.5,.75,1,1.5,2,2.25,2.5,2.75,3,3.5]}[style]
    slots=[4*b+p for b in range(bars) for p in pats]
    n=int((lead+bars*4*beat+2)*R); out=np.zeros(n); T=[];M=[];cur=None
    for i,s in enumerate(slots):
        if i%3==0 or cur is None: cur=int(rng.choice(notes))
        t=lead+s*beat+(behind+late.get(i,0)+rng.normal()*jit)/1000
        nxt=lead+(slots[i+1] if i+1<len(slots) else bars*4)*beat
        dur=max(0.07,(nxt-(lead+s*beat))*rng.uniform(.75,.92))
        f=freq(cur)*2**((cents.get(i,0)+rng.normal()*1.5)/1200)
        y=ks(f,dur,rng,bright)*10**((gain.get(i,0)+rng.normal()*.5)/20)
        if ghost and i%7==3: y=ks(f,0.07,rng,bright,t60=.12)*10**(-10/20)
        if slide and i%9==4:
            # slide up from 2 semitones below in first 120 ms
            ratio=np.ones(len(y)); m=min(len(y),int(.12*R)); ratio[:m]=2**(np.linspace(-2,0,m)/12)
            pos=np.cumsum(ratio)-1; y=np.interp(pos,np.arange(len(y)),y)
        at=int(round(t*R)); e=min(n,at+len(y)); out[at:e]+=y[:e-at]; T.append(at/R); M.append(cur)
    return out,np.array(T),np.array(slots),np.array(M)
