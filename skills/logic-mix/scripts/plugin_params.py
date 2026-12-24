#!/usr/bin/env python3
# Adapted from a script that worked live in another session on 2026-12-22 (reported in the handover).
# This version worked live 2026-12-22 on a test copy, Channel EQ only: list, and 3 of 3 writes (gain,
# frequency, on/off) with exact undo. Compressor and Limiter have not been run with it.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""List and set the parameters of one open Logic plug-in window, with readback.

  uv run plugin_params.py --record copy-record.json --window TRACK --plugin NAME list
  uv run plugin_params.py --record copy-record.json --window TRACK --plugin NAME \\
                          set --param LABEL (--value V | --raw N) [--expect LABEL=SHOWN ...]

First open the plug-in editor and set its view menu to Controls. --value is in the displayed
unit (Hz, ms, dB, ratio) or on/off; --raw is the slider number printed by `list`, for undo.
--expect (repeatable) refuses the write unless the window shows exactly that; use it where two plug-ins share a
title, or a plug-in has separate left and right settings. Popup menus are not written. Same copy guard as logic_ax.py. Exit 0 only if the readback matches.
"""
import argparse
import json
import sys

from logic_ax import Logic, check_copy, load_record, number, step_to

# With this script: Channel EQ list and writes proven live. List-read proven live 2026-12-23 (Controls view) on
# "Vintage Tube EQ", "Warmy EP1A V2", "Compressor" and "Adaptive Limiter". "Adaptive Limiter" writes worked live
# 2026-12-23 on a master; "Vintage Tube EQ" and "Warmy EP1A V2" writes are NOT proven. "Decapitator" has not been
# read or written with this script (added 2026-12-23). --expect is not yet run live. "Linear Phase EQ": neither. "Limiter" and "Compressor" writes worked in another session only.
# A write to an unproven plug-in is tried first on one parameter, read back and restored.
PLUGINS = ("Channel EQ", "Compressor", "Limiter", "Linear Phase EQ", "Vintage Tube EQ", "Warmy EP1A V2",
           "Adaptive Limiter", "Decapitator")
MAX_STEPS = 2000  # frequency sliders have about 1000 steps


def display_number(text):
    """The displayed value in Hz, ms, dB or ratio."""
    text = str(text).split(":")[0]
    scale = 1000 if "kHz" in text or text.strip().endswith(" s") else 1
    return number(text) * scale


def find_window(logic, title, plugin):
    matches = [w for w in logic.windows()
               if logic.get(w, "AXTitle") == title
               and any(logic.get(k, "AXValue") == plugin for k in logic.kids(w))]
    if len(matches) != 1:
        raise SystemExit(f"need exactly one open {plugin} window titled {title!r}, found {len(matches)}")
    return matches[0]


def rows(logic, element):
    for child in logic.kids(element):
        if logic.get(child, "AXRole") == "AXRow":
            cells = logic.kids(logic.kids(child)[0])
            labels = [logic.get(c, "AXValue") for c in cells if logic.get(c, "AXRole") == "AXStaticText"]
            if labels:
                yield str(labels[0]).rstrip(":"), cells[1:]
        else:
            yield from rows(logic, child)


def control(logic, controls, *roles):
    return next((c for c in controls if logic.get(c, "AXRole") in roles), None)


def shown(logic, controls):
    box = control(logic, controls, "AXCheckBox")
    if box is not None:
        return "on" if int(logic.get(box, "AXValue")) else "off"
    element = control(logic, controls, "AXGroup", "AXPopUpButton")
    return None if element is None else str(logic.get(element, "AXValue"))


def raw(logic, controls):
    slider = control(logic, controls, "AXSlider")
    return None if slider is None else float(logic.get(slider, "AXValue"))


def write(logic, parameters, args):
    matches = [controls for label, controls in parameters if label == args.param]
    if len(matches) != 1:
        raise SystemExit(f"no parameter, or more than one, named {args.param!r}; nothing written")
    controls = matches[0]
    for item in args.expect:
        label, _, wanted = item.partition("=")
        found = [shown(logic, c) for name, c in parameters if name == label]
        if found != [wanted]:
            raise SystemExit(f"expected {label!r} to show {wanted!r}, the window shows {found}; nothing written")
    before = shown(logic, controls)
    box = control(logic, controls, "AXCheckBox")
    slider = control(logic, controls, "AXSlider")

    if box is not None:
        requested = args.value
        if requested not in ("on", "off"):
            raise SystemExit(f"{args.param!r} is a checkbox: --value on or off")
        if before != requested:
            logic.press(box)
        ok = shown(logic, controls) == requested
    elif slider is None:
        raise SystemExit(f"{args.param!r} is not a slider or checkbox; set it by hand")
    elif args.raw is not None:
        requested = args.raw
        ok = abs(step_to(logic, slider, lambda: raw(logic, controls), requested, MAX_STEPS) - requested) < 0.5
    else:
        requested = float(args.value)

        def show():
            return display_number(shown(logic, controls))

        after = step_to(logic, slider, show, requested, MAX_STEPS)
        ok = abs(after - requested) <= max(0.05, 0.01 * abs(requested))

    print(f"{args.window} {args.plugin} {args.param}: before {before}, requested {requested}, "
          f"read back {shown(logic, controls)} (raw {raw(logic, controls)}) {'OK' if ok else 'MISMATCH'}")
    sys.exit(0 if ok else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json in the mix folder")
    parser.add_argument("--window", required=True, help="plug-in window title (the track name)")
    parser.add_argument("--plugin", required=True, choices=PLUGINS)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    setter = commands.add_parser("set")
    setter.add_argument("--param", required=True)
    value = setter.add_mutually_exclusive_group(required=True)
    value.add_argument("--value")
    value.add_argument("--raw", type=float)
    setter.add_argument("--expect", action="append", default=[], metavar="LABEL=SHOWN")
    args = parser.parse_args()

    load_record(args.record)  # fail before touching Logic
    logic = Logic()
    check_copy(args.record, logic.open_projects())
    parameters = list(rows(logic, find_window(logic, args.window, args.plugin)))
    if not parameters:
        raise SystemExit("no parameters found: set the plug-in's view menu to Controls")
    if args.command == "list":
        print(json.dumps([{"param": label, "value": shown(logic, c), "raw": raw(logic, c)}
                          for label, c in parameters], indent=2, ensure_ascii=False))
    else:
        write(logic, parameters, args)


if __name__ == "__main__":
    main()
