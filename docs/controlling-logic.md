# Controlling Logic Pro: what works and which script does it

A map, so nothing is worked out twice. The exact live status, with dates and fallbacks, is kept in two ledgers:
`skills/logic-mix/references/logic-steps.md` and `skills/logic-master/references/logic-steps.md`. Update those first.

| I want to | Use | Proven live |
|---|---|---|
| Make sure only the right copy is open | `logic-mix/scripts/logic_ax.py` (`guard`, `copy-record.json`) | yes |
| Read all faders, pans, mutes, solos | `logic_ax.py read` | yes |
| Set a fader, pan or mute, with undo | `logic_ax.py set` | yes |
| Read or set plug-in values | `logic-mix/scripts/plugin_params.py` (Controls view) | Channel EQ, Adaptive Limiter, Decapitator, EchoBoy, Radiator, SuperPlate, Vintage Tube EQ: yes. Others: see the ledger |
| Read or set Soundtoys | the same; `skills/logic-mix/references/soundtoys.md` | yes; not the plug-ins inside an EffectRack |
| Solo groups and put the solos back | `logic-mix/scripts/group_solo.py` | in scratch form |
| Bounce a mix | `logic-mix/scripts/bounce.applescript` | yes; stops when the metronome is on |
| Bounce a master or export at 24-bit | `logic-master/scripts/live.py bounce` | yes; `--approved` not yet |
| Import a WAV onto the selected track | `live.py import` | yes |
| Set region Gain | `live.py click --expect Gain --type` | yes |
| Open a plug-in, set its Controls view | `live.py click --expect "Compressor/open"`, `controls-view` | yes |
| Use a plug-in's menu, close menus | `live.py click --menu`, `escape` | yes |
| Save the copy | `live.py save` | yes |
| Make a song's folders, or a test project | `logic-mix/scripts/folders.py` | needs no Logic |
| Copy the master template | `logic-master/scripts/make_master_copy.py` | yes |
| List every strip's plug-ins, open one | `logic-mix/scripts/inserts.py` | yes |
| Read automation; change a track's volume in one section; undo | `logic-mix/scripts/automation.py` | yes; pan and sends read only |
| Change MIDI notes: timing, length, loudness; undo | `logic-mix/scripts/notes.py` | yes |
| Make, duplicate, rename tracks; arm; add Logic's plug-ins; outputs, from an approved list | `logic-mix/scripts/intern.py`, used by the `logic-intern` agent | live 2026-12-24, one throwaway copy, each job 3 times or more; 1 to 25 s a job |
| Write new drum MIDI | `logic-drums/scripts/drum_part.py`; File > Import > MIDI File, playhead at bar 1, tempo question: no | yes, 2026-12-27: 4 files, 331 notes exported again, all identical |
| Start a new song from a template | `logic-mix/scripts/folders.py song` | needs no Logic; not yet opened in Logic |
| List a track's plug-ins | logic-pro-mcp `get_inventory` | mostly; fails on Stereo Out |

Audio checks that need no Logic: `measure.py`, `phase.py`, `low_end.py` (kick, bass and drum layers at the hits), `sound_profile.py` (a mix against
reference records), `section_bands.py`, `compare.py`, `check_delivery.py`
(logic-mix); `lr_check.py`, `side_mid.py`, `tone_level.py`, `null_check.py`, `loudness_plan.py` (logic-master).

## Traps that cost time
- System Events `click at` and `entire contents` on the Tracks window can hang for minutes in a big project (81 tracks) and hold up every
  later AppleScript. Logic itself still answers: read it with `logic_ax.py`, click with `live.py click`. Never walk the Browser's list (thousands of rows).
- File menu items are stale until the menu has been opened. Open it, close it, then click.
- Logic drops empty time at the start of an imported MIDI file: a part for bar 53 landed at bar 1. `drum_part.py` writes a
  silent controller at bar 1 against that. After an import, read where the region starts (its AXHelp).
- Exporting several regions as one MIDI file puts one empty bar in front (two files, 2026-12-27); a single region came out in place (four files).
  `synth_check.py --empty-bar` and `song_map.py ... @0` take it off. Loops, aliases and muted regions come out empty.
- Every MIDI import asks "Also import tempo information?", also for a file without a tempo. It is a replace question: ask the user once.
- `intern.py add-plugin` cannot add the Vintage EQs: the server looks under EQ, they are under EQ > Vintage EQ Collection. By hand, or
  `live.py click --menu` level by level (worked once, 2026-12-27).
- Load a drum kit on an imported MIDI track (it comes as a piano): instrument slot's list button, Drums > Drum Kit Designer > Stereo, or Sampler >
  Sampler (Multi-Sample) > Stereo; then the kit in the plug-in window's settings menu. In a long menu press the item by its exact name. Bypass
  the piano's effects. The Browser's search goes by similarity and did not find a kit by name. Worked once for each, 2026-12-27.
- An open plug-in window stays in front of the Tracks window: close it before an import.
- Export of one track as audio has no name field: the file gets the track's name. Press Export with AXPress, a click can get lost.
- Grouping tracks into stacks (one song, 2026-12-27, Logic 13.0.1; no script in the repo yet, worked by hand-made scripts on a throwaway copy first):
  - Select headers with Command-clicks, then Track > Create Track Stack… A summing stack may hold other summing stacks, closed ones too.
  - It sends its tracks to a new bus. Tracks that went to the user's own bus would skip it: first give that bus's aux a track (Mixer: Options >
    Create Tracks for Selected Channel Strips) and select it with them. Then their outputs stayed. Read every output back.
  - Close all stacks before dragging a header: a drop on an open stack puts the track inside and changes its output.
  - Row numbers change after every step: look tracks up by name. The Color window floats over the headers: close it before the next click.
  - Bounce twice before and once after. Samplers and drummers vary by themselves: here up to 0.15 dB per section and band.
- An open menu blocks AppleScript to Logic. Close it with Escape while Logic is in front.
- The bounce range follows the selected regions. Focus the tracks area, then deselect all.
- The Edit menu changes with the focused pane.
- Slot buttons are all named "open", "bypass" or "list": name the plug-in too.
- Third-party sliders take a jump to any value; Logic's own move one step per write. `plugin_params.py` handles both.
- A menu below the visible part of the Controls list does not open: scroll first. Moving a plug-in window over
  Accessibility reports success and does nothing.
- Plug-ins on unused tracks load only when clicked. Loading redraws the strip: look the slot up again.
- Logic shows some third-party switches as "On (Base Channel N)": go by the raw number.
- A number box in the inspector has no readable value while open. Read its control after Return.
- Logic shows a decimal comma here. A plug-in can be dual mono: read left and right.
- File > New closes a saved project by itself. A locked screen stops all control.
- Do not use these logic-pro-mcp calls: `bounce`, `insert_verified`, `set_eq_band_verified`, `logic_tracks select`.
  Details: `logic-pro-mcp-capabilities.md`.
