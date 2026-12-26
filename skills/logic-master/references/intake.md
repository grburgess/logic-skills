# Intake: sending a mix back

A quiet mix is not a fault. Give `logic-mix` the exact change. **Do not repair a mix on the master.**

| Result | Send back with |
|---|---|
| Clipped, or true peak above -1 dBTP | Lower Stereo Out by a stated number of dB (at least peak + 1) and bounce again. If it still clips, find the clipping channel or plugin |
| A limiter or heavy compression on Stereo Out, or a gap warning | Bypass it and bounce again. Continue only if the user says the density is intended and nothing limits the bus |
| Tail may be cut | Listen to the end; if cut, bounce with a later end bar and audio tail on |
| Wrong format or channel count | Bounce again: stereo WAV, 32-bit float, session rate |
| Buried, harsh or unbalanced part | Name the track and the move |

## A clipped or too-hot mix with no new bounce

If the user will not or cannot re-bounce, say what stays in the master (the clipped samples, with the count from `check_intake.py`, and the peak) and that mastering cannot repair it. Then offer two choices; the user decides:

- **(a), recommended:** a new bounce from the project through logic-mix, Stereo Out down by peak + 1 dB. A mix older than logic-mix has no handoff: this means a copy of its project.
- **(b):** go on with this file, only on the user's explicit yes, recorded in `plan.md`, the handoff and the song notes.

## Sections by band

Section times come from the handoff or the song's mix notes. When the handoff has none, read the incoming mix with song-read: `uv run --project ~/.claude/skills/song-read song-read analyze <mix.wav> --out "<master folder>/song-read"`, show its sections and tempo and have the user confirm them; ask whatever it flags, never guess it. `song.md` goes into the digest. When the user corrects a boundary, the tempo or bar 1, record it: `uv run --project ~/.claude/skills/song-read song-read correct <song id> --field sections|tempo|downbeat --was <what song-read said> --now <what the user said> --by logic-master --note "<user's words>" --audio <mix.wav>` (`--audio` adds a song not yet in the bank). If still inferred, label them so.

```
PY mix/section_bands.py <mix.wav> --sections "intro=0-8,heavy1=8-56,heavy2=72-120" --ref heavy1
```

It prints each band per section, the difference from `--ref`, and punch at 60-120 Hz. Show the user the differences that stand out and ask **"Is this intended?"** A difference is a fact, never a fail. "No" sends the mix back with the section named. (2026-12-23: the second heavy part lacked punch and bass; the mix went back and returned as v5c.)

The 10 dB gap line misses 5 to 7 dB of limiting (measured on real bounces), so a clean result does not show the mix is unlimited.

Long silence at the start or end is trimmed by the bounce range.
