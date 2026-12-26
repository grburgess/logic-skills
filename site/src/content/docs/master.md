---
title: Master a song
description: EQ, tube EQ, compression and limiting, one stage at a time, picked blind.
---
Use it when a mix is finished. You give it the stereo WAV and a Logic master session of your own, which it copies. You end with a 24-bit master, at a loudness you picked by ear: around -12 or -14 LUFS unless you name another.

Say "master this", "how loud should this be" or "finish this song for release".

<p class="who"><span class="you">You</span><span class="adv">The advisers</span><span class="scr">Claude and its scripts</span></p>

## The chain

<ol class="chain">
<li><b>Linear EQ</b>Single problem notes: boom, mud, ring, harshness</li>
<li><b>Tube EQ</b>Broad tone: weight and air</li>
<li><b>Com&shy;pressor</b>Evenness, or warmth</li>
<li><b>Limiter 1</b>Sets the loudness</li>
<li><b>Limiter 2</b>Catches the last peaks</li>
</ol>

Setting the tube EQs and the Compressor by script is **not proven yet**. You may have to set those two stages by hand, from the values Claude gives.

A Soundtoys Decapitator can go in before the limiters, for a hint of dirt.

After each stage you compare it on and off, blind and at the same loudness. It stays only if you clearly prefer it. **Skipping a stage is a good result.**

[Hear a made-up example](/logic-skills/listen/#master) at the same loudness.

## What happens

<ol class="flow">
<li class="you"><b>What bothers you?</b>Asked first. The answer can send the song back to the mix.</li>
<li class="scr"><b>Check the mix file</b>Clipping, length, format, silence, and how the sections compare. It asks "is this intended?" and does not mark your song down for it.</li>
<li class="scr"><b>Copy your master session</b>The template itself is never opened.</li>
<li class="adv"><b>The producer</b>What the master should feel like.</li>
<li class="adv"><b>The mastering engineer</b>The plan: settings for each stage, the ceiling, and what to leave alone. It asks the producer when feel is the question.</li>
<li class="you"><b>Approve</b>One table, one yes. Anything not in it needs a new yes.</li>
<li class="scr"><b>Work through the stages</b>One control at a time. Left and right are compared after each stage, because some plug-ins hold different settings per side.</li>
<li class="you"><b>Pick blind</b>Each stage, then the loudness.</li>
<li class="scr"><b>Export and check</b>24-bit. The peaks of the final file are measured again.</li>
</ol>

## How loud

The aim is **-12 LUFS** unless you say otherwise, with a **-14 LUFS** version beside it. LUFS is a measure of how loud a song feels over its whole length. You compare the two blind. On the one song mastered so far, the quieter one won.

The proposed ceiling is -1 dBTP, the highest peak the file may reach.

## Your own master session

Logic can save a project as a template. The skill copies one with this name and place:

`~/Music/Audio Music Apps/Project Templates/master session.logicx`

Mine has these tracks, and the skill looks for the names:

| Track | Use |
|---|---|
| RAW | The mix with nothing on it, to compare |
| MASTERED | The chain above, top to bottom. Claude switches all of it off to begin with |
| AUTO MASTER | Logic's own Mastering plug-in, to compare. Rarely used |
| COMP 1, COMP 2 | Other songs to compare with |

MASTERED must be stereo, with its fader at 0. Stereo Out must be at 0 too, with nothing on it that changes the sound. The presets described in `skills/logic-master/references/master-template.md` are mine: start from them or from your own. If your chain is different, tell Claude before it plans.

## Limits

- **It cannot repair a mix.** One track that is too loud goes back to the mix session.
- Your song and the template must have the same sample rate.
- It has mastered one song. The compressor stage was skipped on that run, so its settings are advice and not experience.
