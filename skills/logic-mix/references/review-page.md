# The review page and its content file

`scripts/build_review.py` turns `review-N.json` and the audio into `review-N/index.html` with `audio/` beside it. Everything about one song lives in the JSON; the script and `assets/review_template.html` stay general. Colours, fonts and the record come from the shared theme in `assets/pages/`, put in at build time: change them there, not in the template. `--check` validates the JSON and stops.

## Content file

Times are `[from_bar, to_bar]`, where `to_bar` is where it stops: bars 65-92 is `[65, 93]`. Track names are stem file names without `.wav`. `md` fields take headings, bold, italics, nested lists and tables.

| Key | Holds |
|---|---|
| `song`, `subtitle`, `feeling`, `status`, `sections_note` | page heading; `feeling` in the user's words; `status` says what is and is not approved; say in `sections_note` whether sections are confirmed |
| `tempo`, `beats_per_bar`, `end_bar` | constant tempo and meter only; `end_bar` is the last bar |
| `sections` | `{id, name, bars, lufs?}`; give `lufs` as the digest has it, else it is measured |
| `output_gain_db` | the Stereo Out fader |
| `gains_db` | `{track: dB}` for bus and stack faders, as given to `phase.py --gain`; none for a bus's own stem, which already has its fader |
| `buses` | `{bus stem: [member stems]}`; members are not previewed |
| `labels` | `{track: plain name}` |
| `people` | `{name, role, notes: [note]}`; a note is `{title, md, plays: [{bars, label}], tracks}` |
| `plan` | `{id, track, current, new, reason, check, condition, plays, tracks, versions: [{who, text}]}`; `versions` shows what each agent said where it differs from the row |
| `plan_notes_md`, `ideas_md` | text under the plan; "Ideas to try" |
| `questions` | `{id, who, text, plays, tracks}` |
| `note` on a plan row or question | a measured fact to show beside it, such as a render that varies |
| `phase_notes` | the engineer's phase review, as notes |
| `phase_groups_md` | only after a group bounce check: what it found, "With bus effects" |
| `pair_audio` | only after a group bounce: `{a, b, file}`; the listening pair then plays that bounce (it already has the group and Stereo Out faders) |
| `charts` | `{type: "section_loudness", title, caption, highlight: [section ids]}` or `{type: "spectrum", title, caption, bars, tracks}` |
| `path` | optional; "Your path". Without it the section is left out. See below |
| note `id` | lets a path step link to that note |
| `previews` | `{id, label, bars or null, changes: [{track, gain_db} or {track, remove: true}]}` |

Rules:
- Give every note about a place a `plays` entry.
- Present each agent's notes in full, in their own words; do not add notes or reasons.
- The "these are AI agents" line, the glossary and the answer buttons are in the template.

## The path

`path` = `{stages: [{id, title, note}], steps: [...], relations: [...], pressure: [{bar, label}]}`.

A step is `{id, num, stage, title, short?, do, where, bars, plays, tracks, answers, decides, links, shares?, needs?, any_done?}`, listed in working order. `where` is `page`, `logic_you` or `logic_claude`. `bars` is a list of `[from, to]` blocks on the map; a play may name a `preview`. `answers` are `{value, label, change?}`; the value `unsure` never decides anything, and `change` marks an answer that leaves the mix changed. `shares` is a question id, so both show one answer. `links` are `{row | note | question, label}`.

- `needs`: `{step, is: [values], why}`, `{step, not: [values], why}` or `{step, settled: true}` (answered, or not needed). A failed `is` or `not` greys the step and shows `why`; a missing or unsure answer keeps it waiting.
- `any_done`: `{ids, why}`: not needed unless one of these steps ended with a `change` answer.
- `relations`: `{from, to, short, text, hard?, both?}`. `short` sits under the map row, `text` in the step card. Lines are drawn for the selected step only; a `hard` link also shows its `short` sentence on the map at all times, and soft links are dashed.

The check rejects unknown step, preview, row, note or question ids, circular conditions and times outside the song. Take steps and conditions from the plan and the agents' notes; report conflicts to the user instead of settling them.

## Sharing

Every build also writes `<mix folder>/<song> - review-N.zip` (one folder: `index.html`, `audio/`), replaced only when complete. The page's "Export to share" downloads it; the copy inside has no export button and keeps its own answers. Typed answers are never in the zip. The build writes no zip if the page text holds the home path or user name.

## Previews

An estimate, not a Logic bounce: the mix minus the changed part of one stem. The script includes one only if, on both channels, what is left of the part after removing it is at least 10 dB down (above what chance would show), its fitted level is within 2 dB of its faders and it lines up in time. Reverb sends, bus effects and effects that differ on each render usually fail; a preview may then give `source`, a group bounce of that one part with its effects and Stereo Out (relative to the mix folder), which is checked the same way against 0 dB. Loudness is never matched. `preview-checks.json` holds the numbers.
