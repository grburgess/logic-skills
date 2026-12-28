---
name: logic-master
description: Master the stereo WAV of a finished mix in the user's Logic Pro master session, with EQ, compression, saturation and limiting. Use for "master this", "EQ the master", "compress the master", "saturate the master", "how loud should this be", or "finish this song for release". Not for balancing tracks, levels or panning inside a song; that is logic-mix.
---

# logic-master

Masters the `logic-mix` WAV in a copy of the user's `master session` template, by their method.

Before touching Logic, read `references/logic-steps.md` (what is proven live, the scripts on 2026-12-24, how to drive it) and `references/master-template.md`.

Reference, only when you need facts on a third-party plug-in: `../logic-mix/references/plugins.md`. Do not load it otherwise.

## 0. Safety

The safety rules in `~/.claude/skills/logic-mix/SKILL.md` apply here: read its "Rules" and "Preconditions" first. The ones that matter most:

1. **Copy only.** Never open or edit the master template or an original project. Only the user, or a session they ask, changes the template.
2. **Never click "Don't Save"**, and never answer a save or replace prompt. The user answers it.
3. **Stop on unsaved projects**, or if their state cannot be read (one exception, a just-opened copy: see Preconditions).
4. **Approval before any change** to the project. The user approves; you then do the clicks.
5. **A value that cannot be read is not changed.** Read back every write.
6. Never overwrite a file. Never move or change the mix WAV.

Ask whether another session is using Logic. If yes or unsure, nothing touches or queries Logic. `mkdir -p` the master folder (unused N) and do intake, measuring, digest and producer notes there, the chain marked unreadable ("Logic in use"). Copy the template later (step 2), same N.

**Copy check, before every Logic read or write** (every `logic_plugins`, `logic_mixer` or other project call). With the Mixer open:

```
uv run ~/.claude/skills/logic-mix/scripts/logic_ax.py --record "<master folder>/copy-record.json" read
```

It refuses unless the only open project is the recorded copy. **If it refuses, stop**: no read, no write. `scripts/live.py` and `plugin_params.py` run the same check themselves. **No writing while any other project is open, an untitled one too.**

**Hands off.** Before each block of clicking or typing (import, click, bounce, controls view), tell the user to leave mouse and keyboard alone and not to move windows, and **wait for their OK**. Say when it is finished. Keys and clicks go to whatever is in front: the scripts recheck before each one, but a few milliseconds remain in which a touch could still redirect it.

**After any script error**, read the state again before anything else (`references/logic-steps.md`).

## Models

| Work | Model |
|---|---|
| Reading files and raw output, inventories, digests | haiku subagent |
| Running steps and scripts | sonnet (this session, or a sonnet subagent) |
| Master judgement | opus, only through the `mastering-engineer` agent (leads) and `rick-rubin-producer` (feel) |

Opus never reads raw dumps or project files. `brendan-obrien-engineer` is a mixing agent: do not call it here.

## Folders and commands

The project is `~/Music/Logic/<song>/<song> - master vN.logicx`. The master folder is `~/logic-work/<song>/master vN/`: everything else goes there, never in the Logic folder. `make_master_copy.py` makes both. A test uses the song "throwaway": project and files go to `~/logic-work/throwaway/throwaway - master vN/`.

| File | Where (inside the master folder) |
|---|---|
| `copy-record.json` | top |
| `mix.json`, `digest.md`, `advice.md`, `plan.md`, `changes.md`, `<song> master vN handoff.md` | top |
| Comparison bounces and their measurements | `bounces/` |
| Blind copies and `key/` | `blind-<what>/` |
| Final files | `final/` |

Run audio scripts with `uv run --no-project --with numpy --with scipy python`, written `PY` below. `scripts/` means `~/.claude/skills/logic-master/scripts/`; `mix/` means `~/.claude/skills/logic-mix/scripts/`. `LIVE` means `uv run scripts/live.py --record "<master folder>/copy-record.json"`.

## 1. Intake, on every mix

1. Read the newest `* handoff.md` naming this WAV, in any `~/logic-work/<song>/mix v*/` folder.
2. Ask **"What bothers you about this mix?"** before anything is copied. The answer can send the mix back.
3. `PY scripts/check_intake.py <mix.wav> --expect-seconds S`. S, a minimum, is the mix's approved bounce length, from the handoff; omit if unknown. Tell the user every `FAIL` and `WARN`.
4. Compare the sections by band (`references/intake.md`; with no sections in the handoff, song-read supplies them there): show the table and ask "Is this intended?". It is never a fail on its own.

**Every time, even on `PASS`:** read the handoff's stereo bus note; if it does not say, ask "Is anything on Stereo Out, limiting or compressing?" With no handoff, also ask what changed, what to leave alone and known issues.

If the fault is in the mix, send it back as in `references/intake.md`. A clipped mix has two choices there (re-bounce, recommended, or go on knowingly); the user decides. **Do not repair a mix on the master.** A heavy low end alone is reported: handle it at stage 1. A version the user chose in a blind test is not reopened for it.

## 2. Copy the template and load the mix

Never open the template:
`~/Music/Audio Music Apps/Project Templates/master session.logicx`

1. List open projects (logic-mix "Preconditions"). No project named `master session` or `<song> - master vN` may be open.
2. `PY scripts/make_master_copy.py <mix.wav> --song "<song>" --version N`. It copies the template on disk into the song's Logic folder and writes `copy-record.json` in the master folder; if it refuses an existing target, use the next N.
3. `open -a "Logic Pro" "<the copy>"`. **Check the project sample rate (File > Project Settings > Audio) equals the mix's; stop if not.**
4. Import the WAV onto MASTERED, and onto RAW (the original, for comparison), at bar 1 (`references/logic-steps.md`). Read the region's end bar in the ruler and agree the bounce range with the user.
5. Run the copy check. Mute RAW, AUTO MASTER, COMP 1 and COMP 2 (approve once).

## 3. Read the chain

Run the copy check, then `logic_plugins get_inventory {"track": N, "reveal_mixer": true}`. Match by strip name, never an assumed number. Check `complete`; if it fails or looks partial, the user lists the inserts. Stereo Out cannot be read this way (`references/logic-steps.md`).

List each plugin on MASTERED and Stereo Out as **read** or **unreadable, with the reason**. Never assume a plugin is there, from the template file, memory or habit.

**The two limiters' slots are both named AdLimit**, so `--expect "AdLimit/open"` does not say which opened. After opening one, confirm which with `plugin_params.py` (`list`, then `--expect` on every `set`) before any write (`references/logic-steps.md`).

**Read both sides, left and right, of every plug-in that has them** (limiter 2 is one), and again after loading any preset: the window shows one side only.

## 4. Measure, digest, producer and engineer

1. `PY mix/measure.py <mix.wav> --json > "<master folder>/mix.json"`
2. A haiku subagent writes `digest.md`, at most 400 words: measurements, `song.md` from song-read (when it was run), section table, chain ledger, known issues, "leave alone", unknowns.
3. Ask only what is not yet answered: what should the song feel like, is there a reference track?
4. **Producer first.** Call `rick-rubin-producer`: "master mode, a mastering engineer takes part", with the digest and the user's words. It returns numbered notes on feel.
5. **Then the engineer.** Call `mastering-engineer` with the same, the full measurements, the chain as read and the producer's notes. If it says "Back to the mix", follow `references/intake.md`.
6. **Its questions go to the producer, the answers go back to the engineer**, which writes the whole plan again. Only that last plan goes to the user. Every master, even if the answer changes nothing. One round; what stays open, ask the user.

Everything goes in the prompt, never file paths. You carry the notes unchanged and add no taste of your own. If an agent is unavailable, say so. Save all of it in `advice.md`. The producer advises on feel only; the user picks the loudness blind.

## 5. Plan and approval

The target is **-12 LUFS integrated** unless the user says otherwise. Offer -14 too, compared blind (our choice, after one song). Ceiling: the default in the template file, else propose -1 dBTP (`references/delivery.md`). Run:

`PY scripts/loudness_plan.py <mix.wav> --target -12 --ceiling -1 --trim` (and again with `--target -14`)

It prints limiter reduction and the **input trim** (`references/gain-staging.md`). The estimate is optimistic: **re-measure after limiting**.

Save `plan.md`, built from the engineer's table, with the trim, the listening-level fader setting and this table. Ask once for approval of it all, with: which Pultec, the ceiling if not yet recorded, the two loudness versions, and any fade.

| Stage | Purpose | Saved start values | Changes to try | Expected gain reduction | Listen for |
|---|---|---|---|---|---|

Anything not listed there needs new approval.

After it: set the trim as the MASTERED region's Gain, leave all five plug-ins off and bounce `bounces/stage0.wav`. Its LUFS must be mix LUFS + trim (within 0.2), or stop.

## 6. The stages

Follow `references/stages.md`: 1 Linear Phase EQ, 2 ONE Pultec, 3 Compressor (evenness or tone), 4 and 5 Adaptive Limiters, then an optional Decapitator colour stage. The user's other Soundtoys may be suggested too; control them as in `~/.claude/skills/logic-mix/references/soundtoys.md`. **Skipping a stage is a valid result.** Keep a stage only if it is clearly better, on a blind comparison.

**Before stage 1 and after every stage, check left against right and side/mid** (`references/stages.md`). A flag means: look at both sides of that plug-in before going on.

### Before every bounce

- **Only MASTERED may be audible**: RAW, AUTO MASTER, COMP 1 and COMP 2 silent (tracks add up).
- A stereo file on a track saved as Mono must show **Stereo**; look.
- **MASTERED and Stereo Out faders read 0.0**. Stereo Out's Mastering plug-in bypassed. Save the copy.
- Same range every time, agreed with the user: no silence at the ends, natural decay kept.
- **32-bit float, no dither**, Normalize off, session rate; before the limiters nothing leaves the chain in a fixed-point format.

```
LIVE bounce "<master folder>/bounces/<name>.wav" <startBar> <endBar> --mix <mix.wav> --seconds S
```

S is the agreed range in seconds: (endBar - startBar) x beats per bar x 60 / tempo. It checks mutes, solos, faders and that the range reaches the mix's last sound; afterwards format, sample rate, channels, length and silence. `--export` also needs `--approved <picked bounce>` and refuses one over 0 dBFS. It never overwrites. Hidden tracks are not in the Mixer: check there are none. Run it in the background.

### Comparing blind

Commands: `references/bounces.md`. Show the user only the two names. **Hold back the difference table** (the `.txt` file) and `key/` until the pick.

## 7. Quieter version

Follow `references/bounces.md`. No version wins by its LUFS.

## 8. Fade

Any fade approved with the plan is the user's to draw.

## 9. Final files and check

Export and check as in `references/delivery.md`; always measure the final file's true peak.

Then compare two bounces from the **same master session**, never the mix file (`references/bounces.md`): `final-on` (chain as exported) against `final-bypassed` (every MASTERED insert bypassed; then restore exactly the kept stages and confirm against `changes.md`).

Before the user decides, give the final file's measurements to `mastering-engineer` for its technical check, and its questions, with what the user has said so far, to `rick-rubin-producer`. Show the user both, short.

If the user prefers bypassed, say so and return to step 6.

## 10. Deliver and hand off

After the user approves, deliver with `scripts/deliver_master.py` (`references/delivery.md`). Write `<song> master vN handoff.md`: trim, ceiling, stages kept and skipped, settings, LUFS, true peak, width changes, delivered path, what was not verified.

## 11. Song notes, mind map and adviser notebooks

The user's standing rule: do this last, following `~/.claude/skills/logic-mix/references/song-notes.md`. Append a dated "Master vN" section to the song's one notes file. The master is not finished without it; if the user stops early, write it anyway and mark it unfinished.

## 12. Clean up

The last step, as in `~/.claude/skills/logic-mix/references/cleanup.md`: list the leftovers, tell the user in plain words, ask once, and move only what they approve to the Trash. Only after the master is approved; the song's mix folders are a separate list. A no goes in the handoff. A test run of the song "throwaway" has no delivered WAV: use the throwaway list there. Keep temporary files in your session scratchpad and remove your own at the end.
