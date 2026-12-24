# Song notes, mind map and adviser notebooks

The user's words, passed on by the mix session on 2026-12-23: "make sure you keep detailed notes for the mind map and to put along side the logic project for future reference and learning".

A sonnet subagent writes both from `changes.md`, `plan.md`, the digest, the measurements and the handoff. It reports only what those files or the user say. The orchestrator adds what the user said in chat.

## 1. The notes file

`<song> - mix notes.md`, in the song's Logic folder with its project copies (example: `~/Music/Logic/<song>/<song> - mix notes.md`), never loose in `~/Music/Logic`. One file per song, for mixes and masters. Before making one, look for it by song name (project names differ from titles, so try both):

`find ~/Music/Logic -maxdepth 2 -iname '*<song>*mix notes.md'`

If it exists, **append only**: a dated section, with this version's rows under its own "Versions" heading. Never write the whole file again. Save a copy first and check afterwards that all of the old text is still there:

```
B="<mix or master folder>/notes-before-$(date +%Y%m%d-%H%M%S).md"; cp "<notes file>" "$B"
# append
head -c "$(stat -f %z "$B")" "<notes file>" | cmp -s - "$B" && echo "old text kept" || echo "OLD TEXT CHANGED: put $B back and append again"
```

Run these in one shell command, or write the backup's full path in place of `$B`.

Headings:

- The song in the user's words: feeling, what they hear, what bothered them. Quote them.
- Sections: names, bars, times, tempo, meter.
- Versions: file, date, what it was for, the user's verdict.
- What changed, and why: track, before, after, reason, and who decided (user, or our proposal the user approved).
- Tried and dropped, with the reason.
- Leave alone.
- Before release: sample licences, open questions.
- What we learned: about this song, and about working in general.
- Limits: what was not checked, or judged on numbers only.

## 2. The mind map (mindgap)

1. Find the song's node: `mindgap_find` with the title and with the project name, because they often differ. Nodes are named `song-<slug>`. Read it before writing.
2. Update it with `mindgap_ingest`: current state at the top with the date, the history kept below, and the path of the notes file. An ingest replaces the whole body, so send the old text back with the new. Before the ingest, save the old body to `<mix or master folder>/node-before-<id>-<YYYYmmdd-HHMMSS>.md` (a new name each time, so a retry cannot overwrite the good copy). After it, `mindgap_get_node`, save the body to `node-after-<id>-<same time>.md`, and check that the old body is in it unchanged (the new state goes above it, so it is not at the start):

```
python3 -c 'import sys; old, new = (open(p).read().strip() for p in sys.argv[1:]); sys.exit(old not in new)' "<node-before file>" "<node-after file>" && echo "old text kept" || echo "OLD TEXT CHANGED: ingest again with the node-before text below the new state"
```
3. Each lesson that would help another song becomes a `learning` node linked to the song. What only matters to this song stays in its node.
4. Close finished todo nodes for the song; add one for each open item.
5. Read back what was saved, and tell the user what was written and where.

If mindgap is not available, write the notes file, say so, and list what still has to go into the map.

## 3. The advisers' notebooks

`~/.claude/producers/notebooks/` (on this computer only, not in the repo) holds one short notebook per adviser and `shared.md`, the user's taste. The advisers read them and cannot write them. You write them, after the notes file, for every adviser that was called on this song.

1. Add a section for the song: one line on what it is, then the table "You said / What the user did / Why, if known". One row per note or idea: used, changed, refused or withdrawn.
2. Record only what the user did or said. Never whether you think the advice was good, never a guess at the reason: leave "why" empty. Silence is not a yes: write "not answered".
3. Put a row only in the notebook of the adviser who gave the note. What another adviser suggested stays out.
4. "For next time": at most three sentences, tied to this song, never "always" or "never".
5. `shared.md` gets a line only for the user's own words or a way of deciding seen in this song. When a second song agrees or disagrees, say so there, and update the song count at the top.
6. Limits: 600 words per notebook, 250 for the shared page (`tests/test_notebooks.py` checks). Over the limit, shorten the oldest song to its two or three most useful rows. The full story stays in the song's notes file.
7. Tell the user in a line or two what was written. They can change or remove anything.
