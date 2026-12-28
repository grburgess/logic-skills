---
name: song-read
description: The overall read of a song (beat grid, bars, sections, arc, onsets, strength curve) as one song.json and a short song.md, shared by the music-to-film and Logic skills instead of a copy of the analysis scripts in every project.
---

# song-read

One shared implementation of the music analysis that film projects used to copy. It gives an agent the overall
picture of a song: the beat grid and whether it can be trusted, where bar 1 and the sections fall, what each
section is (intro, build, peak, break, ...) with its numbers, and how the power moves over the song. It is not the
detailed analysis the Logic mixing agents do.

## Run

```
uv run --project skills/song-read song-read analyze <wav> [--stems DIR] [--bpm N] [--meter M] [--first-beat S] --out DIR
uv run --project skills/song-read song-read engine <wav> [--stems DIR] [--bpm N] [--first-beat S] [--sections FILE] --out DIR
uv run --project skills/song-read song-read eval [--songs a,b] [--out FILE]
uv run --project skills/song-read song-read correct <id> --field sections|tempo|downbeat --was X --now Y --by <skill> --note "<the user's words>" [--audio <wav>]
uv run --project skills/song-read song-read bank seed [--force]
uv run --project skills/song-read song-read word <word> --song <id> --section <index> --quote "..." [--audio <wav>]
uv run --project skills/song-read song-read vocab fit
```

- `analyze`: writes `DIR/song.json` and `DIR/song.md`. It never overwrites: a second read goes to `song-<n>.json`
  and `song-<n>.md`, with `song-<n>.diff.txt` naming the top-level fields that changed. Both are schema-checked
  (`references/song.schema.json`) before anything reaches disk.
  - `--stems DIR`: a demucs folder (vocals, drums, bass, other .wav). Onsets come from the drums stem; sections
    learn vocals and drums in/out.
  - `--bpm`: a known tempo (e.g. from the Logic project); the phase is still fitted and checked.
  - `--first-beat`: bar 1's downbeat in s, when known. Pass it once the user has answered a downbeat question.
- `engine`: writes the paper-to-film engine's `DIR/audio.json`, `spectrum.bin` and `wave.bin` (its analyze.py format,
  sections with `energy`), so a film project needs no copy of analyze.py. `bar0` = song-read's bar 1. `--sections`: a
  JSON list of `{name, start_bar, end_bar}` counted as the old SECTION_BARS (bar 0 = bar0, null = the song's start or
  end) or `{name, start_s}`; without it, song-read's sections named by role. Refuses if any of the three files exists.
  Byte-identical to two projects' own files with their grid held (2026-12-25).
- `eval`: scores the song bank (`~/.claude/song-read/bank`) against truth: tempo, first downbeat within 40 ms (modulo
  one bar) and bar 1 as a bar position ("bar number off by n bars"), whether a miss was flagged, section boundaries
  against an every-8-bars baseline. Only facts the user confirmed are scored. The ledger gives per song the truth
  boundaries, how many were scored, excluded (with the reason) and predicted. Held-out songs and songs with no
  confirmed fact are skipped, with the reason.
- `correct`: appends a fact the user gave to a song's `corrections.jsonl`; eval applies it on top of truth. Any song:
  a song not yet in the bank needs `--audio <wav>`, which adds it (`<bank>/<id>/`, a pointer to the audio with its
  sha256, and truth.json from song-read's own read, each fact marked "song-read <version> (unconfirmed)"); a
  correction confirms the fact it touches. `--was` is what song-read said, `--now` what the user says. Sections: the
  truth boundary nearest `--was` (within one bar) moves to `--now`, never leaving both; with none that near, `--now`
  is added and the output says so. `--was null` adds, `--now null` removes, `--was X --now X` confirms X as it is.
  Tempo: `--now` BPM. Downbeat: `--now` bar 1 in s. `--note` holds the user's words, `--by` the calling skill.
- `word`: records the user's word for one section of a song (`<bank>/<id>/words.jsonl`, with the section's numbers;
  `--audio` as for `correct`). `vocab fit` rebuilds `<bank>/vocabulary.json` (per feature min/max over the matched
  sections, widened 10 %); song.md reads it first. The repo's `references/vocabulary.json` is an empty template.
  song.md names a section with a word only when the word rests on 3 or more songs and the section is inside its
  pattern; otherwise plain role names and numbers.
- `bank seed`: builds the bank's truth.json files from the film projects' own files, listed in `<bank>/seed.json`
  (written once from `references/seed.template.json`; song names and paths stay in the bank, never in the repo).

## A page to look and listen

When the user wants to see the song, build the page from the read (the template is stored; write no HTML):

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/pages.py song-read \
  --song DIR/song.json --audio <the WAV song-read read> --out <new folder> [--title "<song>"]
```

`<new folder>/index.html` opens by double-click. It shows the sections, power, energy per band and each open
question in plain words; with a flagged grid the tempo reads "not confirmed" and bars, sections and hit counts read
as estimates. Silent stretches are shown as silence. Under the bands it shows stereo per second: colour is left/right
phase in three steps (hatched ember cancels in mono), height is width, a line shows which side is louder, and the
places that cancel are named in words with clickable times; a mono file says so. It never
overwrites a page. Needs ffmpeg.

Other pages (versions to compare, ideas to hear, notes to judge blind): `~/.claude/skills/logic-mix/references/pages.md`.

## What song.md says

A few lines, at most 350 words, every descriptive word with its number: the grid line (BPM, bar 1, grid check,
and the downbeat question when bar 1 is uncertain), one line per section (bars, times, role, loudness, low end,
brightness in dB against the song's median bar, onset density, vocal share, rising / falling / holding), the arc,
and the open questions. Read it first; open song.json for detail.

## What to read in song.json

- `unknowns`: each has a `question` for the user. Read these first.
- `grid.bpm`, `grid.bar1_s`, `grid.downbeats`: null when there is no steady beat or the tempo is unresolved.
- `grid.ambiguous`: half/double time undecided; the grid uses one of the two tempos.
- `grid.check.verdict`: "ok" or "suspect", tested against the raw kicks.
- `grid.downbeat_flagged`: bar 1 is uncertain (the bar phase barely beats the runner-up, or the tempo is
  ambiguous, or the grid check is suspect). An unknown names both candidate times.
- `grid.phrase_check`: bar 1 is the first phrase-starting downbeat, so the song's changes should fall on bars 1, 5,
  9, ... "flagged" when they fall on another bar line (a grid one whole bar off, which every check modulo one bar
  misses); an unknown asks "Does the first phrase start at bar 1 (…) or one bar later (…)?". Null when bar 1 was given.
- `bars`: one row per bar (bar 1 = the first phrase start; earlier bars are 0, -1, ...), or 2-second blocks
  without a grid. `strength`: per bar, crescendo, repetition, novelty and power, 0-1.
- `sections`: start/end in s and bars, `role`, `loudness_rel` (loudest = 1), `low_end` (low-band share),
  `brightness` (dB), `density`, `vocal`, `direction`, `repeats_section`. `arc`: power per bar and a summary.

## Flagged means ask

When `grid.downbeat_flagged` or `grid.ambiguous` is true, the check is suspect, or any unknown is listed, put
the question to the user and wait. Never pick one of the candidates yourself and never present a flagged value
as fact. With the answer, read again with `--bpm` / `--first-beat`, and record it with `correct`.

## Known limits (iteration 2.4, version 0.2.2)

- Mix-only kick detection (below 120 Hz) also picks up bass notes, so the grid check can say "suspect" on a
  good grid. With stems this does not happen.
- The downbeat margin catches a near-tie between bar phases; a confidently wrong phase on a sound grid would go
  unflagged. Roles are named by rules, not checked against truth.
- Bar 1 as a bar position (0.2.2 eval): off on 6 of 10 bank songs. The phrase check flags 2 of them and none of the
  right ones; the rest are a whole phrase (4 bars) off, or also off within the bar. A one-bar shift of every section
  stays inside eval's one-bar section window: only the bar number shows it.

How song-read improves (when to change a rule, the verifier, held-out songs, the changelog): `references/learning.md`.
