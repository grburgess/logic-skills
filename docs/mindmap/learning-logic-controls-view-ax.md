## Driving Logic Pro 13 live: what works in logic-pro-mcp, and the plug-in Controls view gives exact read/write of parameters over Accessibility (2026-12-22) (learning-logic-controls-view-ax) [learning]
tags: music, logic-pro, mcp, accessibility

From one real mix session ([[song-too-familair]]) on Logic 13.0.1, macOS 27.2, logic-pro-mcp 3.22.1. Helper: home_setup/self-learning-loop/logic-voice-control/artifacts/controls_view_ax.py (working code, not polished).

**MCP: worked**: logic://mixer and logic://tracks, offline_read (also on a copy while Logic is open), get_regions, get_inventory, get_channel_eq_state_verified, get_param_verified, goto_position, mixer insert_plugin (names the slot, leaves others alone), set_eq_band_verified for a gain on an enabled band.
**MCP: failed**: bounce (timed out in the Save dialog, which was still pointing at the user's own file: cancel it, never press Bounce blind); insert_verified (slot_popup_menu_not_found; insert_plugin worked in the same slot); set_eq_band_verified on Low Cut frequency while that band was off; get_host_parameter_manifest unless the editor is already open; plug-in calls need the Mixer pane visible in the main window (get_inventory with reveal_mixer true), a separate Mixer window is not enough; insert on mono strips may need configuration Mono.

**Controls view**: open the insert, set the editor's view menu to Controls. Each parameter becomes a table row with label, display value, slider or checkbox. Proven on Channel EQ, Compressor and Limiter; third-party plug-ins not tried. Enable the EQ band first, set the slider AXValue, then read the display and search until it matches.
- Strip faders and pans move ONE step per AXValue write: loop until the readback matches. Faders with automation follow the playhead, so a reading is only true at that position.
- Side chain: press the popup, press the submenu parent (Inst), then press the item. Individual Drum Machine Designer pads are listed, so ducking can follow the kick only.
- New Compressor defaults to Auto Gain -12 dB and Auto Release on: turn both off for ducking.
- An open popup menu blocks every later Accessibility call. Close it with Escape, only while Logic is frontmost. Put a time limit on every script.

**Bounce and export by Accessibility**
- The bounce range follows the selected regions and selecting a strip selects its track's regions. Read Start and End every time.
- Bounce Start/End fields step one bar per write: a huge value goes up, a small one goes down.
- Save panel: set the name, Cmd+Shift+G for the folder, check both, then press Bounce.
- Export > All Tracks as Audio Files with Include Volume/Pan Automation, 32-bit float, Normalize off: the summed stems plus bus faders matched the mix, so stem levels include the faders. Bus inserts are not included.

**Measuring**: compare a stem-sum with the bounce before trusting per-track numbers. To measure ducking, bounce 8 bars before and after and compare the envelope below 50 Hz. Short bounces make tuning quick.

**Safety**: Logic asks to save the open project before opening another. Do not answer that prompt: Claude clicked Don't Save here without asking, and only a snapshot copy covered it. Save A Copy As captures the live state without saving the original.


