#!/usr/bin/env python3
# Worked live 2026-12-24 on a throwaway copy (Logic 13.0.1): one note moved, shortened and softened, one made louder,
# read back and undone to the exact start.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""Read and change the notes of one MIDI region through Logic's Event List.

  uv run notes.py --record copy-record.json read  --region NAME [--out notes.json]
  uv run notes.py --record copy-record.json apply --region NAME --plan plan.json --log log.json --approved
  uv run notes.py --record copy-record.json undo  --region NAME --log log.json --approved

Open the region's list first: select the region, then Window > Open Event List. Turn loops into real copies before
editing, or every repeat changes. The plan is a list of {"note": NOTE, "set": {...}}. NOTE is copied from "read":
{"position": [bar, beat, division, tick], "pitch": 60, "velocity": 90, "length": [bars, beats, divisions, ticks]}.
"set" may hold position, velocity and length. Moving a start does not move the end: change the length too.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from event_list import (LENGTH, NUMBER, POSITION, VALUE, EventList, Logic, Stop, check_copy,  # noqa: E402
                        list_window, load_record)

COLUMNS = {POSITION: 4, NUMBER: 1, VALUE: 1, LENGTH: 4}
PITCH, VELOCITY = 4, 5
LIMITS = {"position": (1, None), "length": (0, None), "velocity": (1, 127)}


def velocity_code(value):
    """Logic stores velocity in 32 bits, 0 to 127 spread over the whole range."""
    value = int(value)
    low = value & 63
    return float(((value << 9) | ((low << 3) | (low >> 3) if value > 64 else 0)) << 16)


def as_note(row):
    return {"position": list(row[:4]), "pitch": row[PITCH], "velocity": row[VELOCITY], "length": list(row[6:10])}


def as_row(note):
    return (*note["position"], note["pitch"], note["velocity"], *note["length"])


def pairs(plan):
    """[(old row, new row)] after checking the plan itself."""
    result = []
    for item in plan:
        new = dict(item["note"])
        unknown = set(item["set"]) - set(LIMITS)
        if unknown or not item["set"]:
            raise Stop(f"a plan can set position, velocity and length, not {sorted(unknown)}; nothing changed")
        for key, value in item["set"].items():
            low, high = LIMITS[key]
            numbers = value if isinstance(value, list) else [value]
            if len(numbers) != (1 if key == "velocity" else 4) or any(
                    not isinstance(n, int) or n < low or (high and n > high) for n in numbers):
                raise Stop(f"{key} {value} is not possible; nothing changed")
            new[key] = value
        result.append((as_row(item["note"]), as_row(new)))
    return result


def apply_pairs(events, changes, log):
    rows, _ = events.read()
    if len({old for old, _ in changes}) != len(changes) or any(rows.count(old) != 1 for old, _ in changes):
        raise Stop("a note in the plan is missing, changed or there twice: read again. Nothing changed")
    expected = list(rows)
    for old, new in changes:
        row = old
        # smallest numbers first: the note travels the shortest way
        for field in (3, 2, 1, 0, 9, 8, 7, 6, VELOCITY):
            row = events.change(row, field, new[field], log, velocity_code if field == VELOCITY else float)
        expected.remove(old)
        expected.append(new)
    rows, _ = events.read()
    if sorted(rows) != sorted(expected):
        raise Stop(f"the list differs from the plan. Missing {sorted(set(expected) - set(rows))}, "
                   f"extra {sorted(set(rows) - set(expected))}. Use Logic's Undo History")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json in the mix folder")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("read", "apply", "undo"):
        command = commands.add_parser(name)
        command.add_argument("--region", required=True, help="region name, as in the list's title")
        if name == "read":
            command.add_argument("--out")
        else:
            command.add_argument("--log", required=True)
            command.add_argument("--approved", action="store_true", help="the user said yes to this plan")
        if name == "apply":
            command.add_argument("--plan", required=True)
    args = parser.parse_args()
    load_record(args.record)
    if args.command != "read" and not args.approved:
        raise SystemExit("show the plan to the user first; --approved only after their yes. Nothing changed")
    if args.command == "apply":
        changes = pairs(json.loads(Path(args.plan).read_text()))
        if Path(args.log).exists():
            raise SystemExit(f"{args.log} exists; choose a new name. Nothing changed")
    elif args.command == "undo":
        changes = [(tuple(new), tuple(old)) for old, new in json.loads(Path(args.log).read_text())["changes"]]

    logic = Logic()
    project = check_copy(args.record, logic.open_projects())
    window = list_window(logic, project.name, f"{args.region} - Event List")
    if "Track Automation" in logic.get(window, "AXTitle"):
        raise SystemExit("that list shows automation, not notes; nothing changed")
    events = EventList(logic, window, COLUMNS)

    if args.command == "read":
        rows, other = events.read()
        text = json.dumps({"region": args.region, "notes": [as_note(r) for r in rows], "rows_not_readable": other},
                          indent=1)
        if args.out:
            with open(args.out, "x") as file:
                file.write(text)
        print(text)
        return
    log = []
    try:
        apply_pairs(events, changes, log)
    finally:
        if args.command == "apply":
            with open(args.log, "x") as file:
                json.dump({"region": args.region, "changes": changes, "steps": log}, file, indent=1)
    print(f"done and read back: {len(changes)} notes")


if __name__ == "__main__":
    main()
