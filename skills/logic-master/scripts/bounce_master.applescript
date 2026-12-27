-- Bounce the open master copy. Run it through live.py, which does the copy check first.
-- Proven live 2026-12-24 (Logic 13.0.1): 32-bit twice and the 24-bit POW-r #1 export, the pop-ups set and read
-- back by this script, with the File menu opened, closed and then clicked.
--
-- osascript bounce_master.applescript <project> <folder> <file.wav> <startBar> <endBar> <bitDepth> <dithering>
-- bitDepth is what is typed in the pop-up ("32" or "24"), dithering "None" or "POW-r #1".
-- This script never answers a save or replace prompt; it stops and leaves it for the user.

on run argv
	if (count of argv) is not 7 then error "usage: bounce_master.applescript <project> <folder> <file.wav> <startBar> <endBar> <bitDepth> <dithering>"
	set {projectName, outDir, fileName, startBar, endBar, bitDepth, dithering} to argv
	if projectName ends with ".logicx" then set projectName to text 1 thru -8 of projectName
	if projectName does not contain " - master v" then error "not marked as a master copy: " & projectName
	if fileName does not end with ".wav" then error "file name must end in .wav"
	set outPath to outDir & "/" & fileName
	do shell script "test -d " & quoted form of outDir
	do shell script "test ! -e " & quoted form of outPath

	with timeout of 30 seconds
	tell application "System Events" to tell process "Logic Pro"
		set frontmost to true
		delay 0.5
		my stopOnPrompt()
		set trackWindows to name of (windows whose name ends with "- Tracks")
		if (count of trackWindows) is not 1 then error "expected one Tracks window"
		-- a master window title had no ".logicx" live; a mix window had it
		if item 1 of trackWindows is not (projectName & " - Tracks") and item 1 of trackWindows is not (projectName & ".logicx - Tracks") then error "front project is " & item 1 of trackWindows
		set metronome to my metronomeState()
		if metronome is "on" then error "the metronome is on and its click would be in the file: switch it off (K), then bounce; nothing bounced"

		-- a region selection limits the bounce range
		-- the Edit menu follows the focused pane: "Select" is there only when the tracks area has focus
		set trackWindow to first window whose name ends with "- Tracks"
		perform action "AXRaise" of trackWindow
		delay 0.5
		repeat with outer in (groups of trackWindow whose description is "Tracks")
			repeat with inner in (groups of outer whose description is "Tracks")
				try
					set value of attribute "AXFocused" of inner to true
				end try
			end repeat
		end repeat
		delay 0.5
		set editMenu to menu 1 of menu bar item "Edit" of menu bar 1
		if not (exists menu item "Select" of editMenu) then error "could not focus the tracks area to clear the selection; nothing bounced"
		click menu item "Deselect All" of menu 1 of menu item "Select" of editMenu
		delay 0.6
		-- File menu items go stale until the menu is opened: a click on a stale one does nothing (seen 2026-12-24).
		-- Open it, close it again, then click: left open it covers the dialog's pop-ups, and one Escape
		-- afterwards closes the dialog too.
		set fileMenu to menu bar item "File" of menu bar 1
		my mustBeFront()
		click fileMenu
		delay 0.7
		if value of attribute "AXSelected" of fileMenu is true then
			my mustBeFront()
			key code 53
			delay 0.5
		end if
		if value of attribute "AXSelected" of fileMenu is true then error "the File menu is still open; nothing bounced"
		click (first menu item of menu 1 of menu item "Bounce" of menu 1 of fileMenu whose name starts with "Project or Section")
		repeat 20 times
			if exists (first window whose name starts with "Bounce") then exit repeat
			delay 0.5
		end repeat
		if not (exists (first window whose name starts with "Bounce")) then
			error "the Bounce dialog did not open; nothing bounced. Open: " & my openNames()
		end if
		delay 0.5
		my stopOnPrompt()

		set bounceWindow to first window whose name starts with "Bounce"
		if name of bounceWindow does not contain projectName then error "bounce dialog is for another project: " & name of bounceWindow
		set bars to {}
		repeat with g in groups of bounceWindow
			try
				set v to (value of g) as text
				if v starts with tab then
					set AppleScript's text item delimiters to tab
					set end of bars to text item 2 of v
					set AppleScript's text item delimiters to ""
				end if
			end try
		end repeat
		set normalizeValue to value of pop up button "Normalize:" of bounceWindow
		set tailValue to value of checkbox "Include Audio Tail" of bounceWindow
		if bars is not {startBar, endBar} or normalizeValue is not "Off" or tailValue is not 1 then
			click button "Cancel" of bounceWindow
			set AppleScript's text item delimiters to " to "
			set found to bars as text
			set AppleScript's text item delimiters to ""
			error "cancelled. dialog has bars " & found & ", normalize " & normalizeValue & ", audio tail " & tailValue
		end if
		-- dithering is only live while the depth is not float, so the order depends on the target
		if bitDepth is "32" then
			my choose(bounceWindow, "dithering", dithering)
			my choose(bounceWindow, "depth", bitDepth)
		else
			my choose(bounceWindow, "depth", bitDepth)
			my choose(bounceWindow, "dithering", dithering)
		end if

		click button "OK" of bounceWindow
		delay 2
		my stopOnPrompt()

		if not (exists splitter group 1 of window 1) then error "no Save dialog; nothing typed. Open: " & my openNames()
		set saveName to name of window 1 as text
		set sg to splitter group 1 of window 1
		if not (exists (first text field of sg whose name is "Save As:")) then error "no Save dialog; nothing typed. Open: " & my openNames()
		set value of (first text field of sg whose name is "Save As:") to fileName
		delay 0.5
		my mustHaveWindow(saveName)
		keystroke "g" using {command down, shift down}
		delay 1.5
		if not (exists sheet 1 of window 1) then error "no Go to Folder sheet; nothing typed. Open: " & my openNames()
		set value of text field 1 of sheet 1 of window 1 to outDir
		delay 1
		my mustHaveField(outDir)
		key code 36
		delay 2
		if exists sheet 1 of window 1 then error "the Go to Folder sheet did not close; dialog left open"
		set sg to splitter group 1 of window 1
		if value of (first text field of sg whose name is "Save As:") is not fileName then error "file name did not take; dialog left open"
		set folderName to do shell script "basename " & quoted form of outDir
		if (value of pop up buttons of sg) does not contain folderName then error "folder did not take; dialog left open"

		-- the click does not return until the bounce ends, so do not wait for it
		ignoring application responses
			click button "Bounce" of sg
		end ignoring
		delay 3
		my stopOnPrompt()
	end tell
	end timeout
	return "bounce started: " & outPath & " (wait until the file stops growing; metronome " & metronome & ")"
end run

-- "on", "off", or "unknown" when the control bar does not show the button. A click that is on goes into the bounced file.
on metronomeState()
	tell application "System Events" to tell process "Logic Pro"
		set trackWindow to first window whose name ends with "- Tracks"
		repeat with bar in toolbars of trackWindow
			repeat with g in groups of bar
				if exists (first checkbox of g whose description is "Metronome") then
					if (value of (first checkbox of g whose description is "Metronome") as text) is "1" then return "on"
					return "off"
				end if
			end repeat
		end repeat
	end tell
	return "unknown"
end metronomeState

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

-- Set the Bit Depth or Dithering pop-up through its menu, then read it back. Nothing is typed.
-- A mouse click on the dithering item did not stick (2026-12-23); pressing the menu item worked (2026-12-24).
on choose(bounceWindow, kind, wanted)
	tell application "System Events" to tell process "Logic Pro"
		set target to my formatPopUp(bounceWindow, kind)
		if (value of target as text) does not start with wanted then
			my mustBeFront()
			click target
			delay 0.6
			if not (exists menu 1 of target) then
				error "the " & kind & " menu did not open; set it by hand. Open: " & my openNames()
			end if
			if not (exists (first menu item of menu 1 of target whose name starts with wanted)) then
				-- this script opened the menu, so it closes it
				my mustBeFront()
				key code 53
				error "no " & wanted & " in the " & kind & " menu; dialog left open"
			end if
			click (first menu item of menu 1 of target whose name starts with wanted)
			delay 0.8
		end if
		set found to value of my formatPopUp(bounceWindow, kind) as text
		if found does not start with wanted then
			click button "Cancel" of bounceWindow
			error "cancelled. " & kind & " reads " & found & ", wanted " & wanted
		end if
	end tell
end choose

on formatPopUp(bounceWindow, kind)
	tell application "System Events" to tell process "Logic Pro"
		set matches to {}
		repeat with g in groups of bounceWindow
			repeat with p in pop up buttons of g
				set v to (value of p) as text
				if kind is "depth" then
					if v ends with "-bit" or v ends with "float" then set end of matches to contents of p
				else
					if v is "None" or v starts with "POW-r" or v starts with "UV22" then set end of matches to contents of p
				end if
			end repeat
		end repeat
		if (count of matches) is not 1 then
			click button "Cancel" of bounceWindow
			error "cancelled. found " & (count of matches) & " " & kind & " pop-ups; set it by hand"
		end if
		return item 1 of matches
	end tell
end formatPopUp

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
