---
name: logic-mix
description: Mix one Logic Pro song to a good static mix and bounce a stereo WAV. Use for "mix this song", "get the levels right", "balance the tracks", "fix the panning", "the vocal is buried", "the drums are too loud", or "bounce the mix for mastering". Not for mastering (loudness, limiting, EQ or compression on the finished stereo file or master session); that is logic-master.
---

# logic-mix

Takes one song to right levels, balance and pan, a clear lead, nothing fighting, and ends with one stereo WAV for a separate master session. Nothing is added to the stereo bus.

Before touching Logic, read `references/logic-steps.md` (live status, manual fallbacks).

`<mix folder>` is the full path of the mix folder (step 1). `measure.py`, `phase.py`, `low_end.py`, `sound_profile.py`, `build_review.py`, `compare.py`, `section_bands.py` and `check_delivery.py` need numpy and scipy: run them with `uv run --no-project --with numpy --with scipy python`. `logic_ax.py` and `plugin_params.py` run with `uv run`.

Reference, only when you need facts on a third-party plug-in: `references/plugins.md`. Do not load it otherwise.

## Rules

- Never edit the original project. All changes go to a copy.
- Never answer a save prompt, and never click "Don't Save". Stop and let the user answer it. On 2026-12-22 a session clicked "Don't Save" on an original project after checking only the copy.
- No change to the project without the user's approval. This includes the Stereo Out fader and temporary mutes.
- Always pass `enabled` to any MCP mute, solo or arm call. Omitted means true.
- Add nothing to the stereo bus. EQ or compression goes only on a track, as a named fix, with approval. Never remove existing bus processing silently, or bypass or remove it on an agent's word.
- Never edit an audio file in place: copies and Project Alternatives may share it. Export a new file and work on that.
- The review page and its audio stay on this Mac: never publish or upload them unless the user asks.

## Models

| Work | Model |
|---|---|
| Reading raw output, project reads, inventories, digests | haiku subagent |
| Running steps and scripts | sonnet (this session, or a sonnet subagent) |
| Mix judgement | only the agents in `references/agents.md`, each on its own model setting |

Opus never reads raw dumps or project files.

## 0. Preconditions

1. Ask: "Is another session using Logic right now?" If yes or unsure, stop.
2. List open projects:
   `osascript -e 'tell application "Logic Pro" to get {name, modified, path} of documents'`
3. If any has unsaved changes, or the state cannot be read, stop. The user saves it (not you), then start again. Exception: a just-opened copy may read `modified = true` untouched; go on if the user changed nothing.

## 1. Find the song and make the copy

1. Before searching the disk, look for the user's music catalogue, if they have one: `~/.claude/projects/*/memory/music-catalog.md`. Confirm the original's full path with the user.
2. Make the folders and the record; N is the next free number:
   `python3 ~/.claude/skills/logic-mix/scripts/folders.py mix --song "<song>" --version N --original "/full/path/<song>.logicx"`
   It prints where the copy goes, `~/Music/Logic/<song>/<song> - mix vN.logicx`, and the mix folder, `~/logic-work/<song>/mix vN/`, which holds `copy-record.json`. **`<mix folder>` below is always that one. Nothing but project copies and the notes file goes in the Logic folder.** The original stays where it is: the copies refer to its samples.
3. The user makes the copy with File > Save A Copy As at exactly that path. Never overwrite an earlier version. Below, `<song> mix vN` means the copy's actual name. Then show the user both full paths, labelled ORIGINAL and COPY, and have them confirm.
4. An existing copy is accepted only if its mix folder already has such a record, or the user states which file is the original and you write one. Do not infer it from names.
5. The original may still be open. The user closes it and opens the copy. Repeat step 0: only the copy is open.

`logic_ax.py` and `plugin_params.py` refuse to read or write unless the only open project is the recorded copy.

## 2. Capture the starting state

Save to `start-state.json` in the mix folder, for every track: fader, pan, mute, solo, plugins.

- Faders, pans, mutes (Mixer open):
  `uv run ~/.claude/skills/logic-mix/scripts/logic_ax.py --record "<mix folder>/copy-record.json" read`
- Cross-check faders and pans: `logic_project offline_read` on the copy (the saved file).
- Plugins: `logic_plugins get_inventory {"track": N, "reveal_mixer": true}`. Check `complete`; if false, retry with the Mixer visible, then ask the user. Match tracks by name: strip numbers may differ between tools, and names can repeat.
- Ask which tracks have volume or pan automation. Automation overrides fader and pan writes, so change the volume of those tracks with `automation.py` (step 7); pan automation goes to the user.
- The stereo bus: list its plugins. If it has any processing, report it and ask what to do with it.

Account for every track: found = measured + skipped, each skip with a reason. The mixer can hide tracks (collapsed stacks, hidden tracks), so compare its list with `offline_read` and ask about any difference.

## 3. Bounce and measure

File names, all in the mix folder: `round-0.wav` is the starting state; `round-1.wav`, `round-2.wav`, `round-3.wav` follow each apply.

1. Bounce `round-0.wav` (see "Bounce").
2. `uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/measure.py "<mix folder>/round-0.wav" --json > "<mix folder>/round-0.json"`
3. The user runs File > Export > All Tracks as Audio Files into `<mix folder>/stems/`, with **Include Volume/Pan Automation on**, **Normalize off** and **Bypass Effect Plug-ins OFF**, so track effects are in the stems. Bus and aux effects are not.
4. Measure the stems, at most 4 at once:

```
cd "<mix folder>/stems" && find . -name '*.wav' -print0 | xargs -0 -P 4 -I {} sh -c 'uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/measure.py "$1" --json > "$1.json"' _ {}
```

With those settings, stem levels include the faders but not bus inserts. A bus that has its own track is the exception: it exports as a stem that already includes its inserts and fader. Otherwise, say the levels are unknown.

5. Read the song, then check phase between the stems, every mix. First read the round-0 bounce with song-read, without the stems (it takes only a folder of four, named vocals, drums, bass and other), and with `--bpm` when the project's tempo is known:

```
uv run --project ~/.claude/skills/song-read song-read analyze "<mix folder>/round-0.wav" [--bpm N] --out "<mix folder>/song-read"
```

Show the user its sections and tempo (`song.md`) to confirm, and ask whatever it flags (ambiguous tempo, bar 1, unknowns); never guess it. The confirmed section times feed `--sections` below and in step 9. When the user changes a section boundary, the tempo or bar 1, record it: `uv run --project ~/.claude/skills/song-read song-read correct <song id> --field sections|tempo|downbeat --was <what song-read said> --now <what the user said> --by logic-mix --note "<user's words>" --audio <the WAV song-read read>` (`--audio` adds a song not yet in the bank).

Then check phase:

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/phase.py "<mix folder>/stems" --mix "<mix folder>/round-0.wav" --sections "<name>:<start_s>-<end_s>,<name>:<start_s>-<end_s>" --gain "<stem>=<dB>" --bus "<bus stem>=<stem>,<stem>" --out "<mix folder>/phase-0.json"
```

- `--sections` is in seconds, the confirmed sections from song-read. If the user has not confirmed them, infer them from the active spans and label them inferred.
- `--gain`: once for each stem that passes through a bus or stack fader, with that fader's dB. Never give a bus's own stem its own fader again. Leave it out if there is none.
- `--bus`: once for each exported stem that is the output of other stems (those pairs are not summed). Leave it out if there is none.
- It also writes `phase-0.md`, and never overwrites.

Then the lows at the kick hits, and the mix's own profile, every mix:

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/low_end.py --kick "<mix folder>/stems/<kick>.wav" --low "<mix folder>/stems/<bass>.wav" --layers "<mix folder>/stems/<kick>.wav,<mix folder>/stems/<kick sample>.wav" --mix "<mix folder>/round-0.wav" --out "<mix folder>/low-end-0.json"
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/sound_profile.py "<mix folder>/round-0.wav" --sections "<name>=<start_s>-<end_s>,<name>=<start_s>-<end_s>" --save "<mix folder>/profile-0.json"
```

- `--low`: once for each part with notes below about 120 Hz. `--layers`: once for each drum made of several tracks, the main one first; leave it out if there is none. Paths inside `--layers` cannot contain a comma.
- It needs the kick alone. If the kick exists only inside a drum stem, ask the user to export it alone; without it, write "not checked: no kick stem" and go on.
- With reference records, add `--against "<profile>.json"` for each to a second run without `--save`.
- What the verdicts mean, what to try and in which order: `references/full-mix.md`.
- Bass that lacks weight or energy: the Pultec trick, `references/pultec-bass.md` (measured on one bass, not yet judged by ear).

The phase check and the review page happen every song. Group bounces with bus effects happen only when needed (the full mix's mono result or the user's ear suggests a problem, or the user asks), and only with approval, since they need temporary solos: see "Group bounces" below.

## 4. Digest

A haiku subagent writes `digest.md` from the raw files, one line per track, at most 200 words plus 30 per track, capped at 1200.

- name and role
- fader, pan, mute, plugins
- active times, required (`activity.spans`, seconds from the start)
- stem LUFS and true peak, required
- its two strongest bands (the two highest `band_energy_db`)

Then: `song.md` from song-read (as text), full-mix measurements, track ledger, the stem export settings, and what is unknown.

From `low-end-0.md`, every verdict and the kick lift; from `profile-0.json`, balance and width by section and the warnings. From `phase-0.md`, even when nothing is flagged: the flagged pairs (or "none"), one line on the low-end pairs, and the mono fold-down by section.

Before calling any agent, `wc -w` it and check every track has each field or a stated reason. Being over the word limit is a note to the user, not a stop. If a required field is missing, redo it once; if still missing, report it. No raw file goes further.

Compare the strip and stem lists both ways; list every mismatch, muted strips included. If active times are still missing after the retry, plan anyway and mark every section-specific row "only if it plays here".

If measurements and mixer values come from different project versions, ask which is being mixed, then take a fresh bounce and capture of that one before calling any agent.

## 5. Ask, then get agent notes

Read `references/agents.md` and `references/full-mix.md` first.

Ask the song's feeling, what bothers the user now, any reference records (up to five, with the files if the user has them: `references/full-mix.md`, "Reference records"), whether someone other than the normal engineer should sit in (seats in `references/agents.md`), and, for the song's sections with start bars, tempo and meter, whether the song-read result the user confirmed in step 3 is right (ask cold only if song-read could not run); unanswered, these are "unknown". Ask anything that blocks the plan before the plan. If unanswered, go on: put the question at the top and mark the rows that depend on it.

Call `rick-rubin-producer`, then the engineer (`brendan-obrien-engineer`, or `alan-moulder-engineer` if the user swapped), every mix, and the ideas and sound design seats when that file says. The engineer always receives the phase results and says what, if anything, they change. If the user complains about a live bass or how it sits with the kick, follow steps 4 and 5 of `~/.claude/skills/logic-record/SKILL.md` (`bass-engineer`) before the engineer's plan, and put its moves into that one plan: no separate approval. Do the same with `synth-engineer` for a recorded hardware synth. If what bothers the user is the drum part itself, not its level, offer `logic-drums` before the mix: a new part changes the balance.

If the producer is unavailable, tell the user; do not substitute your own taste.

## 6. Plan and approval

Show ONE merged plan, laid out as in `references/agents.md`, then wait for approval.

| Track | Current | New | Reason | How to check by ear |
|---|---|---|---|---|

If a current value is unknown or from another version, write "read in Logic"; the old figure may follow, labelled. Read the value before applying a move; if it cannot be read, do not apply it. Compute a relative New from that reading. If the reading differs from the plan's Current, ask.

Rows can be:
- mutes, faders, pans, per-track fixes (name the problem each solves)
- **Listening test**: temporary mutes under one approval, each restored (rules in `references/agents.md`)

Mark hand work (region mutes, pan and send automation, pan mode, sends, auxes) "(by hand)", with track, times and values. Volume changes in one section, and the timing, length or loudness of a few MIDI notes, are done with `automation.py` and `notes.py` (step 7).

Start small. Change nothing that is not approved.

### Review page

Every mix, before asking for approval, build the listenable review page and give the user its path (`<mix folder>/review-0/index.html`, opens by double-click):

1. A sonnet step writes `<mix folder>/review-0.json` as in `references/review-page.md`, copying the agents' notes word for word. Every review includes the `path` key: the steps to try, in order, with their conditions and how they affect each other.
2. Run:

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/build_review.py "<mix folder>" --round 0 --phase "<mix folder>/phase-0.json"
```

3. Read its output: a preview marked LEFT OUT is not on the page as audio; tell the user which and why.

The build also writes `<song> - review-N.zip` beside the review folder. Making it is local and fine; sending or uploading it anywhere is the user's action only.

The page does not replace explicit approval in the chat. Pasted answers count only as what they actually say.

## 7. Apply

Order: mutes, faders, pans, approved fixes. Read back every write. On a mismatch retry once, then report it and ask. After each applied change add one line to `changes.md` in the mix folder: time, track, before, after.

Mute, fader and pan, matched by strip name (add `--track N` when names repeat):

```
uv run ~/.claude/skills/logic-mix/scripts/logic_ax.py --record "<mix folder>/copy-record.json" set --name "<strip>" --mute on
uv run ~/.claude/skills/logic-mix/scripts/logic_ax.py --record "<mix folder>/copy-record.json" set --name "<strip>" --fader-db -4.0
uv run ~/.claude/skills/logic-mix/scripts/logic_ax.py --record "<mix folder>/copy-record.json" set --name "<strip>" --pan -40
```

- `--mute off` unmutes. After a test, restore the state read before it.
- Pan range is -64 to 63. `read` shows `pan_mode`. On the first pan move, ask the user to confirm the direction and figure on screen.
- Stereo Out trim (step 8): the fader command with `--name "Stereo Out"`, or the user drags that fader down.

### EQ and compression fixes

`plugin_params.py` handles the plug-ins in its `PLUGINS` list: Logic's own, Warmy EP1A V2 and all Soundtoys. The user uses Soundtoys extensively: suggest and use them as freely as Logic's own. Read `references/soundtoys.md` first: which one for what, what is proven, and which switches need `--raw`. The plug-ins inside an EffectRack, and any plug-in not in the list, stay manual: the user saves a channel strip setting or screenshot, then sets the values. Never leave one out of the plan for that reason: name it, its current setting and the wanted change.

`inserts.py --record R list` shows the plug-ins on every strip; `inserts.py ... open --track N --name STRIP --slot K --plugin NAME` opens one. Set its view to Controls with `logic-master/scripts/live.py --record R controls-view --window STRIP`, or the user does. Save all current values first, then change one parameter at a time:

```
uv run ~/.claude/skills/logic-mix/scripts/plugin_params.py --record "<mix folder>/copy-record.json" --window "<track>" --plugin "Channel EQ" list > "<mix folder>/params-<track>-Channel EQ.json"
uv run ~/.claude/skills/logic-mix/scripts/plugin_params.py --record "<mix folder>/copy-record.json" --window "<track>" --plugin "Channel EQ" set --param "Low Cut Frequency" --value 50
```

Never overwrite a params file or `start-state.json`: give each capture a new name (`-2`, `-3`).

To undo, `set` each changed parameter with `--raw` from the saved file (`--value on|off` for a checkbox).

**Volume in one section, or on an automated track.** The Mixer window is open; the user keeps hands off. Select the track, press Control-Command-E, then:

```
uv run ~/.claude/skills/logic-mix/scripts/automation.py --record "<mix folder>/copy-record.json" ride --track "<track>" --from <bar> --to <bar> --db 3 --plan "<mix folder>/ride-1.json"
uv run ~/.claude/skills/logic-mix/scripts/automation.py --record "<mix folder>/copy-record.json" apply --plan "<mix folder>/ride-1.json" --log "<mix folder>/ride-1-log.json" --approved
```

Show the plan before `apply`. `undo --log ... --approved` puts it back, also after a run that stopped halfway. The track needs at least one volume point. If there is none: select the track, Mix > Show Automation, check that its lane says Volume, then Mix > Create Track Automation > Create 1 Automation Point for Visible Parameter. In the event list the menu beside + must say "Fader" (a new list says "Notes"). A run that stopped before writing still leaves its log: use a new log name. A part can be silenced in a section with `--db -80`.

**A few MIDI notes.** Select the region, then Window > Open Event List. `notes.py ... read --region NAME` lists the notes; write the plan as its help says, show it, then `apply`. In a looped region every repeat changes: convert loops to regions first if only one should.

**New, duplicate or renamed tracks, a track's output, Logic's own plug-ins** can also go to `logic-intern`: call it with the record, the track names and the approved rows; show the list it returns; after the user's yes call it again with the file name and code. So a second bass for harmonics is no hand work: the intern duplicates the track (without its regions, which the user copies over). Sends and new auxes stay by hand.

To insert a plug-in that is part of an approved fix: first run the `logic_ax.py ... read` command from step 2; if it refuses, stop. Then `logic_plugins get_inventory` with `"reveal_mixer": true`, then `logic_mixer insert_plugin {"track": N, "slot": S, "plugin_name": "Channel EQ", "confirmed": true}`, not `insert_verified`. The user removes it to undo.

## 8. Compare blind

1. Bounce `round-N.wav` and measure it into `round-N.json`. Trim Stereo Out only now, with the balance done and re-bounced. If true peak is above -1 dBTP, propose lowering it to about -3 dBTP (new = current - (peak + 3)), a level change only; get approval, bounce `round-Nb.wav`, measure it too, and use Nb in place of N from here on. Otherwise leave it alone. Do this before comparing, so the picked file is delivered.
2. Compare the user's current favourite (`round-0.wav` in round 1) with the new bounce:

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/compare.py "<mix folder>/round-0.wav" "<mix folder>/round-1.wav" --render-dir "<mix folder>/blind-1"
```

3. Give the user the two random file names. Ask them to turn the monitors up once for both, and not touch the level between them. Do not open `key/` or hint which is which until they pick.

To switch between the two while they play, or to hear more versions blind: `pages.py compare` with `"blind": true` (`title`, `versions: [{name, audio}]`; fields in `references/pages.md`). It reads the bounces, matches loudness and writes `key.json`.

Writing ideas the user should hear before choosing (arranger, consultant, sound designer): `pages.py ideas` (`title`, `now`, `ideas: [{title, who, why, bars, audio}]`, same file). Write no HTML for either.

The user's ear decides. If they prefer the old one, undo from `changes.md` and that round's `start-state.json`. At most 3 rounds (steps 5 to 8), then stop and ask how to go on. Before a new round, capture again, export stems to `stems-N/` (N = the round whose bounce they belong to), redo the phase check (`phase-N.json`), `low-end-N.json`, `profile-N.json` and the digest, and build `review-N` (`--round N`); never overwrite an earlier round's files.

## 9. Deliver

First compare the picked bounce's sections by band, with the section times in seconds:

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/section_bands.py "<mix folder>/round-N.wav" --sections "<name>=<start_s>-<end_s>,<name>=<start_s>-<end_s>" --ref <name>
```

Run `low_end.py` and `sound_profile.py` on the picked round too if they were not, and say in one line each what became of the six points of `references/full-mix.md`; a cancelling pair that was not mended goes in the handoff.

`section_bands.py` prints each band per section, the difference from `--ref`, and punch at 60-120 Hz. Show the differences that stand out and ask "Is this intended?". A difference is a fact, never a fail; if the answer is no, plan a fix (steps 6 to 8) before delivering. The section times are the confirmed song-read sections; without them, ask, or infer them and label them inferred.

Then copy the picked round's bounce (not the blind copy) to `<finished-mixes folder>/<song> mix vN.wav`. The finished-mixes folder is not `<mix folder>`: it is `~/Documents/production/personal/mix/`, or `~/Documents/production/other/mix/` for songs for other people; ask if unclear. Never overwrite a file there, and touch no other file in it. Round bounces, stems, working files and the handoff stay in `<mix folder>`. The WAV must be stereo, 32-bit float, at the project's sample rate, normalisation off, no dither, true peak at or below -1 dBTP, at least the range length, plus the tail. If the picked file is too hot, a Stereo Out trim goes through approval like any other; bounce again and tell the user only the level changed.

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/check_delivery.py "<finished-mixes folder>/<song> mix vN.wav" --expect-seconds S
```

S comes from the approved bounce range: (endBar - startBar) x beats per bar x 60 / tempo. If tempo or meter changes, the user reads the length from Logic. S is a minimum. Deliver the full bounce with audio tail, long silence included; finer trimming belongs to the master session, noted in the handoff. At final delivery always pass `--expect-seconds`. Read every `WARN`. A tail-cut warning (the last 50 ms) is a stop: do not deliver until the user has listened to the ending. The checker also passes 24-bit, so confirm in the measurement that the codec is `pcm_f32le` and the sample rate matches the project. If the delivery is not accepted, remove the copy you just made from the finished-mixes folder.

Write `<song> mix vN handoff.md` in `<mix folder>`:
- the delivered WAV's full path
- measurements
- what changed (from `changes.md`)
- what the producer said to leave alone
- known issues for mastering (including end silence to trim, any stereo bus processing and picked MASTERING ideas)

The user loads it into the master session. Remind them to save the copy.

## 10. Song notes, mind map and adviser notebooks

The user's standing rule (2026-12-23): every song ends with detailed notes in its Logic song folder and in the mind map. Do both, and the adviser notebooks, after delivery, following `references/song-notes.md`. The mix is not finished without them. If the user stops early, write them anyway and mark the mix unfinished.

## 11. Clean up

The last step, as in `references/cleanup.md`: list the leftovers with `scripts/cleanup.py`, tell the user in plain words, ask once, and move only what they approve to the Trash. No mix files are offered while the mix may come back from mastering. A no goes in the handoff. Keep temporary files in your session scratchpad and remove your own at the end.

## Group bounces (only when needed)

To hear or measure a group with its bus effects. Get approval for the named solos first. Both scripts worked live 2026-12-23 in scratch form; the copies in `scripts/` have not been run against Logic (`references/logic-steps.md`).

```
uv run ~/.claude/skills/logic-mix/scripts/group_solo.py "<mix folder>/copy-record.json" read "<mix folder>/mixer-read-before-groups.json"
uv run ~/.claude/skills/logic-mix/scripts/group_solo.py "<mix folder>/copy-record.json" solo on "<index>:<strip>" "<index>:<strip>"
osascript ~/.claude/skills/logic-mix/scripts/group_bounce.applescript "<song> mix vN" "<mix folder>/groups-0" <group>.wav <startBar> <endBar>
uv run ~/.claude/skills/logic-mix/scripts/group_solo.py "<mix folder>/copy-record.json" solo off "<index>:<strip>" "<index>:<strip>"
uv run ~/.claude/skills/logic-mix/scripts/group_solo.py "<mix folder>/copy-record.json" read "<mix folder>/mixer-read-after-groups.json"
```

Make `groups-0/` first. Restore the solos even if a bounce fails, and check that the before and after reads match. No script compares a group bounce with its dry stems; write what you measured into `phase-groups-0.md`.

## Bounce

Before each scripted bounce, ask the user to leave mouse and keyboard alone and not to move windows, wait for their OK, and say when it is finished: the script's keys go to whatever is in front.

`bounce.applescript` identifies the copy by name only. So before every bounce, run the `logic_ax.py ... read` command from step 2 with the record; if it refuses, stop. Then:

```
osascript ~/.claude/skills/logic-mix/scripts/bounce.applescript "<song> mix vN" "<mix folder>" round-N.wav <startBar> <endBar>
```

Before bouncing, agree the start and end bars of the whole song with the user; use the same range every round. Read Start and End in the dialog every time. The script cancels if they differ, or if normalisation is on or audio tail off. It does not set the file format: the user sets PCM, WAVE, 32-bit float and dithering off in the Bounce dialog once. Wait for the file to stop growing. If it stops, do not work around it; bounce manually and check Start, End, and the file name and folder in the Save dialog before confirming.
