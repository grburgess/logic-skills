---
name: logic-record
description: Set up, check and prepare a bass guitar recording (DI) in Logic Pro, and make it clear and right with the kick. Use for "record bass", "set up a bass track", "check my bass take", "which bass take is better", "the bass is muddy", "the bass and kick fight", "fix the bass timing". Not for balancing a whole song (logic-mix) or the finished stereo file (logic-master).
---

# logic-record

From a new bass track to a clean take that can be followed, sits in the mix and works with this song's kick.
Status: the measuring is tested on made-up audio only; not proven live on a real take yet.

The safety rules in `/Users/jburgess/.claude/skills/logic-mix/SKILL.md` apply: read its "Rules" and "Preconditions" first. Work only on the copy in `copy-record.json`, never the original or template; never answer a save prompt; one session drives Logic; never edit raw audio in place.

`PY` is `/Users/jburgess/micromamba/bin/python3`. `mix/` is `/Users/jburgess/.claude/skills/logic-mix/scripts/`.

## What matters to the user

Clarity, sitting right in the mix, sitting right with any kick (2026-12-24). Edits serve those.

## 1. Project

A new song: `mix/folders.py song --song "<song>" --original "<template>.logicx"` (the template closed in Logic). An existing song: use its recorded copy. Ask what kick the song has, or if there is none yet.

## 2. Set up the track

1. Call `logic-intern` to list the tracks. The user's bass tracks take Input 2, mono, and carry their chain.
2. Best start: have the intern duplicate an existing bass track, which keeps input and all plug-ins. Its second call runs only the list the user approved.
3. Choosing a physical input, the click and the recording itself are the user's.

## 3. Record

The user plays. Ask for at least two takes with the drums audible, and no plug-in printed: the DI stays raw.

## 4. Export and measure

The user exports each bass take and the kick, dry, from bar 1, same length, into `~/logic-work/<song>/recording/`: select the track, File > Export > 1 Track as Audio File, with "Bypass Effect Plug-ins" on. For the sound in the mix, export both once more with plug-ins on.

`PY scripts/bass_check.py <bass.wav> --kick <kick.wav> --bpm <tempo> --json <report.json>`

Once per take. Tell the user how many notes were found; if that is clearly wrong, do not use the edit list. Pass on its `warnings`: they say what was not judged. No kick yet: leave `--kick` out and say that the fit with the kick is still open.

## 5. Advice

1. Call `bass-engineer` with the report, the chain as read, what else plays, the user's words, and the producer's notes if there are any. Everything in the prompt, no file paths.
2. In a full mix, `rick-rubin-producer` speaks first, and the bass engineer's kick moves go to `brendan-obrien-engineer`, who fits them into the one mix plan.
3. Show the user one plan. Ask once for approval.

If an agent is unavailable, say so; do not replace it with your own taste.

## 6. Apply

- Levels, new tracks, Logic's own plug-ins: `logic-intern`. Plug-in settings: `mix/plugin_params.py`, as in logic-mix.
- Edits to audio are by hand: give bar, beat and amount. Timing with Flex or by moving the cut note, note level with region gain, noise by cutting the gap.
- Then the user listens with the whole mix playing, before and after, at matched level. If the user prefers "before", go back.

## 7. Notes

Follow `/Users/jburgess/.claude/skills/logic-mix/references/song-notes.md`; the bass engineer's notebook is `bass-engineer.md`.
