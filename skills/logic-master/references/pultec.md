# Pultec stage: Vintage Tube EQ or Warmy EP1A

Tags: **M** measured (Warmy 2.1.2 rendered offline outside Logic; Logic's EQ only as below, on one song), **S** sourced (maker, manual, engineer or review), **I** inferred. Full research with links, in the author's own notes and not in this repo: `~/coding/home_setup/self-learning-loop/logic-master-skill/artifacts/research-pultec.md`.

## Rules

- ONE emulator, never both.
- Start from the user's preset as loaded. Record every value; **do not zero it**. (Vintage `PULTEC` is shaped; Warmy `Manual` is saved flat.)
- **Dial numbers are not dB** on Warmy (**M**).
- **Never carry settings from one plug-in to the other** (**I**: steps, ranges and curves differ).
- **Excess low end goes to the Linear Phase EQ first** (**I**). A small Warmy low cut lowers everything up to a few hundred Hz or more (**M**), not just the excess.

## Measured on a master (2026-12-23, one song)

Vintage `PULTEC` preset as loaded, against the same bounce without it: +1.3 to +1.4 dB below 90 Hz, about +2 dB from 250 Hz to 4 kHz, +2.8 dB at 4-8 kHz. Mostly a level rise with a tilt up, **not** the 40 Hz bass boost the dials suggest. It lowered the estimated peak limiting from 6.8 to 5.8 dB, and the user kept it unchanged in a blind test. The producer had advised starting near zero: **bounce the preset before easing it back on theory.**

## Vintage Tube EQ (Logic) parameters (**S**, Apple)

- Pultec unit: In/Out; Low Boost 0-13.5 dB; Low Atten 0-17.5 dB; Low Freq 20-100 Hz (20, 30, 60, 100 and between); High Boost 0-18 dB; High Bandwidth narrow to broad; High Freq 1-16 kHz; High Atten 0-16 dB; High Atten Sel 5-20 kHz.
- Mid unit: In/Out; Low Freq 0.2-1.0 kHz; Low Peak 0-10 dB; Dip Freq 0.2-5 kHz; Dip 0-10 dB; High Freq 1.5-5 kHz; High Peak 0-8 dB.
- Common: Output Model (Off, Silky, Punchy, Smooth); Drive (colours even with flat bands); Volume ±25 dB (from the iPad guide); Phase Natural or Linear.

## Warmy EP1A V2 parameters (**M**: plug-in parameter list and faceplate)

- Low_Boost, Low_Cut, High_Boost, High_Cut: 0-10.
- Low_Freq: 20, 30, 60, 100, 200, 400, 800 Hz.
- High_Freq: 3, 4, 5, 8, 10, 12, 16 kHz. High_Cut_Freq: 3, 4, 5, 10, 20 kHz.
- Bandwidth: 0 sharp to 10 broad. INPUT, OUTPUT: -18 to +18. THD: -10 to +10, default 0.
- Interface: EQ On/Off, tube selector, oversampling, A/B, undo, presets.

## Low boost and cut together

They do not cancel: the filters differ and the cut reaches higher (**S**). The result is a low shelf plus a dip above it. Where the dip lands depends on the settings. Warmy, written selector boost/cut, against flat (**M**):

| Setting | 30-60 Hz | Deepest dip |
|---|---|---|
| 30 Hz 2/2 | -0.2 dB | -1.9 dB near 1 kHz |
| 30 Hz 3.5/2.5 | +2.5 dB | -2.5 dB near 1 kHz |
| 60 Hz 2/2 | -0.2 dB | -2.6 dB near 2 kHz |

So at equal Warmy dials there is no net low boost, and boost plus cut raises lows relative to the midrange. On a bass-heavy mix that can hurt (**I**). Logic's curves are not mapped: judge from the bounce.

Warmy at small settings is a wide level shift, not a sub shelf: 30 Hz boost 1 is +1.1 dB and cut 1 is -2.0 dB, up to about 500 Hz (**M**).

## High end

Boost is a peak with variable width; attenuation is a separate shelf, so both work together (**S**). Broad first; attenuate only if harsh (**I**). Warmy 10 kHz boost 2: +2.9 dB broad (still +1.0 at 2 kHz), +5.3 dB sharp (**M**).

## Colour

Vintage Drive and Output Model, and Warmy tubes and THD, colour the signal with flat EQ (**S**). Warmy THD +5 adds strong third harmonic and drops level 1.3 dB at -6 dBFS in (**M**). On bass-heavy, little-dynamics material, raised drive is constant intermodulation (**I**).

## Working it

- One control, one small step: Warmy 0.5 on the dial, Logic about 0.5 dB (**I**).
- Match Volume/OUTPUT to the bypassed level before judging (**S**).
- Compare with the insert bypass, not the EQ In switch, which may leave the colour in (**S** for hardware).
- Listen for kick against bass, raised hi-hat, harsh consonants (**S**), on the loudest and a sparse section.
- If more than about 1.5 dB or 2-3 dial points seem needed, go back to the Linear Phase EQ (**I**).
- Broad tone only; narrow problems belong to the Linear Phase EQ (**S**). Skip the stage for a one-note fix or if the sub range cannot be monitored (**I**).
