## Driving Logic 13 by Accessibility, day 2: close the File menu, keep the screen awake, bus stems include their fader, loops must become real copies (2026-12-23) (learning-logic-live-driving-2026-12-23) [learning]
tags: music, logic-pro, accessibility, learning

Follows [[learning-logic-controls-view-ax]]. Logic 13.0.1, macOS 27.2, from [[song-too-familair]].

- **File menu items go stale.** Open the menu to refresh it, press Escape, confirm it is closed, then click. A menu left open swallows every key and click, and looks like a broken Save dialog.
- **Bounce end is not fixed.** The dialog offered bar 125, 128 and 144 on the same song as content changed. Read and set it every time; a wrong end adds long silence.
- **A locked screen stops all UI work.** With the user's consent run `caffeinate -d` for the job and stop it after.
- **Fresh Mixer:** faders are labelled `volumeFader`, so `logic_ax.py read` returns null; a reader using the strip's name text field worked.
- **Automated faders show the value at the playhead** (often -inf). Not a change.
- **Track export leaves out bus and aux effects,** but a bus with its own track exports a stem that already includes its inserts and fader: do not add its gain again.
- **Editing notes in a looped region changes every repeat.** Convert loops to regions first, then verify the copy.
- **Exact automation edits:** use the automation event list; add edge points at both ends so neighbours stay put. Retype values as whole steps; some decibel values cannot be reached.
- **`offline_read` on a saved project** gives every MIDI note while Logic is open: good for planning and for checking edits.
- **MicroShift and some drum effects render differently each bounce,** so compare against two renders of the same project, not against zero.
- **Performance:** a sluggish Logic had 20 GB held by an unrelated image model and nearly full swap. That is the likely cause, not proven.
- **Several sessions:** agree by message who has Logic, and say when it is free.


