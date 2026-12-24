# Cleanup: the last step of logic-mix and logic-master

Do it after the notes and mind map are written and their checks passed.

`scripts/cleanup.py` (in logic-mix) lists what these skills made, and moves approved files to the Trash. It never
deletes. It only works on folders that hold a `copy-record.json`.

## Is the song finished?

`--finished` only on the user's word:

- **logic-mix:** ask "Is this mix final, or may it come back after mastering?" If it may come back, offer no mix files.
- **logic-master:** only after the master is approved and delivered. Then the same song's mix folders may be offered
  too, as a **separate** list with its own yes.

## Steps

1. List (changes nothing). `<list>.json` goes in your session scratchpad, with a new name each time:

```
/Users/jburgess/micromamba/bin/python3 /Users/jburgess/.claude/skills/logic-mix/scripts/cleanup.py "<working folder>" --delivered "<delivered WAV>" --final "<the picked final file>" --finished --save "<scratchpad>/<list>.json"
```

With no final file in the folder, use `--final-seconds S` (the delivered length in the handoff) instead of `--final`.
It refuses unless the delivered WAV is in `production/{personal,other}/{mix,master}`, readable, and that long.

2. Tell the user in plain words: what would go, what stays and why, the totals, the files "not recognised, your
   call", and the older Logic projects with their sizes (never moved; theirs to decide). Say which of the bounces
   on the list the handoff names as other versions.
3. Ask **once**. The picked final and the untouched starting bounce are kept by default. To hold a file back, list
   again with `--keep <file>`; to add a "your call" file the user named, `--also <file>`.
4. On yes, apply the list they saw:

```
/Users/jburgess/micromamba/bin/python3 /Users/jburgess/.claude/skills/logic-mix/scripts/cleanup.py --apply --list "<scratchpad>/<list>.json"
```

It refuses the whole run if any listed file changed. Report where the files are in the Trash, and that the space is
free only when the user empties it (theirs to do). Note in the handoff what was moved.

5. On no, or not yet: write "cleanup not done (user: ...)" in the handoff.

## A throwaway test master

Test projects live only in `~/logic-work/throwaway/` (`folders.py throwaway`, or the song "throwaway" in
logic-master). They have no delivered WAV. Check Logic has it closed, then list, tell the user the
folder and its size, ask once, and `--apply --list` as above:

```
/Users/jburgess/micromamba/bin/python3 /Users/jburgess/.claude/skills/logic-mix/scripts/cleanup.py --throwaway "/Users/jburgess/logic-work/throwaway/throwaway - NAME" --save "<scratchpad>/<list>.json"
```

The **whole folder goes, its test project too**, the one case where a `.logicx` is moved. It is refused unless
the folder is `throwaway - ...` in that place, its `copy-record.json` names that project inside it, and it holds no other
Logic project. Never rename a folder or edit a record to make it pass.

## Your own temporary files

Put temporary files in the session scratchpad or `~/logic-work`, never in the Logic folder or in `~/Documents` (iCloud). At the end remove
what **this session** made there, and nothing else. Never touch another session's scratchpad.
