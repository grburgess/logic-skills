# Soundtoys: how to control them and how the user sets them

Read this when a strip has a Soundtoys plug-in or the plan wants one. Tested live 2026-12-24 on a throwaway copy
(Logic 13.0.1, Soundtoys 5.5.5). In the mixes these are the user's sound: keep them, list them with their settings
in the digest, and change them only with approval.

## Control

1. `inserts.py list`, then `inserts.py open --track N --name STRIP --slot K --plugin NAME`.
2. `live.py controls-view --window STRIP` (logic-master/scripts; accepts mix copies).
3. `plugin_params.py --window STRIP --plugin NAME list`, save the output, then `set`, one change at a time.
4. `live.py close-plugins --window STRIP`.

| Plug-in | Read | Write | Tested |
|---|---|---|---|
| EchoBoy | all 25 | yes | Mix, Echo1Time, Feedback, Saturation, HighCut, OutputGain, Mode, Style, Echo2Note; all restored exactly |
| Decapitator | all 12 | yes | Drive, Style, Punish, Tone, HighCut, HighSlope; all restored exactly |
| SuperPlate | all 26 | yes | Plate Style, Analog Style, Decay, Low Cut; all restored exactly |
| Radiator | all 8 | yes | Bass, Noise (restore not run) |
| EffectRack | Bypass and Slot1-6 Solo | not tried | **The plug-ins inside show as "Unassigned": the user reads and sets those by hand** |
| The other 18 | names in `PLUGINS` | not tried | one parameter first, read back, restore |

Logic shows some switches wrongly in Controls view. Use `--raw`:

| Switch | raw 0 | raw 1 | raw 2 |
|---|---|---|---|
| Decapitator HighSlope | "Off" = Gentle | "On (Base Channel 1)" = Steep | |
| Radiator MicLine | "Off" = LINE | "On (Base Channel 1)" = MIC | |
| SuperPlate Low Cut Slope | -6 dB | -12 dB | "On (Base Channel 16)" = -24 dB |

The names on the right come from the plug-ins themselves, read outside Logic.

## What the user's songs contain

Read 2026-12-24 from the saved settings in the song folder (2,161 settings). Seven settings come from the user's
project templates ("basic synth", "gallabama", "Jam Session") and are in up to 95 songs unchanged, so a plug-in at a
template setting is not evidence of a choice. "Own" leaves out every setting found in 8 songs or more. The data does
not say which instrument a plug-in was on, or whether it was switched on.

| Plug-in | Songs | Own | Typical own setting (median, middle half) |
|---|---|---|---|
| Decapitator | 129 | 82 | Drive 4.1 (2.4-5.6); Style T 27, N 21, E 20, A 20, P 9 %; Tone -2.4 dB (-5.6 to 0.3); Mix 100 % (92-100); Punish on 7 %; AutoGain on 98 % |
| SuperPlate | 69 | 68 | Stocktronics 38 %, Classic 140 21 %; Decay often 0.5; PreDelay 37 ms (0-92); Low Cut 111 Hz; High Cut 4.4 kHz (3.1-6.1) |
| EchoBoy | 73 | 64 | Saturation 11 dB (5-16); Feedback 0.49 (0-0.71); Mix 51 % (45-100); character styles (edited, TelRay, Transmitter, Telephone) |
| EffectRack | 115 | 43 | contents not readable |
| Devil-Loc Deluxe | 46 | 38 | Crush 6.9, Crunch 3.6, Darkness 2.1 kHz, Mix 67 % (46-72) |
| PanMan | 36 | 36 | Width 135, Rate 1.4 |
| PrimalTap | 31 | 31 | varied |
| FilterFreak2 | 29 | 29 | varied |
| Radiator | 112 | 26 | Bass 10 dB, Treble 9.8 dB, Mix 85 %, Noise on 73 % (template: Bass 10, Treble 4.8, Mix 54, Noise off) |
| MicroShift | 24 | 24 | Style I 53 %, Mix 51 % (39-83) |
| Crystallizer | 22 | 22 | varied |
| Sie-Q | 30 | 20 | gentle: Mid 1.5 kHz, Drive 0 |

In short: dark rather than bright (Tone down, High Cut in use), saturation and echo as character, short filtered plates.

## When to reach for one

The user's words: Decapitator is what they use for saturation. The rest is general practice, a starting point and
not a rule. Match loudness before comparing: AutoGain does not do it exactly.

| Need | First choice | Start |
|---|---|---|
| Warmth, edge, a part that gets lost at low level | Decapitator | the user's range: Drive 2.5-5.5, Tone at or below 0 |
| A hint of it on a master | Decapitator | `logic-master/references/stages.md` |
| Thicker lows or a dirtier channel | Radiator | Mix 50-85 %. Bass 10 dB adds a lot below 200 Hz: measure the low end. Check Noise |
| Drums or a room crushed for energy | Devil-Loc Deluxe | in parallel, Mix 30-70 % |
| Echo with character | EchoBoy | on a send Mix 100 %; on an insert the user's own Mix |
| Short, dark space | SuperPlate | on a send Mix 100 %; Low Cut near 110 Hz, High Cut 3-6 kHz |
| Width without panning | MicroShift | check mono |
| Small tone shape | Sie-Q | 1-3 dB |

Traps:
- Decapitator's Low Cut with a low Mix thins the bass (measured 2026-12-23): leave it at 20 Hz.
- Radiator's Noise is on by default in a fresh instance: audible hiss in quiet parts.
- Several saturators in a row add up: ask what each one is for before adding another.
