# The Pultec trick on bass, with Logic's Vintage Tube EQ

**Status 2026-12-27: measured in Logic and judged blind once, one bass, one listener: Forward had the most energy, Classic was the worst, Deep and the bass as it was could hardly be told apart. In the end the listener kept Dip 0.3 kHz 5 and Low Peak 1 kHz 6.5 (Drive 4, Silky), together with 4 dB less at 1 kHz (Q 0.8) in the guitars and synth that covered the bass.** Tags as in `logic-master/references/pultec.md`: **M** measured, **S** sourced, **I** inferred.

## What it does
- Boost and Atten on the same low frequency do not cancel. The cut starts about half an octave above the boost, so the result is a low shelf with a wide dip above it (**S**, Sound On Sound, plots of a real EQP-1A).
- Both at 2.5 on the hardware dial: about +3 dB in the bass and -2 dB in the mids (**S**, same).
- Turning only the boost down gives a different shape: less weight for the same mud (**S**, Puremix, Fab Dupont).

## Starting points from the sources
| Name | Setting on the hardware's 0-10 dial | Source |
|---|---|---|
| Deep | 30 Hz, boost and atten equal; named as the good position for bass guitar | Sound On Sound |
| Classic | 60 Hz, boost and atten equal, 2 to 5 | Sound On Sound, Sweetwater |
| Thick | 100 Hz, boost about 4, atten a little over 4, some 3 kHz | Puremix |
| Forward | mid unit (MEQ-5): dip 300 Hz, boost 1 kHz | Universal Audio |

Logic's panel has the same 0 to 10 dials, and `plugin_params.py` reads and sets them (**M**).

## Measured in Logic (**M**)
One DI bass, last in the chain, Drive 4 and Silky as loaded, change in dB against the same bass without the plug-in:

| Setting | 40 Hz | 80 Hz | 160 Hz | 300 Hz | 500 Hz | 700 Hz | 1 kHz | 2 kHz | Level |
|---|---|---|---|---|---|---|---|---|---|
| all dials at 0 | 0.2 | 0.2 | 0.4 | 0.7 | 1.0 | 0.8 | 0.7 | 0.5 | +0.3 |
| Deep, 30 Hz 4/4 | 2.9 | 2.5 | 1.7 | 0.0 | -0.6 | -0.9 | -0.6 | 0.0 | +2.2 |
| Classic, 60 Hz 4/4 | 3.0 | 2.9 | 2.8 | 2.1 | 1.2 | -0.1 | -0.9 | -0.7 | +2.8 |
| Forward, dip 0.3 kHz 4, low peak 1 kHz 4 | -0.1 | -0.7 | -2.1 | -3.3 | -1.2 | 0.9 | 2.7 | 1.2 | -1.0 |
| Deep and Forward | 2.6 | 1.7 | -0.8 | -4.0 | -2.9 | -0.8 | 1.4 | 0.7 | +1.0 |

Classic lifts 100 to 300 Hz as well, so it can add mud. The bass moved by less than 1 ms.

- **First ask what the song covers.** Here the rest of the song was 6 to 10 dB over the bass above 250 Hz, so every version changed the whole song by 1.2 dB at most: too little to hear. Dip 7 and low peak 8 gave the bass +7 dB at 500 to 2500 Hz and the song +2 dB.
- **Drive is weak.** With all dials flat, Drive 9 and 11 added about 1 dB of overtones at most (Smooth; Silky and Punchy almost nothing). For saturation take Decapitator.

## Choosing
- Look first where kick and bass are strongest. If both sit at 60 to 90 Hz, start with Deep; Classic and Thick add where the kick already is (**I**).
- "Energy" on small speakers comes from the mids, not from 30 Hz: try Forward alone and with the low trick (**I**).
- Before or after the compressor or amp sound matters: a boost before it is squeezed and distorted, one after it is not. Try after first (**I**).
- Compare at equal loudness, in the song and not solo. The louder one always seems to have more energy.
- The user's ear decides. Measurements only say what changed.

Sources: [Sound On Sound, EQP-1A review](https://www.soundonsound.com/reviews/pulse-techniques-eqp-1a), [Puremix, low end trick](https://www.puremix.com/blog/fab-dupont-pultec-low-end-trick), [Universal Audio, Pultec tips](https://www.uaudio.com/blogs/ua/pultec-collection-tips-and-tricks), [Sweetwater, boost and attenuate](https://www.sweetwater.com/insync/boost-and-attenuate-on-pultec-eqs/)
