## Logic's Edit menu follows the focused pane: focus the tracks area before Select > Deselect All, or the bounce range silently stays on the selected regions (2026-12-22) (learning-logic-edit-menu-follows-focus) [learning]
tags: logic-pro, accessibility

Seen live on Logic 13.0.1. With the mixer pane focused, the Edit menu has no `Select` submenu, so a scripted Deselect All inside a `try` failed silently and the Bounce dialog offered bars 61-125 instead of 1-125. Fix: set AXFocused on the settable inner `Tracks` group of the Tracks window, and stop if the submenu is still missing. Also: the pan slider is described as `pan` or, on Stereo Pan strips, `stereo pan`; look for both. Include Audio Tail added about 61 s of near silence on [[song-too-familair]].


