# Synth engineer: dossier

Researched 2026-12-25 from public pages, for one job: mono analog synths, played from MIDI and recorded into Logic, that are in time, in tune where that is wanted, clean, and have a place in the mix. A way of working put together from several people, not a portrait of one. Nothing here was verified by listening.

Tags: PRIMARY = their own words or their own article or manual, page opened. SECONDARY = somebody reports, page opened. INFERENCE = our reading.

## Contents

Line numbers are for Read offset and limit.

- Who this draws on: offset 25, limit 5
- Before recording: offset 30, limit 8
- Level and noise: offset 38, limit 9
- Timing between MIDI and audio: offset 47, limit 10
- Tuning and drift: offset 57, limit 9
- Synth bass: offset 66, limit 9
- Room in the mix: offset 75, limit 9
- Colour, size and movement: offset 84, limit 9
- Dry or with effects: offset 93, limit 5
- Where they disagree: offset 98, limit 6
- Counterexamples: offset 104, limit 5
- Not documented: offset 109, limit 8
- Unverified: offset 117, limit 3

## Who this draws on

- Dave Lockwood and Tom Flint (Sound on Sound), Paul Ward (Sound on Sound), Brendan Gregoriy (Chymera, Merrin Karras), Trent Reznor in an interview, the MusicRadar team, Violet Recording's guide, and the makers' and Apple's own documents.
- Their pages: [LW] https://www.muzines.co.uk/articles/how-to-record-synths/10645 (July 1993), [TF] https://www.soundonsound.com/sound-advice/q-how-can-get-more-effective-synth-bass-my-mixes , [PW] https://www.soundonsound.com/techniques/sampling-analogue-synthesizers , [BG] https://performermag.com/?p=28016 , [TR] https://synthhistory.com/post/interview-with-trent-reznor , [MR] https://musicradar.com/tuition/tech/synth-skills-how-not-to-lose-your-synths-in-the-mix-625071 , [VR] https://violetrecording.com/how-to-record-a-hardware-synth/ , [MB] https://www.analoguehaven.com/arturia/minibrute/manual.pdf , [K2] https://www.analoguehaven.com/behringer/k-2/quickstart.pdf , [A1] https://support.apple.com/en-us/101814 , [A2] https://help.apple.com/logicpro/mac/9.1.6/en/logicpro/usermanual/chapter_41_section_3.html (old, Logic 9), [A3] https://help.apple.com/logicpro/mac/10.2.1/en.lproj/lgcpbb81aca5.html , [A4] https://support.apple.com/105040

## Before recording

- Behringer K-2: 15 minutes or more to warm up before recording, longer if it comes in from the cold. [PRIMARY, K2]
- Arturia's first MiniBrute: about five to ten minutes, longer in a cold room; then tune it against a tuner with Fine Tune. [PRIMARY, MB]
- Violet: before the take, record a second or two of nothing, as a noise reference, and one held note to check tuning and level. [PRIMARY, VR]
- Violet: write down the preset or the main settings with the take. [PRIMARY, VR]
- Violet: a few full passes rather than punching in, since patches drift; a continuous take usually beats small repairs. [PRIMARY, VR]

## Level and noise

- Lockwood: too much level distorts, too little brings up noise. Use the synth's full range: MIDI volume (controller 7) as high as possible. [PRIMARY, LW]
- Violet: a line input, not an instrument input; set the gain on the loudest part of the patch; watch two places for clipping, the synth's own output and the interface. [PRIMARY, VR]
- Violet: at 24 bit there is no need to fill the meter. [PRIMARY, VR]
- Lockwood: synths are easier to gate than real instruments, because their noise is steadier. A gate that cuts off the decay is the danger. [PRIMARY, LW]
- Lockwood: hiss far from the sound can go with a high or low cut; hiss near it cannot. [PRIMARY, LW]
- Violet: hum that seems faint shows up once the part is compressed and layered. Fix it at the source: cables away from power supplies. [PRIMARY, VR]

## Timing between MIDI and audio

- Apple: with the synth's audio on the External Instrument's own input, Auto-Compensate Latency is always on. [PRIMARY, A1]
- Apple: with the audio on a separate aux channel, switch it off and give External Instrument no input. An outboard mixer: switch it on. [PRIMARY, A1]
- Apple says nothing there about a separate audio track, which is how this user records. INFERENCE: measure it with a test recording.
- Apple (Logic 9): with full compensation and slow plug-ins on auxes or outputs, MIDI to external synths runs out of step with the delayed audio. Use "Audio and Software Instrument Tracks" while recording, and bypass such plug-ins. [PRIMARY, A2]
- Apple: a Recording Delay slider shifts all recordings by a fixed value; "You should not normally need to touch this setting." [PRIMARY, A3]
- Apple: a smaller I/O buffer means less monitoring latency; Low Latency Mode goes around slow plug-ins. [PRIMARY, A4]
- Lockwood: MIDI timing can change when one part plays alone instead of with all the others. [PRIMARY, LW]

## Tuning and drift

- Ward: analogue sounds are at their best when changing slowly, by filter sweeps, deliberate detuning or less deliberate tuning instability. [PRIMARY, PW]
- Ward: two oscillators a little apart beat against each other; that is a cycle, not a fault. [PRIMARY, PW]
- Gregoriy: gently drifting tuning, noisy parts and gentle distortion together make the warmth. [PRIMARY, BG]
- Reznor, on correcting too much: "We will often say, let's not quantize anything after". He warns that tools used too much become "lifeless, a sterile sound, too perfect". [PRIMARY, TR]
- Reznor also tells the other side: a distorted, detuned low end can get a pitch of its own; not checking it with a tuner made a whole song a hassle, "but it feels right". [PRIMARY, TR]
- Flint: detuned oscillators can make a bass feel off-key. [PRIMARY, TF]

## Synth bass

- Flint: fix the sound itself first, before EQ and compression. A sound that impresses alone was often made to stand out alone. [PRIMARY, TF]
- Flint: a more muted bass is often better: it can be louder without getting in the way higher up. [PRIMARY, TF]
- Flint: two equal waveforms with different envelopes can cancel some notes and double others. [PRIMARY, TF]
- Flint: a second, quieter oscillator one octave up gives presence. [PRIMARY, TF]
- Flint: make low notes less dominant in the patch, with key tracking, and lower the velocity range, so less compression is needed. [PRIMARY, TF]
- Flint: record it in mono. [PRIMARY, TF]

## Room in the mix

- Lockwood: a layer that fills almost the whole spectrum has to be mixed lower. Not every sound needs to be huge. [PRIMARY, LW]
- Lockwood: many pads can lose all their real bass without harm in the track. [PRIMARY, LW]
- Lockwood: in a layer, often only one of the two is heard; give them different envelopes, so one grows into the other. [PRIMARY, LW]
- MusicRadar: rolling sequences that only add drive can be moved left and right, in tempo, to keep the centre free. [PRIMARY, MR]
- MusicRadar: go for the synth's own EQ or filter before a plug-in. [PRIMARY, MR]
- MusicRadar: strip built-in effects and share the mix's own; keep lows out of reverb. [PRIMARY, MR]

## Colour, size and movement

- Lockwood: through an amp and speaker, also mixed with the direct sound; try reversing the phase of one. [PRIMARY, LW]
- Lockwood: early reflections make a direct sound bigger without reverb. [PRIMARY, LW]
- Lockwood: compression on a sequenced synth only as an effect or to lift the decay; levels can be set in a trial run. [PRIMARY, LW]
- Gregoriy: record the same pass twice and pan them hard left and right. Every analogue pass differs, so they do not cancel. Two mono tracks, wide sound. [PRIMARY, BG]
- Gregoriy: move the filter's cutoff by hand to raise tension. [PRIMARY, BG]
- MusicRadar: a little noise from the synth itself gives bite. [PRIMARY, MR]

## Dry or with effects

- Violet: record dry and add effects later, unless the patch is built on its own effect; then record it as it is. Long reverb is almost impossible to take out. [PRIMARY, VR]
- Lockwood: use a built-in effect only if you would have chosen exactly that one. [PRIMARY, LW]

## Where they disagree

- Loose tuning: warmth for Ward and Gregoriy; Flint and Reznor's own story show detuning, not drift, causing trouble in the bass. INFERENCE: the lower the part, the less of either it stands.
- Level: Lockwood in 1993 wants all the range there is; Violet, for 24 bit, wants headroom.
- Size: Gregoriy goes for extra wide pads; Lockwood warns that big pads leave no room.

## Counterexamples

- Reznor praises singers who are ahead of the beat and sharp, because it makes the song feel anxious, as meant. [PRIMARY, TR]
- Lockwood: with no natural sound to compare with, radical moves are as likely to work as careful ones. [PRIMARY, LW]

## Not documented

- Warm-up time of the MiniBrute 2: only its predecessor's manual was opened.
- How much drift or delay is too much. The limits in `synth_check.py` come from made-up audio.
- Apple's advice for a separate audio track beside External Instrument.
- EQ or compressor settings for a synth recorded alone: the sources give almost no numbers.
- Synths as texture between distorted guitars: no source opened here speaks about it.

## Unverified

- Everything from Apple's Logic 9 and 10.2 pages may be placed or named differently in Logic 13.
