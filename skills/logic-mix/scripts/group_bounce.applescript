-- Bounce what is currently soloed, for a group check. Worked live 2026-12-23 in scratch form;
-- this cleaned copy has not been run against Logic.
--
-- osascript group_bounce.applescript <project> <folder> <file.wav> <startBar> <endBar>
--
-- Differs from bounce.applescript: cancels unless the dialog shows Interleaved, WAVE, 32-bit float, 44.1 kHz, Offline,
-- no normalise and audio tail on. It only takes 44.1 kHz projects.
-- This script never answers a save or replace prompt; it stops and leaves it for the user.

on run argv
	if (count of argv) is not 5 then error "usage: group_bounce.applescript <project> <folder> <file.wav> <startBar> <endBar>"
	set {projectName, outDir, fileName, startBar, endBar} to argv
	if projectName ends with ".logicx" then set projectName to text 1 thru -8 of projectName
	if projectName does not contain "copy" and projectName does not contain "mix v" and projectName does not start with "throwaway - " then error "not marked as a copy: " & projectName
	if fileName does not end with ".wav" then error "file name must end in .wav"
	if outDir contains "/Music/Logic" then error "bounces go to ~/logic-work, not the Logic folder: " & outDir
	set outPath to outDir & "/" & fileName
	do shell script "test -d " & quoted form of outDir
	do shell script "test ! -e " & quoted form of outPath

	tell application "System Events" to tell process "Logic Pro"
		set frontmost to true
		delay 0.5
		my stopOnPrompt()
		set trackWindows to name of (windows whose name ends with "- Tracks")
		if (count of trackWindows) is not 1 then error "expected one Tracks window"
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
		-- File menu items go stale until the menu is opened: a click on a stale one does nothing. Open it, close it
		-- again, then click: left open it covers the dialog's pop-ups, and one Escape afterwards closes the dialog
		-- too. Proven live 2026-12-24 in logic-master's bounce_master.applescript only, not run in this script.
		set fileMenu to menu bar item "File" of menu bar 1
		if frontmost is false then error "Logic is not frontmost"
		click fileMenu
		delay 0.7
		if value of attribute "AXSelected" of fileMenu is true then
			if frontmost is false then error "Logic is not frontmost"
			key code 53
			delay 0.5
		end if
		if value of attribute "AXSelected" of fileMenu is true then error "the File menu is still open; nothing bounced"
		click (first menu item of menu 1 of menu item "Bounce" of menu 1 of fileMenu whose name starts with "Project or Section")
		repeat 20 times
			if exists (first window whose name starts with "Bounce") then exit repeat
			delay 0.5
		end repeat
		if not (exists (first window whose name starts with "Bounce")) then error "the Bounce dialog did not open; nothing bounced"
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
		set formatValues to {}
		repeat with g in groups of bounceWindow
			repeat with p in pop up buttons of g
				set end of formatValues to (value of p) as text
			end repeat
		end repeat
		repeat with wanted in {"Interleaved", "WAVE", "None", "44.1 kHz", "32-bit float"}
			if formatValues does not contain (contents of wanted) then
				click button "Cancel" of bounceWindow
				error "cancelled. dialog lacks " & wanted
			end if
		end repeat
		set topValues to value of pop up buttons of bounceWindow
		if topValues does not contain "Offline" then
			click button "Cancel" of bounceWindow
			error "cancelled. mode is not Offline"
		end if
		if value of checkbox "Include Audio Tail" of bounceWindow is 0 then click checkbox "Include Audio Tail" of bounceWindow
		delay 0.4
		set tailValue to value of checkbox "Include Audio Tail" of bounceWindow
		if bars is not {startBar, endBar} or normalizeValue is not "Off" or tailValue is not 1 then
			click button "Cancel" of bounceWindow
			set AppleScript's text item delimiters to " to "
			set found to bars as text
			set AppleScript's text item delimiters to ""
			error "cancelled. dialog has bars " & found & ", normalize " & normalizeValue & ", audio tail " & tailValue
		end if
		click button "OK" of bounceWindow
		delay 2
		my stopOnPrompt()

		set sg to splitter group 1 of window 1
		set value of (first text field of sg whose name is "Save As:") to fileName
		delay 0.5
		if frontmost is false then error "Logic is not frontmost"
		keystroke "g" using {command down, shift down}
		delay 1.5
		set value of text field 1 of sheet 1 of window 1 to outDir
		delay 1
		if frontmost is false then error "Logic is not frontmost"
		key code 36
		delay 2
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
