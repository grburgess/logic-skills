# Soundtoys: the user's everyday tools, and how to control them

The user owns all of these and uses them extensively. Suggest and use them as freely as Logic's own plug-ins; never
say that only Logic's built-ins can be controlled. Settings found in a song are often just where they happened to be:
the user changes them as they go, so judge by the sound and do not treat them as fixed choices.
 Tested live 2026-12-24 on a throwaway copy
(Logic 13.0.1, Soundtoys 5.5.5). List them with their settings in the digest; as with any plug-in, changes need approval.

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

## When to reach for one

The user's words: Decapitator is what they use for saturation. The rest is general practice, a starting point and
not a rule. Match loudness before comparing: AutoGain does not do it exactly.

| Need | First choice | Start |
|---|---|---|
| Warmth, edge, a part that gets lost at low level | Decapitator | Drive 2.5-5.5, Tone at or below 0 |
| A hint of it on a master | Decapitator | `logic-master/references/stages.md` |
| Thicker lows or a dirtier channel | Radiator | Mix 50-85 %. Bass 10 dB adds a lot below 200 Hz: measure the low end. Check Noise |
| Drums or a room crushed for energy | Devil-Loc Deluxe | in parallel, Mix 30-70 % |
| Echo with character | EchoBoy | on a send Mix 100 %; on an insert set Mix by ear |
| Short, dark space | SuperPlate | on a send Mix 100 %; Low Cut near 110 Hz, High Cut 3-6 kHz |
| Width without panning | MicroShift | check mono |
| Small tone shape | Sie-Q | 1-3 dB |
| Movement: filter, tremolo, pan, phase | FilterFreak, Tremolator, PanMan, PhaseMistress | by ear, in time with the song |
| Pitch, reverse echo, strange textures | Crystallizer, PrimalTap, Little AlterBoy, SpaceBlender | by ear |

Traps:
- Decapitator's Low Cut with a low Mix thins the bass (measured 2026-12-23): leave it at 20 Hz.
- Radiator's Noise is on by default in a fresh instance: audible hiss in quiet parts.
- Several saturators in a row add up: ask what each one is for before adding another.
