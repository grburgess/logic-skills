-- Import a WAV onto the selected track at the playhead. Run it through live.py, which does the copy check first.
-- Proven live 2026-12-24 (Logic 13.0.1).
--
-- osascript import_audio.applescript <project> <file.wav>
--
-- Before it: select the track, put the playhead at bar 1, and look at the screen to see both.
-- This script never answers a save or replace prompt; it stops and leaves it for the user.

on run argv
	if (count of argv) is not 2 then error "usage: import_audio.applescript <project> <file.wav>"
	set {projectName, wavPath} to argv
	if projectName does not contain " - master v" then error "not marked as a master copy: " & projectName
	if wavPath does not end with ".wav" then error "not a .wav: " & wavPath
	do shell script "test -f " & quoted form of wavPath

	with timeout of 30 seconds
	tell application "System Events" to tell process "Logic Pro"
		set frontmost to true
		delay 0.5
		my stopOnPrompt()
		set trackWindows to name of (windows whose name ends with "- Tracks")
		if (count of trackWindows) is not 1 then error "expected one Tracks window"
		if item 1 of trackWindows is not (projectName & " - Tracks") and item 1 of trackWindows is not (projectName & ".logicx - Tracks") then error "front project is " & item 1 of trackWindows
		if my importButton() is not missing value then error "a file dialog is already open; nothing done. Open: " & my openNames()

		my mustBeFront()
		click (first menu item of menu 1 of menu item "Import" of menu 1 of menu bar item "File" of menu bar 1 whose name starts with "Audio File")
		delay 2
		if my importButton() is missing value then error "no Import dialog; nothing typed. Open: " & my openNames()
		set dialogName to name of window 1 as text
		my mustHaveWindow(dialogName)
		keystroke "g" using {command down, shift down}
		delay 1.5
		if not (exists sheet 1 of window 1) then error "no Go to Folder sheet; nothing typed. Open: " & my openNames()
		set value of text field 1 of sheet 1 of window 1 to wavPath
		delay 1
		my mustHaveField(wavPath)
		key code 36
		delay 2
		if exists sheet 1 of window 1 then error "the Go to Folder sheet did not close; dialog left open"

		-- press the dialog's own button; no Return into a dialog
		set importIt to my importButton()
		if importIt is missing value then error "the Import dialog is gone; nothing confirmed. Open: " & my openNames()
		my mustBeFront()
		click importIt
		delay 3

		-- a tempo prompt may follow; its button has a curly apostrophe
		set declineTitle to "Don" & (character id 8217) & "t Import"
		repeat with w in windows
			if exists button declineTitle of w then
				click button declineTitle of w
				delay 1
				exit repeat
			end if
		end repeat
		my stopOnPrompt()
	end tell
	end timeout
	return "import sent: look that the region is on the track at bar 1"
end run

-- the file dialog is window 1 with a Cancel button and an Import or Open button
on importButton()
	tell application "System Events" to tell process "Logic Pro"
		if not (exists window 1) then return missing value
		set places to {window 1}
		if exists splitter group 1 of window 1 then set end of places to splitter group 1 of window 1
		repeat with place in places
			if exists button "Cancel" of place then
				if exists button "Import" of place then return button "Import" of place
				if exists button "Open" of place then return button "Open" of place
			end if
		end repeat
		return missing value
	end tell
end importButton

on stopOnPrompt()
	tell application "System Events" to tell process "Logic Pro"
		repeat with w in windows
			set texts to {}
			try
				set texts to value of static texts of w
			end try
			try
				repeat with s in sheets of w
					set texts to texts & (value of static texts of s)
				end repeat
			end try
			repeat with t in texts
				set t to contents of t
				if class of t is text then
					if t contains "want to save" or t contains "already exists" then error "stopped at a prompt, answer it yourself: " & t
				end if
			end repeat
		end repeat
	end tell
end stopOnPrompt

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
