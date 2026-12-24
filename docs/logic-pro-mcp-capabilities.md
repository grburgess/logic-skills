# What logic-pro-mcp lets you do

Read from source and docs at commit `15d6b80` (v3.22.1), 2026-12-22. **Nothing here was run against Logic.** Installed later the same day.
This Mac: Logic Pro 13.0.1, macOS 27.2.1. The project verified v3.22.1 on Logic 13.0 and macOS 26.3 only, and says macOS 27 is not verified (`README.md`, "What changed in 3.22.1").

## How it works
A local Swift program an AI client starts over stdio. It works Logic through macOS Accessibility, emulated Mackie control surface (MCU), virtual MIDI, OSC, keystrokes and AppleScript. Logic has no public API, so UI changes can break it. Each write answers A (done and read back), B (sent, unconfirmed) or C (did not happen).

## What you can ask for
"Proven" = the project's own live test on Logic 13.0 covers it. "Untested" = offered, but not covered by that test; it may work. 133 of 152 operations are not covered (`docs/qualification/NOT_QUALIFIED_ON_LOGIC13.md`).

| Area | Proven on Logic 13.0 | Offered, untested on 13.0 | Not possible |
|---|---|---|---|
| Transport | play, stop, pause, tempo, cycle on/off, click, count-in, go to bar | record, wind, autopunch | set the cycle range (refused by design) |
| Tracks | rename, mute, solo, arm | create, delete, duplicate, select, Drummer track, load instrument patch, sort, stacks, automation mode | edit automation points (open request #884) |
| Mixer | volume, pan | sends, buses, outputs, master volume | send levels beyond −95, −6 and −∞ dB |
| Writing music | – | write MIDI notes to a track, import MIDI, chords on the Chord Track, quantize, split, join, read notes back | – |
| Plug-ins | – | insert Gain, Channel EQ or Compressor; set stock parameters; EQ bands; bypass | verified third-party plug-in parameters (backlog #306) |
| Project | – | new, open, save, bounce to WAV/AIFF, session audit and tidy-up plan, markers | – |
| Closed projects | – | edit a *copy* of a saved project without opening Logic: levels, tempo, transpose, markers, names, colours, routing | – |
| Audio files | – | loudness, spectrum, EQ suggestions, before/after comparison (read-only) | – |

`tracks.select` is a known weak spot on 13: it only works with the Mixer in Tracks view with all filters on. Several other operations depend on it.

It does not listen to your mix live. "Does this sound better?" means bouncing a file and analysing that.

## Risks
- **Logout bug, fixed.** Versions before 3.21.0 could exhaust WindowServer and log you out; it was measured on macOS 27.2.1, this Mac's version (#1683, #1903). Reports on 3.21+ are not yet confirmed closed.
- **macOS 27.3 moves the permission** it needs, and one user there has keystroke posting denied and writes timing out (#1967, on the Creator Studio Logic). Hold off on 27.3 until this is settled.
- **It needs broad rights:** Accessibility and Automation for the app that starts it.
- **One server at a time:** a second copy does not get the MIDI ports, so the voice app and Claude must share or take turns.
- **Mostly one maintainer** (6,505 commits; next contributor 22), MIT licence, 275 stars, very active.
- **Network:** a source search found one outbound address, the opt-in update check to GitHub, plus a UDP socket for OSC. This was a text search, not an audit.

## Can another model drive it? Yes
MCP is model-neutral. The obstacle is size: the ten tools' descriptions cost ~13,000 tokens and are dense. So I tested 21 spoken-style requests offline, with calls scored and never executed.

| Model on this Mac | Raw MCP tools | Thin layer (12 simple commands + hand off / ask / ignore) | Typical reply, thin |
|---|---|---|---|
| Bonsai 8B (2 GB) | 10/21 | 17/21 | 0.4 s |
| qwen3-coder 30B | 13/21 | **21/21** | 0.6 s |

- Raw failures were not harmless: "delete everything" became *new project*, and "turn the click on" became *rewrite MIDI key commands*. A small model should not get the raw tools.
- With the thin layer, both models handed "delete everything" on rather than acting.
- Bonsai 8B with the thin layer turned "mute the bass" into *unmute*. It is not safe yet.
- Raw scores count an omitted `enabled` as true, as the server does (`TrackDispatcher.swift:1466`); strictly they were 8 and 12.
- Limits: 21 cases, one run each, written by the same person who wrote the thin layer, clean text and not real speech.

## Suggested shape of the voice app
    push-to-talk → speech-to-text (local) → local model with ~15 safe commands
                                             ├─ simple: Logic, through the MCP (~1 s hoped for)
                                             └─ creative / multi-step / risky: Claude, with the full MCP

One small background program owns the single MCP server; both paths go through it. Push-to-talk rather than always listening, because the music is playing. `whisper-cli` and Whisper large-v3-turbo are already on this Mac; Apple's built-in SpeechAnalyzer is the other candidate. Published comparisons conflict, so C7 tests with your voice.
