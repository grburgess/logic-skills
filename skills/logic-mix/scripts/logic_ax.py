#!/usr/bin/env python3
# Adapted from scripts that worked live on 2026-12-22. This version worked live 2026-12-22 on a test copy
# (Logic 13.0.1, 28 strips): guard, read, fader writes 4 of 4 and undo, pan 2 of 2 and stereo pan 1 of 1,
# mute on/off, duplicate name refused. Writing Stereo Out is unproven.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""Read and set Logic mixer faders and pans through Accessibility, with readback.

  uv run logic_ax.py --record copy-record.json read
  uv run logic_ax.py --record copy-record.json set --name STRIP [--track N]
                     (--fader-db DB | --pan P | --mute on|off)

The record is {"original": "/full/path.logicx", "copy": "/full/path.logicx"}. Nothing is read or
written unless the only open project is the recorded copy.
The Mixer window (Tracks view) must be open. Exit 0 only if the readback matches.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

FADER_TOLERANCE_DB = 0.15  # one fader step is about 0.1 dB near unity
MAX_STEPS = 600            # each write moves the control one step


def normalise(path):
    # macOS volumes are case-insensitive by default
    return os.path.realpath(path).rstrip("/").casefold()


def same_project(a, b):
    if os.path.exists(a) and os.path.exists(b):
        return os.path.samefile(a, b)
    return normalise(a) == normalise(b)


def load_record(record_path):
    try:
        record = json.loads(Path(record_path).read_text())
        original, copy = record["original"], record["copy"]
        if not (os.path.isabs(original) and os.path.isabs(copy)):
            raise ValueError("paths must be full paths")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"no usable copy record at {record_path}: {error}")
    for label, path in (("original", original), ("copy", copy)):
        if not os.path.exists(path):
            raise SystemExit(f"the recorded {label} does not exist: {path}; nothing done")
    if same_project(original, copy):
        raise SystemExit("original and copy are the same project in the record; nothing done")
    return original, copy


def check_copy(record_path, open_paths):
    """Return the copy's path if it is the only open project, else exit."""
    original, copy = load_record(record_path)
    if any(same_project(p, original) for p in open_paths):
        raise SystemExit("the original is open; close it first. Nothing done")
    if len(open_paths) != 1:
        raise SystemExit(f"only the copy may be open, found {sorted(open_paths)}; nothing done")
    if not same_project(open_paths[0], copy):
        raise SystemExit(f"{open_paths[0]!r} is not the recorded copy {copy!r}; nothing done")
    return Path(copy)


def find_strip(names, name, track):
    if track is None:
        matches = [i for i, n in enumerate(names) if n == name]
        if not matches:
            raise SystemExit(f"no strip named {name!r}; nothing written")
        if len(matches) > 1:
            raise SystemExit(f"more than one strip is named {name!r} (tracks {matches}); add --track")
        return matches[0]
    if not 0 <= track < len(names):
        raise SystemExit(f"no track {track}; the mixer shows {len(names)} strips")
    if names[track] != name:
        raise SystemExit(f"track {track} is {names[track]!r}, not {name!r}; nothing written")
    return track


def set_mute(logic, element, want):
    """Press the mute button if needed. Return (before, after)."""
    before = str(logic.get(element, "AXValue"))
    if before not in ("on", "off"):
        raise SystemExit(f"cannot read mute state {before!r}; nothing pressed")
    if before != want:
        logic.press(element)
    return before, str(logic.get(element, "AXValue"))


def number(text):
    """'-4,3 dB' -> -4.3; infinity -> -inf."""
    text = str(text).replace(",", ".").replace("\u2212", "-")
    if "\u221e" in text:
        return float("-inf")
    found = re.search(r"[-+]?\d+(\.\d+)?", text)
    if not found:
        raise SystemExit(f"cannot read a number from {text!r}")
    return float(found.group())


class Logic:
    def __init__(self):
        import ApplicationServices
        self.ax = ApplicationServices
        pid = int(subprocess.check_output(["pgrep", "-x", "Logic Pro"]).split()[0])
        self.app = self.ax.AXUIElementCreateApplication(pid)

    def get(self, element, attribute):
        error, value = self.ax.AXUIElementCopyAttributeValue(element, attribute, None)
        return value if error == 0 else None

    def kids(self, element):
        return list(self.get(element, "AXChildren") or [])

    def set(self, element, value):
        self.ax.AXUIElementSetAttributeValue(element, "AXValue", float(value))
        time.sleep(0.03)

    def press(self, element):
        self.ax.AXUIElementPerformAction(element, "AXPress")
        time.sleep(0.3)

    def windows(self):
        return list(self.get(self.app, "AXWindows") or [])

    def open_projects(self):
        found = set()
        for window in self.windows():
            document = self.get(window, "AXDocument")
            if document:
                found.add(unquote(urlparse(document).path).rstrip("/"))
                continue
            title = str(self.get(window, "AXTitle") or "")
            if title.endswith(" - Tracks"):  # a project never saved has no document: still an open project
                found.add(title)
        return sorted(found)

    def strips(self, project):
        def find(element):
            if (self.get(element, "AXRole") == "AXLayoutArea"
                    and self.get(element, "AXDescription") == "Mixer"):
                return element
            for child in self.kids(element):
                found = find(child)
                if found is not None:
                    return found
            return None

        for window in self.windows():
            title = self.get(window, "AXTitle") or ""
            if title.startswith(project) and "Mixer: Tracks" in title:
                mixer = find(window)
                if mixer is not None:
                    return self.kids(mixer)
        raise SystemExit(f"open the Mixer window of {project!r} (Window > Open Mixer)")

    def control(self, strip, description):
        for child in self.kids(strip):
            if self.get(child, "AXDescription") == description:
                return child
        return None


def strip_name(logic, strip):
    """The strip's name field. After a rename Logic leaves the strip's own description at the old name (seen 2026-12-24)."""
    field = logic.control(strip, "name")
    return (field is not None and logic.get(field, "AXValue")) or logic.get(strip, "AXDescription")


def pan_control(logic, strip):
    """The pan slider: Logic calls it "pan" in Balance mode and "stereo pan" in Stereo Pan mode."""
    for description in ("pan", "stereo pan"):
        element = logic.control(strip, description)
        if element is not None:
            return element, description
    return None, None


def read(logic, strips):
    rows = []
    for index, strip in enumerate(strips):
        row = {"track": index, "name": strip_name(logic, strip)}
        for key, description, attribute in (("fader", "volume fader", "AXValueDescription"),
                                            ("mute", "mute", "AXValue"),
                                            ("solo", "solo", "AXValue")):
            element = logic.control(strip, description)
            value = None if element is None else logic.get(element, attribute)
            row[key] = None if value is None else str(value)
        pan, row["pan_mode"] = pan_control(logic, strip)
        value = None if pan is None else logic.get(pan, "AXValue")
        row["pan"] = None if value is None else str(value)
        text = None if pan is None else logic.get(pan, "AXValueDescription")
        row["pan_description"] = None if text is None else str(text)
        rows.append(row)
    print(json.dumps(rows, indent=2, ensure_ascii=False))


def step_to(logic, element, show, target, max_steps=MAX_STEPS):
    """Move a slider one step at a time until show() is at target or passes it."""
    value, stuck = show(), 0
    for _ in range(max_steps):
        if abs(value - target) < 0.05:
            break
        raw = float(logic.get(element, "AXValue"))
        logic.set(element, raw + (1 if target > value else -1))
        new = show()
        stuck = stuck + 1 if float(logic.get(element, "AXValue")) == raw else 0
        if stuck >= 5:
            break
        if (new - target) * (value - target) < 0:  # passed it: keep the closer side
            if abs(value - target) < abs(new - target):
                logic.set(element, raw)
            break
        value = new
    time.sleep(0.3)
    return show()


def write(logic, strips, args):
    names = [strip_name(logic, strip) for strip in strips]
    track = find_strip(names, args.name, args.track)
    strip = strips[track]

    if args.mute is not None:
        label, description = "mute", "mute"
    elif args.pan is not None:
        label, description = "pan", "pan"
    else:
        label, description = "fader dB", "volume fader"
    element = pan_control(logic, strip)[0] if label == "pan" else logic.control(strip, description)
    if element is None:
        raise SystemExit(f"{args.name!r} has no {description}")

    if args.mute is not None:
        requested = args.mute
        before, after = set_mute(logic, element, requested)
        ok = after == requested
    else:
        attribute = "AXValue" if args.pan is not None else "AXValueDescription"
        requested = float(args.pan) if args.pan is not None else args.fader_db
        tolerance = 0.0 if args.pan is not None else FADER_TOLERANCE_DB

        def show():
            return number(logic.get(element, attribute))

        before = show()
        after = step_to(logic, element, show, requested)
        ok = abs(after - requested) <= tolerance
    extra = f" (description {logic.get(element, 'AXValueDescription')})" if args.pan is not None else ""
    print(f"track {track} {args.name}: {label} before {before}, requested {requested}, "
          f"read back {after}{extra} {'OK' if ok else 'MISMATCH'}")
    sys.exit(0 if ok else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json in the mix folder")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("read")
    setter = commands.add_parser("set")
    setter.add_argument("--name", required=True, help="strip name from `read`")
    setter.add_argument("--track", type=int, help="strip number, needed when names repeat")
    value = setter.add_mutually_exclusive_group(required=True)
    value.add_argument("--fader-db", type=float)
    value.add_argument("--pan", type=int, choices=range(-64, 64), metavar="-64..63")
    value.add_argument("--mute", choices=("on", "off"))
    args = parser.parse_args()

    load_record(args.record)  # fail before touching Logic
    logic = Logic()
    copy = check_copy(args.record, logic.open_projects())
    strips = logic.strips(copy.stem)
    if args.command == "read":
        read(logic, strips)
    else:
        write(logic, strips, args)


if __name__ == "__main__":
    main()
