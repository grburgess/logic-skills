# logic-skills

Claude Code skills for making music in Logic Pro, and the code that controls Logic for them.

| Part | What it does |
|---|---|
| `skills/logic-mix` | Balance, pan, EQ and compression on a copy of a song, then a stereo mix WAV |
| `skills/logic-master` | Master that WAV in a copy of my master session |
| `agents/`, `producers/` | Three advisers with sourced dossiers: Rick Rubin (producer), Brendan O'Brien (mix engineer), Trent Reznor (ideas) |
| `producers/notebooks/` | What came of each adviser's earlier advice, and my taste: written by the skills, only read by the advisers |
| `docs/controlling-logic.md` | **Start here before writing any new Logic code**: what works, which script does it, what does not |
| `docs/mindmap/` | Copies of the lessons kept in my mind map |

## Install

```
git clone https://github.com/grburgess/logic-skills.git ~/coding/projects/logic-skills
~/coding/projects/logic-skills/install.sh
~/coding/projects/logic-skills/test.sh
```

`install.sh` puts links in `~/.claude/`. This repo is the only copy: editing a skill in either place edits this one.

Needs macOS, Logic Pro, `uv`, `ffmpeg`, Python with numpy, scipy and pytest, and Accessibility permission for the
terminal. Tested on Logic 13.0.1 and macOS 27.2. Paths to my own folders and Python are written into the skills:
change them for another machine.

## Add a skill or improve one

See `CLAUDE.md`. In short: reuse the control code, test it, try it on a throwaway copy, write down what was learned.
