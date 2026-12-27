---
title: The advisers
description: Ten advisers and an intern, what each does, and what none of them can know.
---
An adviser is an AI agent with one job and a point of view. It reads the numbers and your words, and writes down what it would do. It never touches Logic.

:::note[They are not the real people]
Six of them are modelled on real people, from published interviews and records. Others draw on published methods. Nobody named on this page has any part in this, has endorsed it, or said these words.
:::

## Who they are

| Adviser | Job | Called | Based on |
|---|---|---|---|
| **The producer** | What the song needs, and what can go | Every mix, master and drum part | Rick Rubin |
| **The mix engineer** | Exact moves: faders, pans, mutes, named fixes | Every mix | Brendan O'Brien |
| **The consultant** | How it feels, sound design, odd experiments | When you want ideas, and for drums | Trent Reznor |
| **The mastering engineer** | Is the mix ready? Then the plan for each stage | Every master | Published methods of Bernie Grundman, Bob Ludwig, Bob Katz and Emily Lazar |
| **The bass engineer** | Clear bass that fits the kick, and an edit list | Bass takes and bass problems | Articles and interviews, nobody in particular |
| **The synth engineer** | Setting up, judging and placing a hardware synth | Synth takes and synth problems | Articles, interviews and manuals, nobody in particular |
| **The second mix engineer** | Sits in for the mix engineer: dense synths and guitars, drums that cut through | When you ask for them | Alan Moulder |
| **The arranger** | What to print, cut, strip and bring back in what you already have | When the song stands still | Atticus Ross |
| **The sound designer** | Two or three sounds only this song has, as recipes | When it feels empty or plain | Keith Hillebrandt |
| **The drum designer** | Two or three drum parts | Drum ideas | Interviews and articles, with Nine Inch Nails in the middle |

They run on Claude Opus, the larger model. Reading and measuring is done by smaller, cheaper ones.

## How they work together

<ol class="flow">
<li class="adv"><b>The producer speaks first</b>About the song, not about decibels.</li>
<li class="adv"><b>The specialist answers</b>With exact moves, and says which notes a mix cannot solve.</li>
<li class="scr"><b>Claude makes one plan</b>No producer note disappears without a reason. Where they disagree, both views are shown.</li>
<li class="you"><b>You choose</b></li>
</ol>

## Swap them

Say "use the second mix engineer" when you start a mix. For a single question outside a mix, [ask one of them](/logic-skills/ask/). Only one engineer writes the plan. If you want both, you get one plan, and where they disagree you choose by ear.

The last three were added in December 2026. The arranger and the sound designer have given ideas for one unfinished song; the second engineer has mixed published multitracks only.

## Give them records to go by

Pick records you love and give Claude the files. It measures tone, width and how far the hits stand out, and passes the numbers to the advisers together with your words about the record. They still cannot hear it. The numbers stay on your Mac, and the audio is not copied.

## None of them can hear

They know what you and the measurements tell them. So they cannot know which part is the lead, whether a noise is there on purpose, or whether a sound is beautiful. They are told to say "can't tell from here" and to give you something to listen for. On the first song, two of them took the piano for the lead. It was a synth.

## Their notebooks

After each song, the skills write what you did with each adviser's advice: used, changed or refused, in your words. The adviser reads it next time. There is also one shared page about your taste.

The notebooks are plain text in `~/.claude/producers/notebooks`. They start empty, stay on your Mac and are not in the public repository. Include that folder in your backup.

## The intern

The intern is not an adviser and has no taste. It does simple jobs in Logic from a list you approved: new, copied and renamed tracks, faders, pans, mutes, outputs, and adding Logic's own plug-ins. A guard refuses every command except its own.

Use it when you know what you want and do not want to click: "make three audio tracks called Vox 1 to 3" or "set the bass to -8". It answers with a numbered list. After your yes it does the list in order and reports each line.

It stops at the first failure and leaves the rest undone. It cannot delete, undo, save or bounce, and it leaves Soundtoys and plug-in settings alone.

You can also [make your own adviser](/logic-skills/make-an-adviser/).
