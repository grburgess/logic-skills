#!/usr/bin/env python3
# Adapted from a script that worked live in another session on 2026-12-22 (reported in the handover).
# What is proven live, and when: the note above PLUGINS.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""List and set the parameters of one open Logic plug-in window, with readback.

  uv run plugin_params.py --record copy-record.json --window TRACK --plugin NAME list
  uv run plugin_params.py --record copy-record.json --window TRACK --plugin NAME \\
                          set --param LABEL (--value V | --raw N) [--expect LABEL=SHOWN ...]

First open the plug-in editor and set its view menu to Controls. --value is in the displayed
unit (Hz, ms, dB, ratio), on/off, or the exact word shown (a menu item, "Tube"); --raw is the slider number printed
by `list`, for undo. A name that comes twice is listed with its section ("Mid-Range EQ/Low Freq"); use it like that. Logic shows some switches as "On (Base Channel N)": set those with --raw.
--expect (repeatable) refuses the write unless the window shows exactly that; use it where two plug-ins share a
title, or a plug-in has separate left and right settings. Same copy guard as logic_ax.py. Exit 0 only if the readback matches.
"""
import argparse
import json
import re
import sys
import time

from logic_ax import Logic, check_copy, load_record, number, step_to

# Proven live with this script, reading and writing: Channel EQ, Adaptive Limiter, Decapitator, EchoBoy, Radiator,
# SuperPlate (the last four 2026-12-24, see references/soundtoys.md), Vintage Tube EQ, Sampler, Drum Kit Designer (2026-12-27). Reading only: Warmy EP1A V2,
# Compressor, EffectRack (its own bypass and solos; the plug-ins inside it show as "Unassigned"). Not tried: Linear
# Phase EQ, Limiter and the other Soundtoys, whose names come from the installed Audio Units.
# A write to an unproven plug-in is tried first on one parameter, read back and restored.
PLUGINS = ("Channel EQ", "Compressor", "Limiter", "Linear Phase EQ", "Vintage Tube EQ", "Warmy EP1A V2",
           "Adaptive Limiter", "Sampler", "Drum Kit Designer",
           # Soundtoys
           "Crystallizer", "Decapitator", "Devil-Loc", "Devil-Loc Deluxe", "EchoBoy", "EchoBoy Jr", "EffectRack",
           "FilterFreak1", "FilterFreak2", "Little AlterBoy", "Little MicroShift", "Little Plate",
           "Little PrimalTap", "Little Radiator", "MicroShift", "PanMan", "PhaseMistress", "PrimalTap", "Radiator",
           "Sie-Q", "SpaceBlender", "SuperPlate", "Tremolator")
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


def parameters_of(logic, window):
    """(name, controls) of every row. Names used twice get their section's heading: "Mid-Range EQ/Low Freq"."""
    found, heading, out = list(rows(logic, window)), None, []
    labels = [label for label, _ in found]
    for label, controls in found:
        if not controls:
            heading = label
        out.append((f"{heading}/{label}" if heading and controls and labels.count(label) > 1 else label, controls))
    return out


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


def jump_to(logic, slider, show, target):
    """Halve the range until show() is at target. Third-party sliders take a jump (seen live 2026-12-24);
    Logic's own move one step per write. Returns None, with the old value back, if this one does not jump."""
    def put(value):
        logic.set(slider, value)
        time.sleep(0.05)
        return abs(float(logic.get(slider, "AXValue")) - value) < 1

    start = float(logic.get(slider, "AXValue"))
    low, high = logic.get(slider, "AXMinValue"), logic.get(slider, "AXMaxValue")
    if low is None or high is None or high - low <= 100:
        return None
    toward = high if target > show() else low
    if not put(start + (10 if toward == high else -10) if abs(toward - start) > 10 else toward):
        put(start)
        return None
    low, high = min(start, toward), max(start, toward)
    best = (abs(show() - target), float(logic.get(slider, "AXValue")))
    while high - low > 1:
        middle = round((low + high) / 2)
        if not put(middle):
            put(start)
            return None
        value = show()
        best = min(best, (abs(value - target), middle))
        if value == target:
            break
        low, high = (middle, high) if value < target else (low, middle)
    put(best[1])
    return show()


def pick_word(logic, slider, show, wanted):
    """A slider with a few positions that show words (Off/On, Tube/Clean): find the word, or put it back."""
    low, high = logic.get(slider, "AXMinValue"), logic.get(slider, "AXMaxValue")
    old = float(logic.get(slider, "AXValue"))
    if low is None or high is None or high - low > 10:
        raise SystemExit(f"this slider takes a number, not {wanted!r}; nothing written")
    seen = []
    for position in range(int(low), int(high) + 1):
        logic.set(slider, position)
        time.sleep(0.1)
        seen.append(show())
        if seen[-1].lower() == wanted.lower():
            return True
    logic.set(slider, old)
    time.sleep(0.1)
    raise SystemExit(f"no position shows {wanted!r}, found {seen}; put back to {show()}")


def scroll_to(logic, element):
    """Scroll the Controls list until element is inside it: a menu outside the visible part does not open."""
    def span(e):
        frame = logic.ax.AXValueGetValue(logic.get(e, "AXFrame"), logic.ax.kAXValueCGRectType, None)[1]
        return frame.origin.y, frame.origin.y + frame.size.height

    area = element
    while area is not None and logic.get(area, "AXRole") != "AXScrollArea":
        area = logic.get(area, "AXParent")
    bar = logic.get(area, "AXVerticalScrollBar") if area is not None else None
    if bar is None:
        return
    for position in [None] + [n / 10 for n in range(11)]:
        if position is not None:
            logic.set(bar, position)
            time.sleep(0.15)
        top, bottom = span(area)
        if span(element)[0] >= top and span(element)[1] <= bottom:
            return
    raise SystemExit("could not scroll to the control; nothing chosen")


def choose(logic, popup, wanted):
    """Pick a menu item by its exact name. The menu is closed again if the name is not there."""
    ax = logic.ax
    scroll_to(logic, popup)
    ax.AXUIElementSetMessagingTimeout(popup, 1.0)  # the press does not return while the menu is open
    ax.AXUIElementPerformAction(popup, "AXPress")
    items = []
    for _ in range(20):
        time.sleep(0.1)
        items = [i for menu in logic.kids(popup) if logic.get(menu, "AXRole") == "AXMenu" for i in logic.kids(menu)]
        if items:
            break
    names = [logic.get(i, "AXTitle") for i in items]
    if names.count(wanted) != 1:
        for menu in logic.kids(popup):
            ax.AXUIElementPerformAction(menu, "AXCancel")
        raise SystemExit(f"no single menu item {wanted!r}, found {names}; nothing chosen. Look that the menu closed")
    item = items[names.index(wanted)]
    ax.AXUIElementSetMessagingTimeout(item, 2.0)
    ax.AXUIElementPerformAction(item, "AXPress")
    time.sleep(0.5)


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
        popup = control(logic, controls, "AXPopUpButton")
        if popup is None or args.raw is not None:
            raise SystemExit(f"{args.param!r} is not a slider, checkbox or menu; set it by hand")
        requested = args.value
        if before != requested:
            choose(logic, popup, requested)
        ok = shown(logic, controls) == requested
    elif args.raw is not None:
        requested = args.raw
        logic.set(slider, requested)
        time.sleep(0.1)
        ok = abs(raw(logic, controls) - requested) < 0.5
        if not ok:
            ok = abs(step_to(logic, slider, lambda: raw(logic, controls), requested, MAX_STEPS) - requested) < 0.5
    elif not re.fullmatch(r"[-+]?\d+(\.\d+)?", args.value):
        requested = args.value
        ok = pick_word(logic, slider, lambda: shown(logic, controls), requested)
    else:
        requested = float(args.value)

        def show():
            return display_number(shown(logic, controls))

        old = raw(logic, controls)
        after = jump_to(logic, slider, show, requested)
        jumped = after is not None
        if not jumped:
            after = step_to(logic, slider, show, requested, MAX_STEPS)
        ok = abs(after - requested) <= max(0.05, 0.01 * abs(requested))
        if jumped and not ok:
            logic.set(slider, old)
            time.sleep(0.1)
            raise SystemExit(f"{args.param!r} came no closer than {after}, wanted {requested}; put back to "
                             f"{shown(logic, controls)}")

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
    parameters = parameters_of(logic, find_window(logic, args.window, args.plugin))
    if not parameters:
        raise SystemExit("no parameters found: set the plug-in's view menu to Controls")
    if args.command == "list":
        print(json.dumps([{"param": label, "value": shown(logic, c), "raw": raw(logic, c)}
                          for label, c in parameters], indent=2, ensure_ascii=False))
    else:
        write(logic, parameters, args)


if __name__ == "__main__":
    main()
