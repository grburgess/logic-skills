# The Pultec trick on bass, with Logic's Vintage Tube EQ

**Status 2026-12-27: researched, not yet heard or measured in Logic.** Tags as in `logic-master/references/pultec.md`: **M** measured, **S** sourced, **I** inferred.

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

Logic's dials are not that dial: Low Boost goes to 13.5 dB and Low Atten to 17.5 dB. Set them, then measure what came out (**I**).

## Choosing
- Look first where kick and bass are strongest. If both sit at 60 to 90 Hz, start with Deep; Classic and Thick add where the kick already is (**I**).
- "Energy" on small speakers comes from the mids, not from 30 Hz: try Forward alone and with the low trick (**I**).
- Before or after the compressor or amp sound matters: a boost before it is squeezed and distorted, one after it is not. Try after first (**I**).
- Compare at equal loudness, in the song and not solo. The louder one always seems to have more energy.
- The user's ear decides. Measurements only say what changed.

Sources: [Sound On Sound, EQP-1A review](https://www.soundonsound.com/reviews/pulse-techniques-eqp-1a), [Puremix, low end trick](https://www.puremix.com/blog/fab-dupont-pultec-low-end-trick), [Universal Audio, Pultec tips](https://www.uaudio.com/blogs/ua/pultec-collection-tips-and-tricks), [Sweetwater, boost and attenuate](https://www.sweetwater.com/insync/boost-and-attenuate-on-pultec-eqs/)
