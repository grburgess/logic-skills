---
name: logic-ask
description: Ask one music adviser one question, without starting a mix. Use for "ask Hillebrandt", "what would Moulder do", "ask Rubin about this song", "get a second opinion", "I need a sound for the second verse", "this song goes nowhere", "who should I ask", or any single question about a song's sound, arrangement or feeling. Changes nothing in Logic. Not for mixing a whole song (logic-mix), mastering (logic-master), a new drum part (logic-drums) or a recording to check (logic-record).
---

# logic-ask

One question, one adviser, an answer in a few minutes. Nothing in Logic is touched.

Status 2026-12-27: tried on test material only, no real song yet.

Reference, only when you need facts on a third-party plug-in: `../logic-mix/references/plugins.md`. Do not load it otherwise.

## 1. Who

If the user names someone, that one. Otherwise pick by the question, say who and why in one line, and go on.

| The question is about | Agent |
|---|---|
| What the song needs, what can go, is it finished | `rick-rubin-producer` |
| Levels, space, a part that is buried | `brendan-obrien-engineer` |
| The same in a dense wall of synths and guitars; drums that do not cut through | `alan-moulder-engineer` |
| A feeling that is not landing; odd experiments | `trent-reznor-consultant` |
| Good material that stands still, is too long or too full | `atticus-ross-arranger` |
| Empty, plain, generic; a texture, a transition | `keith-hillebrandt-sound-designer` |
| Bass guitar / a hardware synth, one drum idea in words, a finished stereo file | `bass-engineer` / `synth-engineer`, `drum-designer`, `mastering-engineer` |

One adviser is the normal case. Two only if the user asks: same brief to both, neither sees the other's answer, and where they differ the user gets one comparison to settle it by ear (if both can be heard from files: `pages.py compare` or `pages.py ideas`, `~/.claude/skills/logic-mix/references/pages.md`; write no HTML). Never more than two.

## 2. Facts, from what there is

Never ask for more than the question needs. In this order:

1. **The user's words**, exactly. If the question has no place in the song and needs one ("the second verse"), ask for the bars. Ask at most two questions, in one message.
2. **What was written before**: `~/Music/Logic/<song>/<song> - mix notes.md` and the newest `digest.md` in `~/logic-work/<song>/`. If that is from an older version of the song, say so in the brief.
3. **A bounce**, if the user has one; about half a minute. Make a new ask folder first, `~/logic-work/<song>/ask N/` with the next free N; `<song>` is the bounce's file name if the user gave none. `PY` is `uv run --no-project --with numpy --with scipy python`, `mix/` is `~/.claude/skills/logic-mix/scripts/`.

```
mkdir -p "<ask folder>"
uv run --project ~/.claude/skills/song-read song-read analyze "<bounce>.wav" [--bpm N] --out "<ask folder>/song-read"
PY mix/measure.py "<bounce>.wav" --json > "<ask folder>/measure.json"
PY mix/sound_profile.py "<bounce>.wav" --sections "<name>=<start_s>-<end_s>,..." --save "<ask folder>/profile.json"
```

   The sections come from song-read; without them, leave `--sections` out. If song-read doubts the grid or bar 1, give times with the bars and pass the doubt on; ask for the tempo only if the answer depends on bars.
   A bounce does not show whether two parts cancel. If the complaint is a weak bass, a weak kick or a part that vanishes, ask for the stems (point 4).

4. **Exported stems or single tracks**, only when the question is about parts against each other: `mix/phase.py`, and `mix/low_end.py` for kick and bass, as in step 3 of `~/.claude/skills/logic-mix/SKILL.md`.

No file at all is fine for an idea or a feeling. Then the brief says "nothing measured", and the answer may hold no figure about this song.

## 3. The brief

Text in the prompt, never file paths:

```
A single question, not a mix. Answer only this, in at most 300 words (this replaces your usual limit). Your usual table or layout only if it helps.
Question (the user's words): "..."
The song: feeling, tempo, metre, key, sections with bars.
Parts: name, what it is, where it plays, plug-ins if known.
Measured: ... or "nothing measured".
Unknown: ... (always list this; "who has the lead" and "which part is meant" are the usual ones)
```

Leave out what does not bear on the question. Never fill a gap with a guess: a wrong fact comes back as confident advice.

## 4. The answer

1. Check every track, bar and number in it against the brief. Leave out what does not fit, and say so.
2. Give the user: the answer in plain words, the first thing to try, what to listen for, and what the adviser could not know. Say which adviser it is and that it cannot hear. If the agent fails, say so; do not answer in its place.
3. Offer the next step in one line, only if there is one: moves on tracks go to `logic-mix`, simple jobs ("make the track", "set the bass to -8") to `logic-intern`, on a recorded copy and after the user's yes.

A follow-up question goes to the same agent with SendMessage, so that it still knows the song.

## 5. Notebook

Only when the user says what they did with the advice: one row in that adviser's notebook, as in part 3 of `~/.claude/skills/logic-mix/references/song-notes.md`. An unanswered idea is not written down.
