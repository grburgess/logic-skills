---
name: logic-drums
description: Write MIDI drum parts and choose drum sounds that fit a Logic Pro song, from its other parts and any percussion already in it. Two or three ideas to hear over the song on a local page, then MIDI files to drag in. Use for "write drums for this song", "design a drum part", "a beat for this", "the drums are boring", "new drums around this loop", "a better fill", "drums like Nine Inch Nails". Not for the level or balance of existing drums (logic-mix) or recording (logic-record).
---

# logic-drums

From the song's own parts to a drum part the user picked by ear.
Status 2026-12-27: used on one real song; the user picked the ninth idea. Import into Logic worked on a throwaway copy: 4 files, 331 notes exported again without a difference. Say the first time that it rests on one song.

This skill does not control Logic. The user exports and drags; the rules in the repo's `CLAUDE.md` still apply: the MIDI goes into a copy, never the original.

`PY` is `uv run --no-project --with numpy --with scipy python`. `mix/` is `~/.claude/skills/logic-mix/scripts/`.

Reference, only when you need facts on a third-party plug-in: `../logic-mix/references/plugins.md`. Do not load it otherwise.

## 1. Ask

Only what is not known yet: the sections with bars, tempo, metre, the feeling, and **may the percussion that is there be replaced, or does it stay?** Never guess that one. Unanswered: it stays.

The tempo must be constant. If it changes in the project, stop here and say that this skill cannot do it yet.

## 2. Export

`PY mix/folders.py drums --song "<song>" --version 1` makes `~/logic-work/<song>/drums v1/` with `stems/`. The user exports into `stems/`, from bar 1, all together, plug-ins on:

- File > Export > All Tracks as Audio Files (or a few group stems: bass, guitars, synths, vocal, existing drums).
- MIDI of the bass and the main riff if they are MIDI: select the regions, File > Export > Selection as MIDI File. Drums that are MIDI too, and the name of their kit. MIDI is read exactly; audio is an estimate, and strings from audio are not to be trusted.

## 3. Song map

```
PY scripts/song_map.py --bpm 96 --metre 4/4 --bars 64 --sections "verse:1-16,chorus:17-32" \
   --part "bass=<bass.mid>" --part "guitars=<guitars.wav>" --drums "loop=<loop.wav>" --out "<drums v1>/map"
```

`--drums` is percussion the song already has. For MIDI drums add their kit: `--kit "beat=motown"`. A MIDI file whose first bar is not bar 1 gets it: `bass=<file>@17`; `@0` takes off the empty bar that Logic 13 puts in front when several regions are exported as one MIDI file. Read the result before passing it on:

- "DOES NOT FIT": wrong tempo or start, or free playing. Fix the tempo or the export. If the part is played freely, tell the designer.
- "SOFT ATTACKS": strings, pads, distorted chords, big rooms. Not every bad row gets this note. Get that part as MIDI, or tell the designer it is a guess.
- "differ in length": the stems were probably not exported together. Export again.
- Compare one row with something the user can confirm ("the bass starts on 1 and the and of 2?"). A shift by a whole step, beat or bar cannot be seen by the script.

## 4. The three advisers

In this order, everything as text in the prompt, never file paths:

Pass the map on whole, above all the row of the part that drives the song, bar by bar over its full loop. Shortened to "mostly this pattern" it cost several refused ideas (2026-12-27).

1. `rick-rubin-producer`, told "drum part, not a mix": song map, sections, what each part is, the user's words. Ask: what must the drums do in each section, where do they stay out, what must they not cover?
2. `trent-reznor-consultant`, with the same and the producer's notes. Ask for one picture and at most two sound or rhythm ideas for the drums only.
3. `drum-designer`, with all of that, what may be replaced, and the lanes of any kit the user named (`PY scripts/kits.py "<kit>"`; without a name it lists all kits).

One result comes out: the designer's. Do not stack the notes of the other two on top. If an agent is unavailable, say so; do not replace it with your own taste.

## 5. Check

Save each fenced block unchanged as `<drums v1>/A.txt`, `B.txt`, `C.txt`. For each: `PY scripts/drum_part.py A.txt --map "<drums v1>/map/song-map.json"`.

- An error: send its text back to the designer (SendMessage), who sends the corrected block. Do not repair a rhythm yourself. After two failed rounds leave that idea out and say so.
- The counts show how the kick and snare meet the other parts. If they contradict what the designer wrote, ask them.

## 6. Listen

```
PY scripts/preview.py A.txt B.txt --map "<map>/song-map.json" --stem "bass=<bass.wav>" --stem "loop=<loop.wav>" \
   --title "<song>" --out "<drums v1>/page"
open "<drums v1>/page/index.html"
```

Give every stem of the song once, with the names used in the song map: `without:` in a part silences the stem with that name. The page switches between the song as it is and each idea while it plays. New drums start 3 LU under the song; for a section that the drums must drive, `--under 1.5` (3 was called weak three times, 0 a bit too loud; one song). Tell the user what it leaves out: channel strips, room and buses; soft hits and grit are estimates.

The user pastes the answer into the chat. **Only their ear decides.** Do not argue with numbers.

## 7. One change round

Send the answer to `drum-designer`: one revised idea. Then steps 5 and 6 into a new folder (`folders.py drums --version 2`; the scripts never overwrite). Stop when the user says yes. If all ideas are refused, ask what was wrong before writing new ones.

## 8. Into Logic, by the user

`PY scripts/drum_part.py <picked>.txt --out "<drums v1>/midi"` writes one MIDI file per track. Then the user, in a copy of the project:

1. New software instrument track per file, with the kit named in the part. For Drum Kit Designer the input mapping stays at GM, its default.
2. Drag the file to **bar 1**. Logic asks to import a tempo even though the file has none: no. The region must start at bar 1; if it does not, stop.
3. Set `level`, `tune`, the saturation for `grit` and the `sound` lines by hand. Soundtoys are normal tools here: `logic-mix/references/soundtoys.md`. A lane that needs its own channel gets its own `track` in the part: change that line and write the MIDI again.
4. Play a section against the preview. If hits are in other places or another drum sounds, stop and compare notes and kit: that would be the first live finding.

Moving, shortening or softening single notes later: `mix/notes.py`, as in logic-mix. Balancing: logic-mix.

## 9. Notes

Follow `~/.claude/skills/logic-mix/references/song-notes.md`; the notebook is `drum-designer.md`. Keep the picked part's text file: it is the easiest thing to change next time.
