-- Set the one open plug-in window of this title to Controls view. Run it through live.py (copy check first).
-- Proven live 2026-12-24 (Logic 13.0.1).
-- A view menu left open blocks Logic, so every menu that is not the view menu is closed with Escape.
--
-- osascript controls_view.applescript <window title>

on run argv
	if (count of argv) is not 1 then error "usage: controls_view.applescript <window title>"
	set windowTitle to item 1 of argv
	with timeout of 20 seconds
		tell application "System Events" to tell process "Logic Pro"
			set frontmost to true
			delay 0.5
			if (count of (windows whose name is windowTitle)) is not 1 then error "need exactly one window titled " & windowTitle
			set w to window windowTitle
			repeat with e in (UI elements of w)
				-- only a menu button can be the view menu
				if (role of e) is "AXMenuButton" then
					set d to ""
					try
						set d to (description of e as text) & "|" & (value of e as text)
					end try
					if d contains "Controls" then return "already Controls"
					if d contains "%" or d contains "view" or d contains "Editor" then
						my mustBeFront()
						click e
						delay 0.6
						if exists menu 1 of e then
							if exists menu item "Controls" of menu 1 of e then
								click menu item "Controls" of menu 1 of e
								return "Controls set"
							end if
							-- this script opened the menu, so it closes it
							my mustBeFront()
							key code 53
						end if
					end if
				end if
			end repeat
		end tell
	end timeout
	error "view menu not found; set it by hand"
end run

on openNames()
	tell application "System Events" to tell process "Logic Pro"
		set names to {}
		repeat with w in windows
			set n to name of w as text
			if exists sheet 1 of w then set n to n & " (with a sheet)"
			set end of names to n
		end repeat
		set AppleScript's text item delimiters to ", "
		set out to names as text
		set AppleScript's text item delimiters to ""
		return out
	end tell
end openNames

-- a keystroke goes to whatever is in front: check immediately before every one
on mustBeFront()
	tell application "System Events" to tell process "Logic Pro"
		if frontmost is false then error "Logic is not frontmost; nothing typed. Open: " & my openNames()
	end tell
end mustBeFront

on mustHaveWindow(windowName)
	my mustBeFront()
	tell application "System Events" to tell process "Logic Pro"
		if (name of (value of attribute "AXFocusedWindow") as text) is not windowName then error "the dialog is not in front; nothing typed. Open: " & my openNames()
	end tell
end mustHaveWindow

on mustHaveField(wanted)
	my mustBeFront()
	tell application "System Events" to tell process "Logic Pro"
		set f to value of attribute "AXFocusedUIElement"
		if (role of f) is not "AXTextField" then error "no text field has focus; no Return. Open: " & my openNames()
		if (value of f as text) is not wanted then error "the focused field reads " & (value of f as text) & "; no Return. Open: " & my openNames()
	end tell
end mustHaveField
