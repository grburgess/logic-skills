---
title: For developers
description: What controls Logic, the traps, how to add a skill, and the tests.
---
Logic has no public interface for this. The scripts use macOS Accessibility, the same door that screen readers use, and AppleScript for menus. A few jobs go through [logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp), pinned to version 3.22.1.

Read [`docs/controlling-logic.md`](https://github.com/grburgess/logic-skills/blob/main/docs/controlling-logic.md) before writing any Logic code. It lists what works, which script does it, and what was proven when.

## The repository

| Part | What it is |
|---|---|
| `skills/logic-mix` | Mixing, and the shared code that controls Logic |
| `skills/logic-master` | Mastering |
| `skills/logic-record` | Bass and synth takes |
| `skills/logic-drums` | Drum parts |
| `skills/logic-ask` | One question to one adviser |
| `skills/song-read` | Tempo, bars and sections. Has its own Python environment |
| `agents/`, `producers/` | The advisers and the intern, and the advisers' dossiers |
| `docs/` | The control map, the adviser guide, lessons learned |
| `site/` | This website |

## How a write works

<ol class="flow">
<li class="scr"><b>Check the project</b><code>copy-record.json</code> names the original and the copy. Only the copy may be open.</li>
<li class="scr"><b>Find the control</b>By name. Track numbers differ between tools, and names can repeat.</li>
<li class="scr"><b>Read</b>No readable value, no write.</li>
<li class="scr"><b>Write and read back</b></li>
<li class="scr"><b>Log</b>Before and after, for undo.</li>
</ol>

## Traps that cost time

- Menu items in File are out of date until the menu has been opened once.
- An open menu swallows every key and click.
- The bounce range follows the selected regions. Deselect all first.
- The Edit menu changes with the part of the window that has focus.
- Some plug-ins hold different values for left and right, and the window shows one side.
- A locked screen stops everything.

## Add a skill

1. Make a folder in `skills/` with `SKILL.md`, `scripts/`, `references/` and `tests/`.
2. Use the control code in `skills/logic-mix/scripts/`. Do not write it again.
3. Get folders from `folders.py`. Do not write a path by hand.
4. Give it a page on this website: a file in `site/src/content/docs/`, a line in the table above, an entry in `SKILLS` in `site/check_docs.py`, and a place in the sidebar in `site/astro.config.mjs`.
5. Run `install.sh` and `test.sh`. The tests fail until step 4 is done.
6. Try it on a throwaway copy, and call it "not proven live" until then.

## Add a listening example

Put the files in `site/public/listen/`, WAV or MP3, equally loud and equally long, and add one entry to `site/src/data/listen.json`. The player appears on the [Listen](/logic-skills/listen/) page. All sound together should stay under 8 MB, so MP3 is the better choice for a whole song. `site/make_clips.py` makes the examples that are there now.

## Tests

`./test.sh` runs all test files at the same time, without touching Logic. One of them fails if a path of somebody's home folder gets into a skill.
