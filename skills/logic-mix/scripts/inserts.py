#!/usr/bin/env python3
# Worked live 2026-12-24 on a throwaway copy (Logic 13.0.1).
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""List the plug-ins on every Mixer strip, or open one, without the mouse.

  uv run inserts.py --record copy-record.json list
  uv run inserts.py --record copy-record.json open --track N --name STRIP --slot K --plugin SHOWN

The Mixer window must be open. Tracks and slots count from 0, slots from top to bottom as in "list".
SHOWN is the name on the slot, which Logic may shorten ("Decapitato", "AdLimit"). An instrument is a slot too.
"open" refuses unless strip, slot and name all match, and unless a new window titled STRIP appears.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from logic_ax import Logic, check_copy, load_record, strip_name  # noqa: E402

LOAD_NOTICE = "Plug-ins load as needed"


def slots(logic, element, depth=0):
    """(top, shown name, {button name: element}) of every occupied slot below element."""
    buttons = {logic.get(k, "AXDescription"): k for k in logic.kids(element)}
    if logic.get(element, "AXRole") == "AXGroup" and "open" in buttons:
        value = logic.get(element, "AXPosition")
        ok, place = logic.ax.AXValueGetValue(value, logic.ax.kAXValueCGPointType, None)
        return [(place.y if ok else 0, logic.get(element, "AXDescription"), buttons)]
    if depth > 8:
        return []
    return [s for k in logic.kids(element) for s in slots(logic, k, depth + 1)]


def inserts(logic, project):
    found = []
    for track, strip in enumerate(logic.strips(project)):
        rows = sorted(slots(logic, strip), key=lambda s: s[0])
        found.append((track, strip_name(logic, strip), rows))
    return found


def close_load_notice(logic):
    """Press OK on Logic's "Plug-ins load as needed" notice, and on no other dialog."""
    for window in logic.windows():
        if logic.get(window, "AXSubrole") != "AXDialog":
            continue
        found = list(logic.kids(window))
        for element in found:  # grows while it runs: every element of the dialog
            if len(found) < 200:
                found += logic.kids(element)
        if not any(logic.get(e, "AXValue") == LOAD_NOTICE for e in found):
            continue
        ok = [e for e in found if logic.get(e, "AXRole") == "AXButton" and logic.get(e, "AXTitle") == "OK"]
        if len(ok) == 1:
            logic.press(ok[0])
            return True
    return False


def slot_button(logic, project, args):
    match = [rows for track, name, rows in inserts(logic, project) if track == args.track and name == args.name]
    # a loaded plug-in's name is cut to 10 letters, an unloaded one's is not
    if len(match) != 1 or not 0 <= args.slot < len(match[0]) or match[0][args.slot][1][:10] != args.plugin[:10]:
        shown = [[r[1] for r in rows] for rows in match]
        raise SystemExit(f"track {args.track} {args.name!r} slot {args.slot} is not {args.plugin!r}, found {shown}; "
                         "nothing opened")
    return match[0][args.slot][2]["open"]


def open_slot(logic, project, args):
    button = slot_button(logic, project, args)

    def windows():
        return sum(logic.get(w, "AXTitle") == args.name for w in logic.windows())

    if windows():
        raise SystemExit(f"a window titled {args.name!r} is already open: close it first; nothing opened")
    logic.press(button)
    for _ in range(40):
        time.sleep(0.2)
        if windows() == 1:
            print(f"opened {args.plugin} on {args.name}: read its full name in the window")
            return
        if close_load_notice(logic):
            time.sleep(2)
            if not windows():
                logic.press(slot_button(logic, project, args))  # loading redraws the strip
    raise SystemExit(f"no window titled {args.name!r} appeared: look at the screen")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json in the mix folder")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    opener = commands.add_parser("open")
    opener.add_argument("--track", type=int, required=True)
    opener.add_argument("--name", required=True)
    opener.add_argument("--slot", type=int, required=True)
    opener.add_argument("--plugin", required=True)
    args = parser.parse_args()
    load_record(args.record)
    logic = Logic()
    project = check_copy(args.record, logic.open_projects()).stem
    if args.command == "list":
        print(json.dumps([{"track": t, "name": n, "inserts": [r[1] for r in rows]} for t, n, rows in inserts(logic, project)],
                         indent=1, ensure_ascii=False))
    else:
        open_slot(logic, project, args)


if __name__ == "__main__":
    main()
