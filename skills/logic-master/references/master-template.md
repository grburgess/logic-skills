# Master template: "master session"

- Path: `/Users/jburgess/Music/Audio Music Apps/Project Templates/master session.logicx` (always this name; saved 2026-12-21)
- Described 2026-12-23: chain and purposes by the user; settings read (nothing written) from a fresh project made from it.

## Tracks and routing

All go straight to Stereo Out, faders 0.0 dB, pan centre.

| # | Track | Channel mode | Use |
|---|---|---|---|
| 1 | RAW | Mono as saved | the original unmastered track, for the user's own comparison |
| 2 | MASTERED | Stereo | the chain below |
| 3 | AUTO MASTER | Mono as saved | compare with Logic's Mastering plug-in; "rarely" used |
| 4, 5 | COMP 1, COMP 2 | Mono as saved | other songs to compare with, if there are any |

- Stereo Out: MultiMeter on (only measures); Logic's Mastering plug-in is there, bypassed.
- Tracks play together and add up: before every bounce only MASTERED may be audible.
- After placing a stereo file on a track saved as Mono, check that its channel mode shows Stereo.

## Plugin chain on MASTERED, in order

The user usually turns them on "in order from top to bottom", fixing each setting in stages. As saved, only the first is on.

| # | Plug-in | Purpose (user) | Preset and saved settings |
|---|---|---|---|
| 1 | Linear Phase EQ | target single frequencies | Default Preset; all bands 0 dB, low and high cut off, Stereo |
| 2a | Vintage Tube EQ | Pultec sound; starting preset that the user tweaks | `PULTEC`: Low Boost 2.2, Low Atten 1.0, Low Freq 40.5 Hz; High Boost 3.6 at 6 kHz, Bandwidth 4.8; High Atten 0 at 20 kHz; mid section in, all 0; Silky, Drive 4.0, Volume 0.0 dB, phase setting Natural |
| 2b | Warmy EP1A V2 (third party) | the same job. Use ONE of 2a and 2b, never both | `Manual`: all boosts and cuts 0; Input, Output and THD centred |
| 3 | Compressor | evens things out | `my master comp`: Vintage VCA, threshold -20 dB, 2.1:1, attack 50 ms, release 77 ms with Auto Release on, knee 0.7, RMS, Auto Gain off, make-up 0, Distortion Soft, mix 100 % |
| 4 | Adaptive Limiter | gain and balance | `first master limit`: Gain +3.0 dB, ceiling -0.3 dB, lookahead 50 ms, True Peak OFF, Remove DC on |
| 5 | Adaptive Limiter, **dual mono** (L / R / Couple) | tames what is left | `secong master limit`, both sides: Gain 0, ceiling -0.3 dB, lookahead 50 ms, True Peak ON, Remove DC off |

Nothing in the chain is a stereo widener.

## Limiter 2 is dual mono: read both sides

On every new copy, read **both** sides of limiter 2 before use, and both sides of any plug-in after loading a preset. Both must match the values above.

History: until 2026-12-23 the right side had True Peak off and Remove DC on, in the template and the saved preset; both are fixed and were read back on both sides (the right ceiling was -0.3 all along). The first reading of the template that day saw only the left side. Masters made before the fix carry the fault.

- Setting a value with Couple on moves both sides by the same amount and keeps their difference.
- The L / R / Couple buttons move about 20 px when the window opens at another width, and a click can miss: look which is lit, and read back, before every write.
- Backup of the earlier template: `/Users/jburgess/Music/Logic/template backups/`. Only the user, or a session they ask, changes the template.

## The user's habits

- "I sometimes a soundtoys decapitator to add a hint of saturation and the compressor can also be used for tone shaping and warthm no?" (2026-12-23). Decapitator: an optional stage between the Compressor and limiter 1 (`stages.md`). Compressor: evenness, or tone.

## What the user always changes

Each plug-in in turn; the user may tweak the Pultec preset (on the first live run it was kept unchanged).

## What the user never changes

Not said yet.

## Reference tracks

None for "Too Familiar" (user, 2026-12-23).

## Usual loudness

Target: **-12 LUFS integrated**, the user's default (2026-12-23), unless they say otherwise.

First live run (one song, "Too Familiar"): offered -12 and -14 blind, the user picked **-14**. We offer both (our choice, after one song); the user has not asked for that.

Past masters, measured from the user's own files on 2026-12-23 (history, not the target):

| Song | Mix LUFS | Master LUFS | Master true peak | Side/mid, mix to master |
|---|---|---|---|---|
| this machine is broken (master dated 2026-12-21, the most recent) | -14.9 | -12.8 | -0.3 | -16.7 to -11.1 dB |
| uncomfortable (2024) | -15.0 | -13.2 | -0.5 | -10.5 to -9.8 dB |
| unsatisfaction 2 (2024) | -15.1 | -15.9 | -2.9 | -11.5 to -9.6 dB |

Masters without a matching mix: having second thoughts -10.4, winding down -12.0. All three pairs got wider; part of this is the limiter 2 fault (history above), so it is not a sound to aim for.
Those old mixes peaked at about 0 dBTP; two of them had thousands of clipped samples.

## Ceiling

Default: not decided yet (see `delivery.md`). Saved in both limiters: -0.3 dB. The first live master used -1 dBTP, approved with its plan (2026-12-23); not confirmed as a default.

## Delivery formats

- Finished masters go to `/Users/jburgess/Documents/production/personal/master/` (user, 2026-12-23).
- Format (chosen by us, the user asked for "whatever format is best WAV", 2026-12-23): 24-bit WAV at the mix's own sample rate, dithered, no sample-rate conversion. Reason: 24-bit keeps far more range than a finished master needs, and not converting adds no processing.
