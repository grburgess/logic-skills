## Mastering with agents: check left against right after every plug-in, measure presets before judging them, blind-match loudness (2026-12-23) (learning-mastering-too-familiar-2026-12-23) [learning]
tags: music, mastering, logic-master, learning

From the first live logic-master run, [[song-too-familair]] master v1. One song, so strong hints, not laws.

- **Ask what bothers the user before mastering.** The answer ('second heavy part lacks punch and bass') sent the mix back for a section-only fix a stereo master could not make.
- **Compare left with right, and side/mid, after every plug-in.** A dual-mono Adaptive Limiter with mismatched sides (Remove DC and True Peak) put the right bass about 34 degrees out of step and widened a near-mono ending from about -24 to -12 dB. Loudness and peak figures alone did not explain it. Six older masters carry the same mark.
- **Bounce a preset before easing it back on theory.** The PULTEC preset's feared 40 Hz build-up measured as about level; it lifted mids and highs 0.5-1.5 dB and saved about 1 dB of limiting.
- **Linear Phase EQ is not surgical in the sub range.** -2 dB, Q 5.9 at 33 Hz gave -0.55 dB there and -0.51 dB at 37 Hz.
- **Parallel mix plus low cut thins the bass.** Decapitator at Mix 20 % with Low Cut 120 Hz lost 1.3-1.7 dB below 90 Hz.
- **Limiter gain is not loudness 1:1 at first.** +1.4 dB predicted -12.0 and gave -12.8 LUFS. Bounce, measure, correct.
- **Loudness-matched blind picks** went against the usual -12 target: the user chose -14.
- **Prove the export:** subtract the final file from the picked bounce (here -120.7 dBFS peak, dither only).

Driving Logic 13 without the user, all worked: import by File > Import > Audio File; region Gain by double-click in the Region inspector; plug-in bypass by MCP; inserting between slots by clicking the line; bounce by script once the tracks area has a real mouse click; 24-bit and dither by typing in the Bounce pop-ups. Look before pressing OK: one dither click did not stick. Details: `~/Music/Logic/too familair - master v1/skill-notes.md`.


