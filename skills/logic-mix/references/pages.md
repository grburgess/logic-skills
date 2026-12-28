# Pages a session makes

One command from a JSON file and audio. The templates are stored: write no HTML and open no template.

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/pages.py blind-check --data <file>.json --out <new folder>
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/pages.py compare --data <file>.json --out <new folder>
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/pages.py ideas --data <file>.json --out <new folder>
open "<new folder>/index.html"
```

Audio paths are relative to the JSON file's folder, any format ffmpeg reads. The page carries its audio, opens by
double-click and is never overwritten. The user presses "Make my answer" and pastes the text into the chat.
`key.json` is written beside a blind page: do not show or name what is in it before the answer is in.

## blind-check: does this note stick out?

Short clips of one length, each with a line at the note meant (in the same place in all), in random order.

```
{"title": "Bass check", "audio": "bass.wav", "clips": [{"at": 12.41, "key": {"flagged": true}}, {"at": 30.02, "key": {"flagged": false}}]}
```

| Field | Holds |
|---|---|
| `title` | required; starts the answer text |
| `clips` | required; `at` is the note's time in seconds in the file; `key` is what you know about it (goes to `key.json` only) |
| `audio` | the long file; a clip may name its own `audio` |
| `before`, `after` | seconds around `at`, default 1.3 and 1.0; or per clip `from`, `to` (seconds in the file) |
| `question`, `intro` | heading and the line under it |
| `answers` | default `["sticks out", "fine", "cannot tell"]` |
| `shuffle` | `false` keeps your order |

Put in as many clips you judged fine as clips you flagged. All clips get one common gain, so level differences stay.

## compare: versions of the same music

Switch while it plays; the place stays.

```
{"title": "Bass tone", "blind": true, "bpm": 100, "bars": [53, 60], "loop": true,
 "views": ["in the song", "bass alone"], "questions": ["Most energy", "Keep", "Worst"],
 "versions": [{"name": "as now", "audio": {"in the song": "a-mix.wav", "bass alone": "a-bass.wav"}},
              {"name": "forward", "audio": {"in the song": "b-mix.wav", "bass alone": "b-bass.wav"}}]}
```

| Field | Holds |
|---|---|
| `title`, `versions` | required; a version is `{name, audio}`, `audio` one file or `{view: file}` |
| `blind` | `true`: names hidden, order shuffled, letters on the page, names in `key.json` |
| `match` | default `true`: within each view all versions are turned to the same loudness. `false` when the level is the question, or a list of the views to match, such as `["in the song"]` to keep real levels in "bass alone" |
| `bpm`, `beats_per_bar`, `bars` | files start at bar 1 and `bars` `[first, last]` is played; adds a bar counter. Without them whole files play |
| `jumps` | `{"Return": 53}`: buttons; bar numbers with `bpm`, else seconds |
| `views`, `loop`, `intro` | a second switch; loop; the line under the heading |
| `questions` | each gets a list of the versions and "no difference"; default `["Keep"]`; a text field is always there |

## ideas: writing ideas to hear

One card each: title, who, why, bars, play, "as now" against "idea", keep / no / later and a note.

```
{"title": "Ending ideas", "bpm": 100, "now": "sum-now.wav",
 "ideas": [{"title": "Guitars come back", "who": "Arranger", "why": "Does it release?", "bars": [79, 96], "audio": "sum-idea1.wav"}]}
```

| Field | Holds |
|---|---|
| `title`, `ideas` | required; an idea is `{title, audio, who?, why?, bars?, now?}` |
| `now` | the song as it is, for all ideas (an idea's own `now` wins; `null` or none: no switch) |
| `bpm`, `beats_per_bar` | with them, files start at bar 1 and the idea's `bars` are cut out; without, whole files play |
| `intro`, `answers` | the line under the heading; default `["keep", "no", "later"]` |

Levels are not matched here: what an idea takes away or adds has to be heard. Make "now" and "idea" from the same
material (both the sum of the exported stems, say) and say in `intro` what the files leave out.

## The other pages

| Page | Command | Where it is described |
|---|---|---|
| Song read | `pages.py song-read` | `song-read/SKILL.md` |
| Mix review | `build_review.py` | `logic-mix/references/review-page.md` |
| Drum preview | `preview.py` | `logic-drums/SKILL.md`, step 6 |
