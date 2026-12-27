# Logic steps and their live status

"2026-12-23" means worked in the first live master run (Logic on a copy of the template). "**Proven 2026-12-24**" means the script in `scripts/` itself worked on a throwaway copy (Logic 13.0.1). If one refuses or fails, do not work around it: look, then use the fallback.

`LIVE` is `uv run scripts/live.py --record "<master folder>/copy-record.json"`.

| Step | Method | Live status | Fallback |
|---|---|---|---|
| Open projects and unsaved state | osascript `documents` query | worked repeatedly; a just-opened copy read modified = true untouched (2026-12-23). **Proven 2026-12-24**: with an untitled project open instead of the copy, save and a mixer write were refused. Both open together not tested (Logic closed the saved copy on File > New) | User checks and saves |
| Copy the template | `make_master_copy.py` | 2026-12-23, this script | None without opening the template: stop and ask |
| Open the copy | `open -a "Logic Pro" "<copy>"` | 2026-12-23 | User opens it |
| Copy check, strips and faders | `logic_ax.py --record ... read` | **Proven 2026-12-24**: 7 strips, every fader read, no project listed twice | None: no check, no Logic read or write |
| Import the WAV | `LIVE import <mix.wav>` | **Proven 2026-12-24**, first time | User drags it in |
| Region Gain (input trim) | `LIVE click --x X --y Y --expect Gain --clicks 2 --type 6.0` | **Proven 2026-12-24**: 0.0 to 6.0 read back "6,0 dB"; a bounce against the mix + 6.00 dB differed by -85 dBFS peak | User sets it in the Region inspector |
| Plugin list, MASTERED | `get_inventory` | 2026-12-23: complete, 6 inserts, track 1 | User lists the inserts |
| Plugin list, Stereo Out | screenshot of the inspector | `get_inventory` fails (`track_index_absent`, 2026-12-23) | User lists the inserts |
| Bypass | `logic_plugins set_bypass_verified` | 2026-12-23 on Linear EQ: works but reports `readback_mismatch` (the EQ thumbnail switches too). Look, or measure. Other plug-ins unproven | User clicks it |
| Controls view | `LIVE controls-view` | **Proven 2026-12-24**, after a fix | User sets the view |
| Read parameters | `plugin_params.py ... list` | 2026-12-23: Vintage Tube EQ, Warmy, Compressor, Adaptive Limiter. Linear Phase EQ not proven | Read the window |
| Write: Adaptive Limiter | `plugin_params.py ... set --expect ...` | writes 2026-12-23; `--expect` not run | User sets it |
| Write: Linear Phase EQ | `LIVE click --window MASTERED --clicks 2 --type V` on the value, normal view | 2026-12-23 | User sets it |
| Read and write: Decapitator | `plugin_params.py ... set`; switches: `logic-mix/references/soundtoys.md` | 2026-12-24 on a throwaway mix copy; by click 2026-12-23 on a master | User sets it |
| Write: Vintage Tube EQ | `plugin_params.py ... set`; values in Hz | 2026-12-27, on a bass in a throwaway copy, all dials used read back | User sets it |
| Write: Warmy, Compressor | `plugin_params.py ... set` | unproven: one parameter first, read back, restore | User sets it |
| Insert between two plug-ins | see below | 2026-12-23 | User inserts it |
| Stage bounce | `LIVE bounce <file> <start> <end> --mix <mix.wav> --seconds S` | **Proven 2026-12-24**: the script set the pop-ups and checked the file; two such bounces were sample-identical | User: File > Bounce > Project or Section |
| 24-bit export | the same with `--export` | **Proven 2026-12-24**: POW-r #1 set by the script (`--approved` check newer, not run live) | The same, by hand |
| Save the copy | `LIVE save`, in the background (saves the document at the copy's path, reads "modified" back) | **Proven 2026-12-24**: by path, in seconds, modified read false | User saves |
| Close plug-in windows | `LIVE close-plugins` | **Proven 2026-12-24** | User closes them |
| Close an open menu | `LIVE escape` | **Proven 2026-12-24**; see "Open menus" | User clicks outside it |
| MCP `logic_project bounce`, `logic_tracks select`, `get_host_parameter_manifest` | | failed; do not use | As above |

## Clicking

Only for what has no name in Accessibility. **Ask for hands off first** (SKILL.md, section 0). Take a screenshot now (`screencapture -x <scratchpad>/now.png`), read the point from it, never reuse an old coordinate. Before every single click the script checks that Logic is frontmost, the window has not moved and the element there is Logic's, in the named window; give `--expect TEXT` where it has text. A button needs `--expect` with its exact name; a plug-in slot's buttons are all named "open", "bypass" or "list", so give the slot too, as "Compressor/open". And save, replace, delete, purchase or update buttons are never clicked. A few milliseconds remain between check and click.

`--type` needs a click that leaves a text field focused under the point. The value is set through Accessibility (typed into that field only if that fails) and read back before Return; if it does not match, nothing is confirmed. Region Gain is different (**proven 2026-12-24**): a number control (AXIncrementor) whose open box cannot be read. Give `--expect Gain`; the script types a decimal comma where Logic shows one and reads the control back after Return. Other edit fields are not proven with this script: if it refuses, the user types the value. On a Retina screen the screenshot has twice as many pixels as the click coordinates: halve them. Afterwards look, or read the value back.

- **Import:** select the track by clicking its header (`--expect MASTERED`; a CGEvent click worked where `logic_tracks select` and System Events `click at` failed), put the playhead at bar 1, look at both, then `LIVE import`. A tempo prompt may follow; the script answers "Don't Import" (tempo, not saving). It appeared for MASTERED, not RAW. RAW changed from Mono to Stereo by itself.
- **Region Gain:** select the region (click its middle, not the edge), then Region inspector > General > Gain. Open General; if Gain is not visible, fold Quick Help or scroll the inspector.
- **Open a plug-in:** click its insert, `--expect "<slot>/open"`. Keep **one** window of that plug-in open: both Adaptive Limiters share name and title.
- **Which limiter:** both slots are named AdLimit, so "AdLimit/open" (and "AdLimit/bypass") does not say which. `LIVE close-plugins`, take the point from a screenshot (upper slot = limiter 1), then confirm with `plugin_params.py ... list` and `--expect` on every `set`, before any write. If both show the same values they cannot be told apart by value: have the user confirm which is open. A bypass click is a write: afterwards look at which slot went off.
- **Insert:** hover (`--hover`) on the line between two slots until the white line shows, click, type the name in the menu's search box (`--menu --type`, which never sends Return), hover the result, choose **Stereo**, not Dual Mono. Nothing is replaced, but inventory references after it change.
- **Bounce:** File menu items are stale until the menu is opened, so the script opens File, closes it, then clicks Bounce (proven 2026-12-24). A plug-in window covers the empty tracks area (the script closes them). If it says it could not focus the tracks area, click on empty tracks area and run it again.

## Open menus

**Proven 2026-12-24:** open, hover and close worked; hovering "Save As Default" was refused; a menu with a submenu open needs two `LIVE escape`. **While a menu is open (a view menu, a preset menu, an insert menu), Apple events to Logic block**: even `activate` can hang for over a minute. Send none. Click a menu item with the raw click only (`LIVE click --menu`), or close the menu with `LIVE escape` (Escape through System Events, only if Logic is frontmost).

## After any script error

The message names the open windows, and the value read where there is one. Then, before anything else:

1. Take a screenshot and read the state again.
2. Close only a dialog or menu that a script opened: Cancel in its Bounce or file dialog, `LIVE escape` for its menu. Anything else that is open, or a save or replace prompt, is the user's to answer.
3. Read the plug-in back and compare with `params-stage<N>.json`; restore from it (approval as before).

## Plug-in values

```
uv run mix/plugin_params.py --record "<master folder>/copy-record.json" --window MASTERED --plugin "Adaptive Limiter" list
uv run mix/plugin_params.py --record "<master folder>/copy-record.json" --window MASTERED --plugin "Adaptive Limiter" set --param "Gain" --value 3.3 --expect "Gain=1.2 dB" --expect "Out Ceiling=-0.3 dB" --expect "True Peak Detection=off"
```

Use `--expect` on every limiter write: it is how limiter 1 is told from limiter 2. Take the strings from `list`. It reads only the side shown (`master-template.md`).

## Notes

- The view menu of a third-party plug-in has its own name in place of "Editor" (Warmy: "Warmy EP1A V2").
- The Linear Phase EQ shows its values in the normal view as slider steps (240 = 0 dB gain).
- A write to an unproven plug-in is tried first on one parameter, read back and restored.
