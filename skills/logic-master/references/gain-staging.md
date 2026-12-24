# Input trim

**Our inference from measurements, not the user's words:** the saved presets fit a mix at about -15 LUFS. The user's three past mixes with a matching master measured -14.9, -15.0 and -15.1 LUFS, limiter 1 is saved at +3.0 dB and the target is -12.

- Held on the first live master (2026-12-23, one song): mix -20.88, trim +6.0, stage0 -14.88 (exactly +6.00), peak +2.88 dBTP; limiter 1 needed +3.3 dB for -12 and +1.2 for -14, against the saved +3.0 (the user picked -14, so +1.2 was kept).
- trim = -15 - mix LUFS, rounded to 0.5 dB (`loudness_plan.py --trim`). For -23.4 LUFS that is +8.5 dB.
- Set it as the Gain of the audio region on MASTERED (Region inspector). It comes before the plug-ins and is non-destructive. RAW stays untouched; comparisons are level-matched anyway.
- Total gain needed is unchanged; it is split: trim, then limiter 1.
- It is part of the plan and approved with it.

Peaks may then pass 0 dBFS inside the 32-bit float chain. They pass between plug-ins unharmed (`measure.py` counts them as clipped in a float stage bounce), but the Compressor's saved Distortion Soft rounds peaks near 0 dB. Keep it as part of the preset; if peaks sound gritty or dulled, offer Off, with approval. The trim matches loudness, not peaks. Also:

- every stage bounce is 32-bit float with Normalize off;
- nothing leaves the chain before the limiters in a fixed-point format;
- **no 24- or 16-bit export unless the last accepted bounce's true peak is at or under the ceiling** (for example, both limiters skipped);
- playback is not float all the way: until the limiters are on, peaks over 0 dBFS can distort in the converter, and turning the interface down does not help. **Listening level:** if the peak after the trim is above -1 dBTP, lower the MASTERED fader (it comes after the plug-ins) by that peak plus 1 dB, rounded up (peak +2.6: fader -4.0) while turning knobs in stages 1 to 3. At stage 4 switch limiter 1 on, then return the faders to 0.0 before setting its gain. **Before every bounce MASTERED and Stereo Out must read 0.0 dB: read them, do not assume.** If they cannot be read, the user confirms by eye. Set the fader with `mix/logic_ax.py ... set --name MASTERED --fader-db -4.0` (logic-mix, "Apply").
- `compare.py` turns both blind copies down equally so that neither peaks above -1 dBTP: judge a stage on those.
