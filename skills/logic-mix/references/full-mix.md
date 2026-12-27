# Punch, fullness, width: the checks of every mix

Researched 2026-12-27. The sources are at the end. The order matters: each step can make the next one unnecessary. A number
opens a question, the user's ear answers it. Numbers marked (ours) are starting values of this skill, not from a source.

## 1. Do the parts cancel? Before any EQ

`phase.py` compares every pair of stems over whole seconds. `low_end.py` looks at the kick hits only. Run both.

| Verdict of low_end.py | What it means | Try, in this order |
|---|---|---|
| fine | Nothing to mend | Leave it |
| try polarity | They cancel at most hits; a flip mends it | Logic's Gain plug-in, Phase Invert, on the **bass or the added sample**, never on one mic of an acoustic kit. Compare with the whole mix playing |
| try a shift | A flip does not mend it, moving one does | Move the added sample, not the played part, by the ms given; check that the attack does not become a flam. By hand |
| varies | Some hits cancel, some do not. The phase changes with the notes | No flip, no shift. A synth bass whose notes start with the kick: fixed start phase (retrigger), print it, measure again. Kicks in the middle of held notes: retrigger does not help; go to step 2 |
| cancels | Nothing tried here helps | Another sample, or let one of the two have the lows |
| not comparable | One is much quieter there | Nothing to mend |

- Layers of one drum: polarity first, then time [SX]. A preset set of polarity switches does not exist; add one pair at a
  time, overheads and rooms first, and keep the more solid setting [MS1].
- Time-aligning everything is a choice, not a repair. It gives a sharper attack, and can take away weight and pull the drums
  back [MS1]. Over-aligning flattens a kit; leave room mics unless they cause a problem [SX].
- Plug-ins on one of two layers can shift it. Check again after adding any [SX].

## 2. Who has the bottom?

- Decide it once per song: kick under the bass, or bass under the kick. `low_end.py` gives where each is strongest and how
  long the kick rings.
- Both in the same place: cut one where the other lives, before boosting anything. Then a shorter kick or shorter notes.
  Then duck the bass from the kick, only as long as the kick lasts; then only the clashing band [FM].
- Not every overlap is a fault [FM]. In industrial music a kick and bass that act as one sound can be the point: ask.

## 3. Does it hit?

- Punch is the difference between the hit and what is around it. So first lower or shorten what fills the gaps (held bass,
  pads, long reverb), then raise the drum. Compressing everything makes the difference smaller.
- The figures: kick lift in `low_end.md`, `punch_db` and `crest_db` in `sound_profile.py`. Compare them between rounds and
  with the user's references; there is no right value. A crest of about 12 to 15 dB in sparse sections of a punchy mix that
  is not limited is one writer's observation [CF]. Below about 9 dB in an unmastered mix, ask what flattened it.
- Parallel compression keeps the hit and adds body: a crushed copy under the drums, with the top rolled off before the
  compressor so that cymbals do not take over (Moulder, dossier). On the drum aux, never on the stereo bus.
- A sample adds what is missing, under the real drum, following its loudness. Check the layer with step 1.

## 4. Is it full?

- Full means every range has an owner, not that everything is loud. Look at the balance by band and by section: an empty
  range needs a part, an octave or harmonics; a crowded one needs a part less.
- Harmonics make a bass heard on small speakers and louder without more lows: Decapitator or a re-amp, blended in.
- Boxiness, about 150 to 500 Hz, hides both the top and the bottom. Cut there on the thickest held part before boosting
  highs or lows [ME].
- Contrast: a chorus is only big against its verse. Compare the sections, not only the song.

## 5. Is it wide, and does it survive mono?

- Kick, bass, lead in the middle; lows below about 80 to 125 Hz in mono (sources differ: [WV], [PW], [IZ]). `sound_profile.py`
  reports lows with more than 10% in the sides (ours).
- Something must stay narrow for anything to sound wide [WW]. Width comes best from different parts or takes left and
  right. The same part copied and delayed, or widened by a plug-in, is the kind that fades in mono.
- A hard-panned mono part drops about 3 dB in mono [MS2]. That is normal. More than that is cancelling: a wide synth patch,
  a chorus, or two mics.
- Never "fix" all phase differences between left and right: they are also the space [PH].
- Listen in mono outside the session: nothing goes on the stereo bus, not even a check.

## 6. Depth

- Front: dry, bright, sharp attack. Back: more reverb, less top, softer attack. Not everything can be in front.
- Keep reverb off bass and kick unless it is an effect [ME]. Check the reverb level in mono and in stereo [ME].

## What the plan must say

One line for each of the six: "fine", a row in the table, or "could not be checked", with the reason. Never silence.

## Reference records

The user chooses records and gives the files. WAV or a good lossless file is best; lossy files change the top and the sides.

```
uv run --no-project --with numpy --with scipy python ~/.claude/skills/logic-mix/scripts/sound_profile.py "<record>" --save ~/.claude/producers/references/<adviser>/"<title>".json
```

- `<adviser>` is the notebook name of the adviser who made or mixed the record, e.g. `alan-moulder`. Check the credit in the
  dossier or on the sleeve first. Files that belong to none go in `user/`.
- For how the record moves, also run song-read on it, `--out` the same folder. Name its sections with the user.
- Numbers only: never copy the audio there, never put a profile in the repo.
- What a profile says: tone balance, width by band, hits against the bed. What it does not say: which synth, which pedal, why
  it moves you. Ask the user what they hear in it, in their words, and store that beside it as `<title>.md`.
- No files? Never rip a streaming site. Nine Inch Nails gave away *The Slip* and *Ghosts I-IV* (both co-produced by Ross and mixed by Moulder)
  under Creative Commons BY-NC-SA; both, and their multitracks, are on archive.org. Audio goes in
  `~/logic-work/reference records/`. A lossy purchase or a CD is fine too.
- Three or more records make a range; one or two only a comparison.
- A record is mastered. Do not chase its crest or loudness in a mix.

## Sources

Pages opened 2026-12-27.

- [MS1] Mike Senior, https://www.soundonsound.com/sound-advice/q-should-be-time-aligning-my-drum-tracks
- [MS2] Mike Senior, https://www.soundonsound.com/sound-advice/q-are-there-any-panning-rules-maintaining-mono-compatibility
- [SX] Sonnox, https://sonnox.com/articles/drum-phase-alignment-when-to-nudge-flip-or-leave-alone
- [FM] Nick Messitte, https://izotope.com/community/blog/what-is-frequency-masking
- [PH] Nick Messitte, https://izotope.com/community/blog/5-ways-to-adjust-phase-after-recording
- [CF] https://www.izotope.com/en/learn/what-is-crest-factor
- [ME] Paul White, https://www.soundonsound.com/techniques/mixing-essentials
- [PW] Paul White, https://www.soundonsound.com/techniques/improving-your-stereo-mixing
- [IZ] Chris Wainwright, https://www.izotope.com/en/learn/mono-vs-stereo.html
- [WV] Charles Hoffman, https://www.waves.com/tips-for-mono-compatibility-in-a-stereo-mix
- [WW] https://www.waves.com/too-much-width

Not found in any of them: compressor settings for ducking a bass, or a phase figure for kick against bass. Rows without a tag
are standard practice.
