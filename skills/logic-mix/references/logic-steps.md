# Logic steps and their live status

From the sessions of 2026-12-22. "Worked live" describes the method. "Test copy" means `logic_ax.py`, `plugin_params.py` or `bounce.applescript` itself, worked live 2026-12-22 on a test copy (Logic 13.0.1, 28 strips); what is not listed for them is unproven. "Handover" means: worked live in another session, reported in the handover.

| Step | Method | Live status | Manual fallback |
|---|---|---|---|
| List open projects and unsaved state | osascript `documents` query | worked live repeatedly, 2026-12-22; a just-opened copy read modified = true before any change, so there true does not prove user edits (any other project: true means stop) | User checks each open project and saves it |
| Dialog check | `logic_system dialog_state` | failed (2 of 3 calls) | User looks at the screen |
| Make the copy | AppleScript Save A Copy As (no script here) | worked live | File > Save A Copy As |
| Read saved faders and pans | `logic_project offline_read` | worked live | User reads the mixer |
| Plugin list | `logic_plugins get_inventory` | worked live (8 of 15 complete) | User lists the inserts |
| Channel EQ read | `get_channel_eq_state_verified` | worked live (4 of 5) | User reads the plugin |
| Other parameter read | `get_param_verified` | worked live (2 of 2) | Channel strip setting or screenshot |
| Show the mixer | `logic_navigate toggle_view` | failed | Window > Open Mixer |
| Fader write | Python Accessibility (`logic_ax.py`) | test copy: 4 of 4 and their undo, about 1 s each; moves one step per write (handover) | User drags the fader to the value |
| Pan write | Python Accessibility (`logic_ax.py`) | test copy: 2 of 2 on "pan" (Balance) strips, direction and figure matching (-20 reads -20), 1 of 1 on "stereo pan" (Stereo Pan); moves one step per write (handover) | User sets the knob |
| Mute, current fader and pan read | `logic_ax.py read` | test copy: all 28 strips read; guard accepted the copy; mute reads on/off; prints `pan_mode` | User reads the mixer |
| Solo read | `logic_ax.py read` | unproven | User reads the mixer |
| Duplicate strip name without `--track` | `logic_ax.py set` | test copy: refused | Add `--track N` |
| Mute write | `logic_ax.py set --mute` | test copy: on and off worked | User clicks M |
| Stereo Out fader read | `logic_ax.py read` | test copy: read (-8.4 dB) | User reads the fader |
| Stereo Out trim | `logic_ax.py set --name "Stereo Out"` | test copy 2026-12-27: 0.0 to -9.6 dB, asked -9.5 (nearest step), read back; the bounce was 9.60 dB lower and otherwise the same | User drags the Stereo Out fader |
| Fader, pan, mute | MCP `set_volume`, `set_pan`, `set_master_volume`, `logic_tracks` | unproven, never tried; do not use | As above |
| EQ band write | `set_eq_band_verified` | failed (3 of 4 calls; 1 worked); do not use | User sets the band |
| Parameter read and write: Channel EQ, Compressor, Limiter | Controls view over Accessibility (`plugin_params.py`) | test copy, Channel EQ: list; gain, frequency and on/off writes 3 of 3 with exact undo, no other parameter changed; window detection confirmed. Compressor and Limiter: not run with this script (worked live in another session, handover) | User reads and sets the plug-in |
| Open a plug-in and set its view to Controls | `inserts.py open`, then `live.py controls-view --window STRIP` (logic-master) | throwaway copy 2026-12-24: 5 Soundtoys on 3 strips; wrong name refused; the "Plug-ins load as needed" notice closed by the script, but the retry in the same run is newer and not seen live | User does it |
| Plug-in names on every strip | `inserts.py list` | throwaway copy 2026-12-24: all 19 strips. A loaded name is cut to 10 letters | User lists the inserts |
| Third-party parameters | `plugin_params.py` | throwaway copy 2026-12-24: Decapitator, EchoBoy, Radiator, SuperPlate read and written; EffectRack read only, contents not visible (`soundtoys.md`). Warmy read 2026-12-23 | User sets them by hand |
| Volume automation: read, change one section, undo | `automation.py` | throwaway copy 2026-12-24: 2 tracks, 3 plans, all read back and undone exactly. Test copy 2026-12-27: 2 sections on a track that had no automation, right in the bounce. Pan, sends and plug-in automation are read only | User draws it: give track, bars and values |
| MIDI notes: timing, length, loudness | `notes.py` | throwaway copy 2026-12-24: 2 of 2 and undone. Pitch, new notes and deleting are not offered | User edits them in the Piano Roll |
| Insert a plug-in | `logic_mixer insert_plugin` after `get_inventory` with `reveal_mixer` | worked live (5 of 7; also handover) | User inserts it |
| Insert a plug-in | `insert_verified` | failed; do not use | User inserts it |
| New, duplicate, rename track; arm; monitoring; output; plug-in | `intern.py` (rename, duplicate and plug-ins through its own logic-pro-mcp 3.22.1 process, the rest through Logic's own buttons and menus; all read back through `logic_ax.py`) | live 2026-12-24. Duplicating keeps input, output and plug-ins, also Soundtoys and UAD. A new track goes below the selected one, outside its stack. Strips out of view show old names and placeholders, so the script scrolls to them. The main window must be in front for the server to see the Mixer. An open menu blocks Logic. Arming fails with an alert if the audio device lacks that input | User does it |
| Close a stuck popup menu | Escape, Logic frontmost | worked live in another session, reported in the handover | Click outside the menu |
| Bounce | MCP `logic_project bounce` | failed, never completed (handover: timed out in the Save dialog, pointing at the user's own WAV); do not use | File > Bounce > Project or Section |
| Bounce | AppleScript (`bounce.applescript`) | test copy: full bounce, bars 1 to 125, 32-bit float stereo, passed `check_delivery.py`; cancelled on a wrong range (61 to 125). 2026-12-27, another test copy: 4 bounces with the newer File menu order. It stops when the metronome is on ("off" read live; "on" not tried live). Audio tail added about 61 s of near silence. Range follows selected regions; clearing them needs tracks-area focus, else the script stops | File > Bounce > Project or Section: click the tracks area, Edit > Select > Deselect All; read Start and End, normalise off, audio tail on, check name and folder |
| Export tracks | AppleScript export (no script here) | worked live; faders included, bus inserts not (handover) | File > Export > All Tracks as Audio Files, Include Volume/Pan Automation on, Normalize off, Bypass Effect Plug-ins off |
| Solo a group, read back and restore | `group_solo.py` | worked live 2026-12-23 in scratch form (four groups, all restored); the cleaned copy is not run against Logic | User solos, then unsolos |
| Bounce a soloed group | `group_bounce.applescript` | worked live 2026-12-23 in scratch form; the cleaned copy is compiled only; 44.1 kHz only | User bounces with the group soloed |
| Load WAV into master session | none | no MCP audio import | User drags it in |

## Notes

- A bus that has its own track exports as a stem that already includes its inserts and fader. Do not add that fader's gain again (`phase.py --gain`, review `gains_db`).
- Known fault in `logic_ax.py`: on a freshly opened project the faders are labelled `volumeFader`, so `read` gives null for them. Do not take null as a value; ask the user to read the fader, or use `group_solo.py read`, which accepts both labels.
- A metronome that is on goes into the bounce (2026-12-27: 25 dB under the music, nothing said so). With no effects in the project, compare round 0 with the sum of the stems: it should leave nothing.
- Logic shows a window title with or without ".logicx". Every window check must accept both (2026-12-27: three scripts and the event list tools knew only one).
- File > Import > Audio File takes one file at a time, puts it on the selected track at the playhead and does not rename the track.
- Project names often differ from song titles. The catalogue is also mindmap node `music-catalog`.
- Mono strips may need the Mono configuration when a plug-in is inserted.
- An open popup menu blocks every later call: close it with Escape while Logic is frontmost.
- The bounce range follows the selected regions, and selecting a strip selects its regions. `bounce.applescript` first clears the selection, or stops.
- A captured value for an automated fader is only a snapshot at the playhead position, so it is not an undo value. `automation.py undo` puts back what it wrote. Before drawing automation by hand, the user saves a backup with File > Save A Copy As.
- In the event list each number acts on the strip at once: 3 solo, 7 volume, 8 balance, 9 mute, 10 pan. A new point that passed 10 set a track hard left, and undo did not bring the pan back. `automation.py` never goes past 7 and checks the strip.
- A Delete key goes to the window that has the keyboard. In the Mixer it offers to delete channel strips: check the focus first, as `event_list.py` does.
- The Mac locks itself after a few minutes without a key press, and Logic then shows no windows to a script. Before a long run: `caffeinate -d -i -u -t 3600 &`, and stop it afterwards.
