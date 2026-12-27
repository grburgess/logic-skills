<img src="docs/art/cover.svg" width="100%" alt="logic-skills: a record drawn from the real loudness of a song, in three inks for bass, mids and highs">

Claude Code skills for making music in Logic Pro, and the code that controls Logic for them. One skill mixes a song, one
masters it. Three advisers give opinions, scripts turn the knobs, and nothing changes until I say yes.

## How a song goes through

<img src="docs/art/loop.svg" width="100%" alt="The mix: copy the project, bounce and measure, advise, approve, change, pick blind, for up to three rounds. The stereo WAV then goes to the master: check, copy the master session, advise, approve, process stage by stage, pick blind. The choices go in the notebooks for the next song.">

Start Claude Code in `~/logic-work` and say "mix this song" or "master this". All work happens on copies.

## The review page

<img src="docs/art/review.svg" width="100%" alt="The review page: play the bars a note is about, compare the change where a preview exists, copy the answers into the chat">

This is the real page from a mix, with names made generic. Every step sits against the bars it is about, with lines to the
steps that depend on it:

<img src="docs/art/review-page-map.png" width="100%" alt="Screenshot of the review page: a player with the song's sections and waveform, and below it the listening and change steps laid out against the bars they concern">

Each change shows its reason, what each adviser said, and where they disagree:

<img src="docs/art/review-page-plan.png" width="100%" alt="Screenshot of one plan row: the current and proposed level, why, how to check it by ear, the producer's and the engineer's different suggestions, and yes, no or unsure">

The mix skill builds this page for every mix, before it asks for approval. The code is `build_review.py` and
`review_template.html`; `skills/logic-mix/references/review-page.md` explains the content.

## The advisers

<img src="docs/art/advisers.svg" width="100%" alt="The producer says what the song needs, the engineer turns that into exact moves, the consultant adds ideas when asked. One plan comes out, for approval.">

| Adviser | Modelled on |
|---|---|
| The producer | Rick Rubin |
| The engineer | Brendan O'Brien |
| The consultant | Trent Reznor |
| The second mix engineer, to swap in for dense songs | Alan Moulder |
| The arranger, who shapes what is already recorded | Atticus Ross |
| The sound designer | Keith Hillebrandt |
| The bass engineer | Nobody in particular: articles and interviews by Dave Lockwood, Paul White, Justin Meldal-Johnsen and Andrew Scheps |
| The synth engineer | Nobody in particular: articles and interviews by Dave Lockwood, Tom Flint, Paul Ward, Brendan Gregoriy and Trent Reznor, and the makers' manuals |
| The drum designer | Nobody in particular, with Nine Inch Nails in the middle: interviews with Trent Reznor, Atticus Ross, Alan Moulder, Sean Beavan, Roger Linn, Stephen Morris, and articles in Sound on Sound and Modern Drummer |
| The mastering engineer | Nobody in particular: the published methods of Bernie Grundman, Bob Ludwig, Bob Katz and Emily Lazar |

They are AI agents based on published interviews and records, with sources in `producers/`. They are not the real people,
who have no part in this and have not endorsed it.

Each adviser also keeps a notebook of what came of its earlier advice, and one shared page on your taste. The skills write
them; the advisers only read them. They stay on your computer in `~/.claude/producers/notebooks/`, and `install.sh` starts
them empty. They are not in this repo, so git does not back them up: include that folder in your own backup.

## Make your own adviser

You can add a producer, a mix or mastering engineer, or anyone whose judgement you want in the room. No model is trained:
an adviser is a researched dossier, a page of instructions, and a notebook that grows with your songs.

[`docs/make-an-adviser.md`](docs/make-an-adviser.md) is the guide, for people and for models. The quick way is to open
Claude Code in this repo and say:

```
Read docs/make-an-adviser.md and follow it. Make an adviser modelled on <person or way of working>, as my <role>.
```

## Touching Logic safely

<img src="docs/art/change.svg" width="100%" alt="An approved change needs the right project open and a readable old value. It is read back and logged so it can be undone. Otherwise the script stops and asks.">

The scripts set faders, pans, mutes and plug-in controls, lift or silence a track in one section, and fix the timing,
length or loudness of MIDI notes. Pan and send automation, new notes and audio edits are still done by hand.

## The master

<img src="docs/art/master.svg" width="100%" alt="The mix passes through a linear EQ, a tube EQ, a compressor and two limiters. Each stage stays only if it wins a blind comparison.">

## Where things are

| Part | What it is |
|---|---|
| `skills/logic-mix` | Balance, pan, EQ and compression on a copy of a song, then a stereo mix WAV |
| `skills/logic-master` | Master that WAV in a copy of my master session |
| `skills/logic-record` | Set up and check a recording of a bass or a mono hardware synth, and fit it to the song. The checks have read one real bass and one real synth; no new recording made with it yet |
| `skills/logic-drums` | Write MIDI drum parts that fit the song, hear two or three over it on a local page, drag the MIDI in. Used on one real song |
| `skills/logic-ask` | Ask one adviser one question, without starting a mix. Not yet used on a real song |
| `agents/`, `producers/` | The advisers, and their sourced dossiers; `logic-intern`, which only does simple jobs from an approved list |
| `docs/make-an-adviser.md` | How to make your own producer, engineer or consultant |
| `docs/controlling-logic.md` | **Start here before writing any new Logic code**: what works, which script does it, what does not |
| `docs/mindmap/` | Copies of the lessons kept in my mind map |
| `docs/art/` | The pictures above. `uv run docs/art/draw.py` redraws them; `song_shape.py` reads in another song |

## Install

```
git clone https://github.com/grburgess/logic-skills.git ~/coding/projects/logic-skills
~/coding/projects/logic-skills/install.sh
~/coding/projects/logic-skills/test.sh
```

`install.sh` puts links in `~/.claude/`. This repo is the only copy: editing a skill in either place edits this one.

Needs macOS, Logic Pro, Claude Code, `uv`, `ffmpeg`, and Accessibility permission for the terminal. `uv` fetches the
Python packages. Tested on Logic 13.0.1 and macOS 27.2, on one Mac. Songs go in `~/Music/Logic`, working files in
`~/logic-work`, finished files in `~/Documents/production`. Mastering needs a master session of your own.

## Add a skill or improve one

See `CLAUDE.md`. In short: reuse the control code, test it, try it on a throwaway copy, write down what was learned.
