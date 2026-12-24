# The stages

Set the listening level first (`gain-staging.md`). One plug-in at a time, top to bottom, each fixed first.

| Stage | Purpose and listen for | Start (as saved) | Controls, one at a time | Stop rule |
|---|---|---|---|---|
| 1 Linear Phase EQ | Target single frequencies: boom, mud, ring, harshness, excess low end | All bands 0 dB, cuts off | One band: frequency, then gain | The named problem is gone, before the body thins |
| 2 ONE Pultec: Vintage Tube EQ or Warmy EP1A, never both | Broad classic tone: weight, air; kick against bass | `PULTEC` or `Manual`. Read `pultec.md` | Colour check, low end, then high end | Next step not clearly preferred; large moves mean back to stage 1 |
| 3 Compressor | Evenness, or tone and warmth; pumping, flattened drums | `my master comp`: -20 dB, 2.1:1, attack 50 ms, auto release | Threshold, then ratio, attack, release, make-up | See below |
| 4 Adaptive Limiter 1 | Gain and balance; drum impact, distortion | Gain +3.0 dB, ceiling -0.3, True Peak off | Gain | Target reached, or damage heard first |
| 5 Adaptive Limiter 2 | Tames what is left; stray peaks, grit | Gain 0, ceiling -0.3, True Peak on, BOTH sides | Ceiling: the approved one | Peaks held with no added distortion |

Order of work, from the live run: stages 1 to 5, pick the loudness, then test colour on the picked version.

## Stage 1

Do not trust the drawn curve in the sub range. Measured 2026-12-23: -2 dB, Q 5.9 at 33 Hz gave -0.55 dB at 33 Hz and -0.51 dB at 37 Hz (a note the song needed). Measure any cut below about 60 Hz:

`PY scripts/tone_level.py <before.wav> <after.wav> --hz 33 37`

## Stage 2

Bounce the preset as loaded before easing it back on theory (`pultec.md`, "Measured on a master").

## Stage 3: two purposes

Ask which the user wants: evenness, tone, or both. Skipping it for evenness does not settle tone.

- **Evenness:** start at the preset. Watch gain reduction on the loudest section; aim to start at about 1 to 2 dB (our starting aim). With none, lower the threshold; with more than about 3 dB, raise it.
- **Tone** (our suggestion, not yet proven by ear): 0.5 to 1 dB of reduction, high threshold; the circuit model gives the colour (Vintage Opto rounder and slower than Vintage VCA). On bass-heavy songs the lows trigger it first.

The compressor was not tried on the live run, so none of this is measured.

## Stages 4 and 5: limiter gain

Limiter 1 starts at the saved +3.0 dB, then is set from the latest accepted bounce with both limiters off: run `loudness_plan.py` on it without `--trim`; `gain needed` is the first Gain (not added to +3.0). Then bounce and correct by the LUFS miss; expect to need more (once). Measured 2026-12-23: the estimate said +1.4 dB from a -13.38 LUFS bounce and -12 target; +1.4 on limiter 1 alone gave -12.77. The correction was not like for like: +3.3 with both limiters (ceiling -1, right side fixed) gave -11.99.

Limiter 2 keeps gain 0 and takes the approved ceiling. After stage 5 measure again; if more than 0.5 LU off target, change only limiter 1's gain. To share peak control, raise limiter 1's ceiling to 0 or move 1 to 2 dB of gain to limiter 2, with approval. Leave True Peak as saved. Limiter gain runs 0 to 12: a quieter version may need a lower region trim (approval).

## Optional: Decapitator (the user's colour stage)

Not in the template. The user: "I sometimes a soundtoys decapitator to add a hint of saturation". It needs its own approval unless it is in the plan table. Inserted between the Compressor and limiter 1, **Stereo** not Dual Mono; inventory references after it change.

- Recipe: style A, Drive 2.5, Mix 10 to 20 %, Auto Gain on, **Low Cut left at 20 Hz**.
- Do not raise Low Cut with Mix low: the filtered signal replaces that share of the original. Measured 2026-12-23: Low Cut 120 Hz at Mix 20 % took 1.3 to 1.7 dB off everything below 90 Hz. At 20 Hz: loudness within 0.04 LU, about 0.3 dB from 60 Hz to 8 kHz, -0.5 to -0.9 dB at 20-40 Hz, -1 dB above 8 kHz.
- One blind test against the picked version at matched loudness; drop it if not clearly better. (On the live run the user preferred the version without it.)

## Each stage

1. State its purpose. Before the first change to a plug-in, save every value to `params-stage<N>.json` (or as the user reads them). Never overwrite it, a bounce or a params file: use -2, -3. A value that cannot be read is not changed.
2. Switch it on. One control at a time: copy check, write, read back, line in `changes.md`: time, plug-in, control, before, after.
3. Once settled by ear, bounce `bounces/stage<N>.wav`. Compare blind with the previous accepted bounce (stage off).
4. Measure before and after: LUFS, true peak, band energy (`compare.py` prints all three differences), then the two checks below.
5. Keep it only if it is clearly better. If not, **undo**: restore the saved values and bypass it.

Name any kept width change in the handoff.

## Left against right, and side/mid

A plug-in can hold different left and right settings, and its window may show only one side. The live run's fault (`master-template.md`) was found this way.

Before stage 1 (the reference is the mix), and after every stage (the reference is the previous accepted bounce):

```
PY scripts/lr_check.py --ref <before.wav> <after.wav>
PY scripts/side_mid.py <before.wav> <after.wav>
```

Once a limiter is on, add `--ceiling <dBTP>`. Per band it compares level (left minus right), correlation and the phase of right against left; a time offset shows as phase. The thresholds are ours: 0.3 dB in level, 5 degrees or a 0.05 fall in correlation below 250 Hz. A band whose sides are nearly unrelated has no meaningful phase and is reported so. A flag means **check both sides of this plug-in**. A clean result with a plug-in off says nothing about its settings: read both sides too.

Read `side_mid.py` section by section: the fault moved a near-mono ending from about -24 to -12 dB.
