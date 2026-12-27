---
title: Mix a song
description: One mix, from "mix this song" to a stereo WAV.
---
Use it when the parts are recorded and the levels, pans or clarity are not right. You end with one stereo WAV, ready for mastering, and the Logic copy it came from.

Say "mix this song", "the vocal is buried", "fix the panning" or "the drums are too loud".

It does not master. It adds nothing to the stereo bus and does not make the song louder. That is a [separate job](/logic-skills/master/).

<p class="who"><span class="you">You</span><span class="adv">The advisers</span><span class="scr">Claude and its scripts</span></p>

## What happens

<ol class="flow">
<li class="you"><b>Clear the way</b>Save and close other Logic projects. Claude stops if one has unsaved changes.</li>
<li class="you"><b>Make the copy</b>File > Save A Copy As, at the place Claude prints. It writes down which file is the original and which is the copy.</li>
<li class="scr"><b>Read the starting state</b>Every fader, pan and mute, and which plug-ins are on each track.</li>
<li class="scr"><b>Bounce</b>The song as it is now. Hands off mouse and keyboard while it runs. Claude says when it is over.</li>
<li class="you"><b>Export the tracks</b>File > Export > All Tracks as Audio Files, with volume and pan automation on, normalize off and plug-ins left on.</li>
<li class="scr"><b>Measure</b>Loudness, peaks, frequency balance, when each part plays, whether parts cancel each other, and whether the lows add up each time the kick hits.</li>
<li class="you"><b>Answer a few questions</b>The feeling, what bothers you, a reference song if you have one, and whether the sections are right.</li>
<li class="adv"><b>Two advisers, one plan</b>The producer first, then the engineer. The consultant joins if you want ideas.</li>
<li class="you"><b>Listen and approve</b>On the <a href="/logic-skills/review-page/">review page</a>. The yes itself is said in the chat.</li>
<li class="scr"><b>Make the moves</b>Mutes, faders, pans, then plug-ins. Each is read back.</li>
<li class="you"><b>Pick blind</b>Old against new.</li>
</ol>

[Hear a made-up example](/logic-skills/listen/#mix) of a mix before and after.

## What it can change

| By script | By hand, with bars and values given |
|---|---|
| Faders, pans, mutes | Pan and send automation |
| Volume of one track in one section | New notes, other than drum parts you drag in |
| Settings of Logic's EQ, Decapitator, EchoBoy, Radiator and SuperPlate | Plug-ins inside a Soundtoys EffectRack |
| Timing, length and loudness of single MIDI notes | Cutting, moving or fading audio |

Everything in the left column can be put back: the old value is saved before anything moves. A plug-in that Claude added, you remove yourself.

Other plug-ins, such as the Compressor and the rest of Soundtoys, have [not been set by script yet](/logic-skills/not-proven/#plug-in-settings). Claude tries one control first and puts it back. If that fails, you set them by hand from the values it gives.

## Pick blind

You get two files with random names. Set your monitors once, then listen to both. The answer is kept in a separate folder until you choose. If the old version wins, Claude puts the old values back. After three rounds it stops and asks how to go on.

## What you get

- `<song> mix vN.wav` in `~/Documents/production/personal/mix`: stereo, 32-bit float, your project's sample rate, peaks at or below -1 dBTP so the master has room.
- A handoff file for the master: what changed, what to leave alone, known issues.
- A notes file beside the project.

At the end Claude lists the leftovers, asks once, and moves only what you agree to into the Trash.

## Limits

- The song needs **one constant tempo and meter** for the review page.
- Level changes on a track with volume automation are made in the automation, not on the fader.
- It has mixed one real song from start to finish. Expect to correct it.
