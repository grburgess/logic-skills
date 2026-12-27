# The advisers

Read this before calling any of them. The safety rules in `SKILL.md` apply to everything here.

## Roles

- `rick-rubin-producer`: what the song needs and what can go; every mix.
- `brendan-obrien-engineer`: exact moves from those notes, and the conflicts in them.
- `trent-reznor-consultant`: optional ideas on feeling, sound design and arrangement.

### Seats, and who can sit in them

| Seat | Normally | Swap in | Swap when |
|---|---|---|---|
| Producer | `rick-rubin-producer` | - | |
| Engineer | `brendan-obrien-engineer` | `alan-moulder-engineer` | Dense synths, guitars and machines; drums lost in a wall; weight and depth |
| Ideas | `trent-reznor-consultant` | `atticus-ross-arranger` | The material is good but the song is static, too long, or full too early |
| Sound design | nobody | `keith-hillebrandt-sound-designer` | The song feels empty, plain or generic, or a gap needs a sound |

- The user chooses, by name or by saying what they want ("use Moulder"). Otherwise the normal one sits there. If the song fits a "swap when", offer it in one line in step 5, once.
- One engineer writes the plan. If the user wants both, the second gets the same brief without the first one's answer; then follow "Merging into one plan": one table, and each real disagreement is a choice to compare by ear. Never two plans.
- All of them can also be asked something outside a mix. That is the skill `logic-ask`.
- They read only their own notebook. Never tell one what another's notebook says.

Each runs on its own model setting. A haiku subagent does file reading and digests; sonnet does script work.

## Order

1. Digest and measurements.
2. Producer.
3. Engineer.
4. One merged plan, shown to the user for approval.

If the feeling is not landing, call the consultant after the producer, before the plan.

## When to call the engineer

Every mix. It always receives the phase results, even when nothing is flagged, and says what, if anything, they change.

## When to call the consultant

Only if the user asks for ideas, says the feeling is not landing, or accepts a one-line offer made with the plan. Pass it the producer's notes, so it does not repeat them.

## What to pass

Pass it as text in the prompt, never as file paths. The agents cannot hear and have no access to the session.

All of them get:
- digest
- measurements, with per-track LUFS and true peak
- current fader, pan and mute values
- which faders are automated
- active times per part
- pan mode (`pan_mode` from `read`)
- sends ("unknown" unless the user lists them)
- sections with start bars, tempo and meter
- `song.md` from song-read, as text (not a path), for the producer and the consultant too
- the user's words
- the reference profiles for this song, if any (`full-mix.md`), as text, with the user's words about each record

The engineer, the consultant, the arranger and the sound designer also get the producer's notes.

The engineer also gets the phase results: the flagged pairs, the low-end pairs, the mono fold-down by section and what was not covered (`phase-N.md`, as text), `low-end-N.md`, and the output of `sound_profile.py`. Ask for the six lines of `full-mix.md`, "What the plan must say"; `brendan-obrien-engineer` does not know them by itself.

If the song was mixed or mastered before, also pass what was decided, from its notes file: the lead, the approved changes still in this version, what was tried and dropped, and "leave alone". Each adviser's notebook holds only its own past advice, so it cannot know the rest.

Mark anything you do not have as "unknown".

Tell the producer "mix mode".

## Merging into one plan

Check each note against the active spans before it goes in the plan. Drop, or mark as doubtful, a note about a part that is not playing then, or a clash between tracks whose spans do not overlap.

You, the orchestrator, merge:
- Drop any Stereo Out trim row; step 8 of `SKILL.md` handles it.
- An engineer row replaces the producer row it refines.
- A compressor on a drum bus or aux counts as a track fix: name the problem (tone alone is not enough), by hand, approved, never the stereo bus.
- A note the engineer marks "apply as written" is copied in.
- A disagreement is shown as a choice for the user, settled by a comparison or a measurement, which you state.
- No producer note disappears. A note that a mix move cannot solve, or one you dropped or marked doubtful, is listed with the reason.

If the producer and the engineer rely on a fact neither can know (for example which part is the lead), ask the user before the plan. If unanswered, put the question at the top and mark the rows that depend on it.

Every row still needs the user's approval, including "apply as written" ones.

## Plan layout

In this order:
1. Open questions, with the producer's "Can't tell from here".
2. The table.
3. Choices where the agents disagree.
4. The six lines of `full-mix.md`: cancelling, bottom, hit, full, wide and mono, depth. "fine", the row number, or why it could not be checked.
5. "Not a mix move" and dropped notes, with reasons; "Leave alone"; "Stop when".
6. "Ideas to try", if any, with the consultant's picture and question.
7. One-line offer of a seat not yet called, if the song fits it.

Aim for 700 words, not counting "Ideas to try". Cut wording, never a producer note or an approval item.

## Listening tests

Mutes may be tried together, all restored at once, or one at a time under the one approval, each restored before the next. A section-only mute is `automation.py ride --db -80`, or the user mutes the region. Drop a test on a part that is silent in that section.

## Ideas from the consultant, the arranger and the sound designer

Show unpicked ideas under a separate heading, "Ideas to try", never inside the mix plan.

A picked MIX idea goes back to the engineer (call it even if skipped earlier) as a note and into the plan table, for approval. Any other picked idea, except NEW RECORDING and MASTERING:
1. Is done in its own copy or Project Alternative, before the mix is finalised. Never in the original, and only with the user's approval. The user creates the copy or Alternative. A new copy is named `<song> mix vN` (`bounce.applescript` refuses other names) and gets its own `copy-record.json`, with the user's original song as "original", confirmed as in step 1 of `SKILL.md`. Copies and Alternatives may share audio files: never edit an audio file in place; export a new file and work on that. Nothing goes on the stereo bus.
2. Changes the song, so capture the starting state, export stems, write the digest, bounce and measure again. Use new file and folder names; never overwrite. The new bounce is the baseline for later comparisons.

`bounce.applescript` with a Project Alternative is untested. If it stops, bounce manually as `SKILL.md` describes.

NEW RECORDING ideas are done by the user. MASTERING ideas go into the handoff for logic-master, not into the mix.

## Failure

If the engineer or consultant is missing or fails, go on with the producer alone and say so. If the producer is missing or fails, tell the user; do not substitute your own taste.
