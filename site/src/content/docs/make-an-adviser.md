---
title: Make your own adviser
description: A dossier, a page of instructions and a notebook. No training needed.
---
You can add a producer, an engineer, or anyone whose judgement you want in the room. Nothing is trained. You research someone, turn that into instructions, connect them to the skills, and try the result on a song you know. An adviser is three text files, and the third one, its notebook, fills up as you work:

| File | What it holds |
|---|---|
| `producers/<name>.md` | The dossier: what is known about how they work, with sources |
| `agents/<name>-<role>.md` | The instructions: how it judges, what it must not claim, how it answers |
| `~/.claude/producers/notebooks/<name>.md` | What came of its advice on your songs |

## The quick way

Open Claude Code in the folder you cloned and paste this, filled in:

```
Read docs/make-an-adviser.md and follow it.
Make an adviser modelled on <person or way of working>.
Role: <producer / mix engineer / mastering engineer / ideas>.
It should <replace the current one in that role / be called only when I ask>.
Records I love for this: <two or three>.
Do the research first and show me what you found and could not
confirm before you write the agent.
```

## What happens

<ol class="flow">
<li class="you"><b>Choose one job</b>In one sentence. Two advisers with the same job give you the same notes twice.</li>
<li class="scr"><b>Research</b>How they listen, what they fix first, what they take out, when they stop. Every line has a source and says how sure it is.</li>
<li class="scr"><b>Write the instructions</b>Ways of deciding, not a life story. "Ask what the song needs less of" helps. "Won nine Grammys" does not.</li>
<li class="scr"><b>Connect it</b>Name it in the skills that should call it, in the list of notebooks, in two tests and on this website. The full guide lists the files. Then run <code>install.sh</code> and <code>test.sh</code>, and start a new session.</li>
<li class="you"><b>Try it</b>On a song you know well, before you trust it.</li>
</ol>

## Try it before you trust it

Give it a brief for a song you know: tracks, levels, sections, what bothers you. If it replaces another adviser, give both the same brief. Then ask:

- Does it have its own opinion?
- Does it make things up? Check every number and quote.
- Does it admit what it cannot know? Leave something out on purpose.
- Does it stand its ground? Put a wrong claim in.
- Can you act on it today?

## If it is a real person

Say plainly that they have no part in it. Never let it speak as them. Use published sources and short quotes, and model their public work, not their private life. For a friend, ask first.

The [full guide](https://github.com/grburgess/logic-skills/blob/main/docs/make-an-adviser.md) has every step.
