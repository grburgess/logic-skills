# Working in this repo

## Before writing code
1. Read `docs/controlling-logic.md`. Reuse a script before writing a new one.
2. Search the mind map: `mindgap find "logic"`.

## Rules for code that touches Logic
- Work on a copy named in `copy-record.json`; never on the user's original or template.
- Check directly before every key or click: Logic is in front, and the right window, field and element are there.
- Read every write back. If a value cannot be read, do not change it.
- Never answer a save, replace, delete or purchase prompt.
- One session drives Logic at a time. Ask the user to leave mouse and keyboard alone, and say when it is over.
- New control code has not worked until it ran on a throwaway copy with the user's yes. Mark it "not proven live" until then, with the date once it is.

## Where files go (the user's rule, 2026-12-24)
- `~/Music/Logic` holds projects and their own audio only. Copies of a song's project and its one notes file go in
  `~/Music/Logic/<song>/`; the original stays where it is (copies refer to its samples).
- Everything temporary goes in `~/logic-work`: `<song>/mix vN`, `<song>/master vN`, `throwaway/`. Test bounces, stems,
  previews, measurements, records, test projects. It is outside iCloud; keep it so.
- `~/Documents/production/{personal,other}/{test,mix,master}` (iCloud) gets finished files only.
- Every skill uses `skills/logic-mix/scripts/folders.py` for these paths. Do not write a path by hand.

## The user's plug-ins
- The user works with Soundtoys all the time (Decapitator for saturation). Every skill treats them like Logic's own
  plug-ins, for advice and for control: `skills/logic-mix/references/soundtoys.md`. Never say "only Logic built-ins".
- Plug-ins inside an EffectRack are set by hand; still recommend them.

## Adding a skill
- New folder in `skills/` with `SKILL.md`, `scripts/`, `references/`, `tests/`; then run `install.sh` and `test.sh`.
- Shared control code stays in `skills/logic-mix/scripts/`; other skills import it from there, as logic-master does.

## Adding an adviser
- Follow `docs/make-an-adviser.md`: research, instructions, connecting it, then the same brief through old and new.

## How the skills improve
1. During a run, the session keeps `skill-notes.md` beside the song: what failed, what worked, what the user said.
2. Afterwards those notes become fixes here. Each scripted fix gets a test that fails without it.
3. Bigger changes run as a loop with a separate checker (`mindgap:loop-system`). Existing loops are in
   `~/coding/home_setup/self-learning-loop/logic-*`.
4. A lesson that helps other songs goes into the mind map as a learning node, with a copy in `docs/mindmap/`.
   The mind map is the original; refresh the copy when it changes.
5. After each song, the advisers' notebooks (`~/.claude/producers/notebooks/`, local only: never copy them
   into this public repo) get the user's decisions: `song-notes.md` part 3.
   A notebook is about the user, never about who the adviser is. After changing an adviser's instructions, run the
   same brief through the old and new version and compare.
6. Commit with what was learned. Push only when the user asks or has agreed to it.

One song is a hint, not a law: say how many songs a rule rests on.
