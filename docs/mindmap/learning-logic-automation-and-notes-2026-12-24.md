# Logic: volume automation and MIDI notes can be read, written and undone by script through the Event List (2026-12-24)

Mind map node `learning-logic-automation-and-notes-2026-12-24`.

Proven on a throwaway copy of [[song-too-familair]] v5c, Logic 13.0.1 (self-graded). Scripts in [[repo-logic-skills]]: `skills/logic-mix/scripts/automation.py`, `notes.py`, shared `event_list.py`. First done by hand-driven code in v5c on 2026-12-23, which was never saved into the skill; recovered from the session log on 2026-12-24 after the user pointed out it had been done.

**Can do:** raise, lower or silence a track's volume in one section (whole bars), and undo it, also after a run cut short. Change timing, length and loudness of MIDI notes. Read pan, send and plug-in automation with names.
**Cannot:** write pan or send automation, add notes, change pitch, or add the first volume point of a track (one menu command by the user).

**How Logic behaves**
- Track Automation Event List: Control-Command-E with the track selected. Volume is Fader, channel 1, number 7, values 0-127; 90 = 0.0 dB, 127 = +6.0. Full table measured: `references/volume-scale.json`.
- Each number acts on the strip at once: 3 solo, 7 volume, 8 balance, 9 mute, 10 pan. Passing 10 set LinnDrum hard left and undo did not restore it. Safe route: value 0, then count up 0 to 7.
- Only visible rows are filled in (AXVisibleRows, AXIndex); row elements die after each change; now and then a step is ignored. Increment moves 10, writing the value moves 1.
- A Delete key goes to the window with the keyboard: in the Mixer it offered to delete a channel strip. Check the focus first.
- After about 5 minutes without a key press the Mac locks and Logic shows no windows: run `caffeinate -d -i -u` during long runs.
- About 30 seconds per added point.

**Checked:** the saved v5c has the same pan, mute and solo on all 29 strips as before the 2026-12-23 session.
