---
title: Install
description: What you need, the commands, and what to expect on a Mac that is not mine.
---
:::caution[So far, one Mac]
This has been used by one person on one Mac, with Logic Pro 13.0.1 and macOS 27.2. On 26 December 2026 the install script was also run into an empty folder there, but not on a clean Mac. Nobody has reported a second Mac yet. Start with a project you can afford to lose.
:::

## What you need

| | Why |
|---|---|
| A Mac with Logic Pro | Everything happens there. The scripts expect Logic in English |
| [Claude Code](https://code.claude.com/docs) with a paid plan or API access | The program you talk to |
| [Homebrew](https://brew.sh) on Apple silicon | Some scripts look for its programs in `/opt/homebrew` |
| `uv` and `ffmpeg` | `uv` runs the scripts and fetches the Python they need. `ffmpeg` measures audio |
| [logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp) 3.22.1 | A separate, free program by someone else. It lets Claude read plug-in lists and add tracks and plug-ins |
| Accessibility permission for your terminal app | macOS lets no program click in Logic without it. The steps are below |

For mastering you also need **a master session of your own**. Mine is not included. The [master chapter](/logic-skills/master/#your-own-master-session) says what it must contain.

## The commands

Open the Terminal and paste these one block at a time.

```
brew install uv ffmpeg
brew install monglong0214/logic-pro-mcp/logic-pro-mcp
```

Homebrew installs the newest logic-pro-mcp. The intern works only with 3.22.1 and stops, changing nothing, with any other version. See which you have with `brew list --versions logic-pro-mcp`.

```
git clone https://github.com/grburgess/logic-skills.git ~/coding/projects/logic-skills
~/coding/projects/logic-skills/install.sh
```

`install.sh` puts links to the skills and advisers in `~/.claude`, where Claude Code looks for them. It never replaces a file that is already there: it names it and stops. You can run it again at any time.

Make the folders for your work, and tell Claude Code about the Logic server:

```
mkdir -p ~/logic-work ~/Music/Logic ~/Documents/production/personal/{mix,master}
claude mcp add --scope user logic-pro \
  -e LOGIC_PRO_MCP_SHARE_DIR=/opt/homebrew/opt/logic-pro-mcp/share/logic-pro-mcp \
  -- /opt/homebrew/opt/logic-pro-mcp/bin/LogicProMCP
```

Then give your terminal app permission to control Logic: **System Settings > Privacy & Security > Accessibility**, and switch on Terminal, iTerm or whichever you use. macOS may ask about Automation the first time. Say yes.

## Check it

```
~/coding/projects/logic-skills/test.sh
```

This runs every test. It takes a minute or two, longer the first time, and does not touch Logic. A line that starts with `FAILED` is a problem.

## Start

```
cd ~/logic-work
claude
```

Then type what you want, in your own words: "mix this song", "master this", "write drums for this song".

## Where your files go

| Folder | What is in it |
|---|---|
| `~/Music/Logic/<song>/` | Copies of the project and one notes file |
| `~/logic-work/<song>/` | Everything temporary: test bounces, stems, measurements, review pages |
| `~/Documents/production/` | Finished mixes and masters only |

Your original project stays where it is. Keep these folders if you can. The first two are set in `skills/logic-mix/scripts/folders.py`, but the skills' instructions name them too, so you would have to change both. The folder for finished files is named in three places: `skills/logic-mix/SKILL.md`, `skills/logic-mix/scripts/cleanup.py` and `skills/logic-master/scripts/deliver_master.py`.

## What was made for me

- **The master chain** follows my own template: names of tracks, order of plug-ins, saved presets.
- **Drum ideas** are played with Logic's own drum kits. Download them in Logic's Sound Library first.
- **Bass recording** expects the bass on Input 2.
- **Plug-ins.** The advisers suggest Soundtoys, because I own them, and one tube EQ called Warmy. If you do not, tell Claude so at the start.
- **Notes.** The last step also writes to a mind map program that I use. Without it, say "skip the mind map".

## Remove it

Delete the links in `~/.claude/skills`, `~/.claude/agents` and `~/.claude/producers`, then the folder you cloned. Run `claude mcp remove --scope user logic-pro` to disconnect the Logic server. Your notebooks are real files in `~/.claude/producers/notebooks`: keep them if you may come back.
