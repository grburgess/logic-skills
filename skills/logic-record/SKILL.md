---
name: logic-record
description: Set up, check and prepare a recording of a bass guitar (DI) or a mono hardware synth in Logic Pro, and fit it to the song. Use for "record bass", "check my bass take", "the bass is muddy", "the bass and kick fight", "record a synth", "set up my MiniBrute", "add a hardware synth", "the synth is late", "is the synth out of tune", "clean up the synth take". Not for balancing a whole song (logic-mix) or the finished stereo file (logic-master).
---

# logic-record

From a new track to a clean take that sits in the mix. Two instruments, same seven steps; where they differ, the step says **Bass** or **Synth**.
Status 2026-12-27: the checks have read one real bass part and one real synth recording with its MIDI; the bass edits have not passed a blind listening test. Setting up and recording are not proven live yet.

The safety rules in `~/.claude/skills/logic-mix/SKILL.md` apply: read its "Rules" and "Preconditions" first. Work only on the copy in `copy-record.json`, never the original or template; never answer a save prompt; one session drives Logic; never edit raw audio in place.

`PY` is `uv run --no-project --with numpy --with scipy python`. `mix/` is `~/.claude/skills/logic-mix/scripts/`.

Reference, only when you need facts on a third-party plug-in: `../logic-mix/references/plugins.md`. Do not load it otherwise.

## What matters to the user

**Bass**: clarity, sitting right in the mix, sitting right with any kick (2026-12-24). Edits serve those.
**Synth**: in their mix of industrial electronic music and rock, usually a bass-like sound or a texture (2026-12-25). Ask which: the bass must be clear, a texture may be dirty. Either may drift on purpose, to unsettle: ask before treating drift as a fault.

## 1. Project

A new song: `mix/folders.py song --song "<song>" --original "<template>.logicx"` (the template closed in Logic). An existing song: use its recorded copy. For bass, ask what kick the song has, or if there is none yet.

## 2. Set up the track

1. Call `logic-intern` to list the tracks. **Bass**: Input 2, mono, with the user's chain. **Synth**: one stack each, with `synth patch` (External Instrument, sends the MIDI, fader all the way down) and `synth audio` (audio, mono, the synth's own input), both to the stack's bus. For a synth without a stack, call `synth-engineer` for the track plan; it asks for what nobody has read: input, MIDI port, channel, free bus. Pass those questions on, do not answer them yourself.
2. Best start: have the intern duplicate an existing track of that kind, which keeps input and all plug-ins. Its second call runs only the list the user approved.
3. Choosing a physical input or MIDI port, the click and the recording itself are the user's.

## 3. Record

**Bass**: the user plays. Ask for at least two takes with the drums audible, and no plug-in printed: the DI stays raw.
**Synth**: warm and tuned first. Then a test from bar 1: a plain bright saw, one oscillator, filter open, no glide, no vibrato, fast attack; two silent seconds, one held note, then eight notes of about 0.2 s with rests, all different (longer or much shorter ones hide a doubled signal; a copy more than about 35 ms late can still escape the report, but is heard as an echo). The path is tested here, so the song's patch does not matter; note its settings first, or it is lost. Do steps 4 and 5 with the test, put the path right, then record the part. If tuning matters and the part has vibrato or glide, record the test again afterwards: the difference in `offset_cents` is the drift.

## 4. Export and measure

The user exports each take (and for bass the kick), dry, from bar 1, same length, into `~/logic-work/<song>/recording/`: select the track, File > Export > 1 Track as Audio File, with "Bypass Effect Plug-ins" on. For the sound in the mix, export once more with plug-ins on. **Synth**: also the MIDI that played it, as a MIDI file, into the same folder: File > Export > Selection as MIDI File. The region must start at bar 1: a bar off, and the report warns that they "do not fit"; export again then. If several regions went into one MIDI file, Logic 13 puts an empty bar in front: add `--empty-bar`.

`PY scripts/bass_check.py <bass.wav> --kick <kick.wav> --bpm <tempo> --json <report.json>`
`PY scripts/synth_check.py <synth.wav> --midi <part.mid> --json <report.json>`

Once per take. Tell the user how many notes were found; if that is clearly wrong, do not use the edit list. Pass on its `warnings`: they say what was not judged. `off_notes` is a pitch that is off every time (string, fret or hand): one remark, not a list of edits. Bass without a kick yet: leave `--kick` out and say that the fit with the kick is still open. Synth without MIDI: leave `--midi` out; then only level, noise and input are checked.

## 5. Advice

1. Call `bass-engineer` or `synth-engineer` with the report, the chain as read, what else plays, the user's words, and the producer's notes if there are any. Everything in the prompt, no file paths.
2. In a full mix, `rick-rubin-producer` speaks first, and moves on other parts, such as the kick, go to the mix's engineer (`brendan-obrien-engineer`, or whoever sits there: `logic-mix/references/agents.md`), who fits them into the one mix plan.
3. Show the user one plan. Ask once for approval.

If an agent is unavailable, say so; do not replace it with your own taste.

## 6. Apply

- Levels, new tracks, Logic's own plug-ins: `logic-intern`. Plug-in settings: `mix/plugin_params.py`, as in logic-mix.
- Edits to audio are by hand: give bar, beat and amount. Timing with Flex or by moving the cut note, note level with region gain, noise by cutting the gap.
- Then the user listens with the whole mix playing, before and after, at matched level. If the user prefers "before", go back.
- Pages for these, one command each and no HTML (fields: `~/.claude/skills/logic-mix/references/pages.md`): `pages.py compare` for before and after bounces (`title`, `blind`, `versions: [{name, audio}]`); `pages.py blind-check` to test whether the notes `bass_check` flags really stick out (`title`, `audio` the dry take, `clips: [{at, key}]`, with as many passed notes as flagged ones).

## 7. Notes

Follow `~/.claude/skills/logic-mix/references/song-notes.md`; the notebooks are `bass-engineer.md` and `synth-engineer.md`.
