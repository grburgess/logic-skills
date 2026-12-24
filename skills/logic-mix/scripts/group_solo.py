#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""Solo a group of tracks for a group bounce, with read-back. Only solo buttons are ever pressed.

    uv run group_solo.py <copy-record.json> read <new file.json>
    uv run group_solo.py <copy-record.json> solo on|off <index>:<strip name> ...

Read before the first solo and after the last restore, and compare the two files.
Worked live 2026-12-23 in scratch form; this cleaned copy has not been run against Logic.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("record", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("read").add_argument("out", type=Path)
    solo = commands.add_parser("solo")
    solo.add_argument("state", choices=("on", "off"))
    solo.add_argument("strips", nargs="+", metavar="index:name")
    args = parser.parse_args()
    if args.command == "read" and args.out.exists():
        raise SystemExit(f"{args.out} exists; give a new name")

    import logic_ax as ax  # needs pyobjc, so only once the arguments are good

    logic = ax.Logic()
    copy = ax.check_copy(args.record, logic.open_projects())
    strips = logic.strips(copy.stem)

    def control(strip, *names):
        # a freshly opened project labels faders "volumeFader"
        return next((e for e in (logic.control(strip, n) for n in names) if e is not None), None)

    def value(element, attribute):
        found = None if element is None else logic.get(element, attribute)
        return None if found is None else str(found)

    def rows():
        out = []
        for index, strip in enumerate(strips):
            pan = control(strip, "pan", "stereo pan")
            out.append({"track": index,
                        "name": value(control(strip, "name"), "AXValue") or str(logic.get(strip, "AXDescription")),
                        "fader": value(control(strip, "volume fader", "volumeFader"), "AXValueDescription"),
                        "mute": value(control(strip, "mute"), "AXValue"),
                        "solo": value(control(strip, "solo"), "AXValue"),
                        "pan": value(pan, "AXValue"), "pan_description": value(pan, "AXValueDescription")})
        return out

    before = rows()
    if args.command == "read":
        with args.out.open("x") as handle:
            json.dump(before, handle, indent=1, ensure_ascii=False)
        for row in before:
            print(row["track"], row["name"], row["fader"], row["pan"], row["mute"], row["solo"])
        return

    wanted = []
    for item in args.strips:  # check every name before pressing anything
        index, _, name = item.partition(":")
        if not index.isdigit() or int(index) >= len(before) or before[int(index)]["name"] != name:
            raise SystemExit(f"no strip {item!r} (use read to see index and name); nothing pressed")
        wanted.append(int(index))
    for index in wanted:
        old, new = ax.set_mute(logic, control(strips[index], "solo"), args.state)  # set_mute presses any toggle
        print("solo", index, before[index]["name"], old, "->", new)
    print("solo not off:", [(r["track"], r["name"], r["solo"]) for r in rows() if r["solo"] not in ("off", None)])


if __name__ == "__main__":
    main()
