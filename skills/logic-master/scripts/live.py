#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices", "pyobjc-framework-Quartz"]
# ///
"""Do the clicks on an open master copy. Every command does the copy check first and refuses on a mismatch.

  uv run live.py --record copy-record.json bounce <new file.wav> <startBar> <endBar>
                                           --mix <mix.wav> --seconds S [--export --approved <32-bit.wav>]
  uv run live.py --record copy-record.json import <mix.wav>
  uv run live.py --record copy-record.json controls-view
  uv run live.py --record copy-record.json close-plugins
  uv run live.py --record copy-record.json save
  uv run live.py --record copy-record.json click --x X --y Y [--window TITLE] [--expect TEXT]
                                          [--clicks 1|2] [--hover] [--type TEXT] [--menu]
  uv run live.py --record copy-record.json escape

bounce: 32-bit float, no dither; --export: 24-bit, POW-r #1. It needs the Mixer open, refuses unless only
MASTERED can be heard and both faders read 0.0 dB, never overwrites, and after it checks format, sample rate,
channels, length (S is the agreed range in seconds) and that the file is not silent.
--export needs --approved, the picked 32-bit bounce, and refuses if it has a sample over 0 dBFS: a 24-bit
file would clip there.
It blocks until the file is stable: run it in the background.
save: saves the copy by its path and reads "modified" back. It can block for minutes: run it in the background.
click: only for what Accessibility cannot do by name. Read x and y from a screenshot taken now. Before every
single click it checks that Logic is frontmost, the window has not moved, and the element under the point is in
the named window (default: the Tracks window) and carries --expect. A button is clicked only when --expect is
its exact name; a plug-in slot's open, bypass
or list button needs the slot too, as "Compressor/open". A few milliseconds stay between check and click: nobody may touch mouse or keyboard.
--type: only into a text field that has focus and is under the point. The value is set and read back before
Return; otherwise nothing is confirmed. A number control such as the region's Gain needs --expect with its
name (Gain): its box cannot be read, so the control's value is read back after Return.
--menu: the point is in an open menu. While a menu is open, AppleScript calls to Logic hang (even activate), so
this sends none, and never sends Return. escape closes a menu through System Events, only if Logic is frontmost.
Writing commands refuse while any other project, an untitled one too, is open. After an error the message names
what is open: read the state again before doing anything else.

Proven live 2026-12-24 (Logic 13.0.1, throwaway copy): the refusal with an untitled project open instead of
the copy (save and a mixer write), escape, close-plugins, import, click, --type into the region Gain,
controls-view, a menu, bounce (32-bit twice, 24-bit export once) and save. Not tried: the copy and an
untitled project open together. The --approved check is newer and has not run live.
"""
import argparse
import contextlib
import io
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # leave nothing in logic-mix
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "logic-mix" / "scripts"))

import logic_ax  # noqa: E402

PLUGIN_WINDOW = "MASTERED"
FORMATS = {False: ("32", "None", "pcm_f32le"), True: ("24", "POW-r #1", "pcm_s24le")}
# words that no clicked button or menu item may carry
NEVER_CLICK = re.compile(r"(don[\u2019']t save|\b(save|replace|delete|buy|purchase|update|install|discard|revert))",
                         re.IGNORECASE)
SILENT_DBFS = -60
DOCUMENTS = """tell application "Logic Pro"
with timeout of 30 seconds
set out to ""
repeat with d in documents
try
set out to out & (path of d as text) & linefeed
on error
set out to out & "untitled" & linefeed
end try
end repeat
return out
end timeout
end tell"""


def osascript(*args, timeout=180):
    try:
        done = subprocess.run(["osascript", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"osascript did not return in {timeout} s: look at the screen")
    if done.returncode:
        raise SystemExit(done.stderr.strip() or "osascript failed")
    return done.stdout.strip()


ANY_COPY = ("click", "controls-view", "close-plugins", "escape")  # the mix skill uses these too


def working_copy(logic, record, command):
    logic_ax.load_record(record)
    copy = logic_ax.check_copy(record, logic.open_projects())
    markers = [" - master v"] + ([" - mix v"] if command in ANY_COPY else [])
    if not any(m in copy.stem for m in markers) and not (command in ANY_COPY and copy.stem.startswith("throwaway - ")):
        raise SystemExit(f"{copy.stem!r} is not a master copy{' or mix copy' if command in ANY_COPY else ''}; "
                         "nothing done")
    return copy


def only_document(copy):
    """The copy's path as Logic spells it, if it is the only document. This sees untitled projects too."""
    paths = [line for line in osascript("-e", DOCUMENTS).splitlines() if line.strip()]
    if len(paths) != 1 or not logic_ax.same_project(paths[0], str(copy)):
        raise SystemExit(f"only the copy may be open, Logic has {paths}; nothing done")
    return paths[0]


def save(path):
    """Save the document at this path and read "modified" back. A save can block for minutes."""
    modified = osascript("-e", "on run argv", "-e", 'tell application "Logic Pro"',
                         "-e", "with timeout of 600 seconds",
                         "-e", "save (first document whose path is (item 1 of argv))",
                         "-e", "return (modified of (first document whose path is (item 1 of argv))) as text",
                         "-e", "end timeout", "-e", "end tell", "-e", "end run", path, timeout=660)
    if modified != "false":
        raise SystemExit(f"save sent, but modified reads {modified!r}: look at the screen")
    print(f"saved {path} (modified reads false)")


def open_windows(logic):
    return [str(logic.get(w, "AXTitle") or "(untitled window)") for w in logic.windows()]


def frontmost(logic):
    return bool(logic.get(logic.app, "AXFrontmost"))


def strips(logic, project):
    found, out = logic.strips(project), io.StringIO()
    with contextlib.redirect_stdout(out):
        logic_ax.read(logic, found)
    rows = json.loads(out.getvalue())
    for row, strip in zip(rows, found):
        if row["fader"] is None:  # a freshly opened project labels faders "volumeFader"
            fader = logic.control(strip, "volumeFader")
            value = None if fader is None else logic.get(fader, "AXValueDescription")
            row["fader"] = None if value is None else str(value)
    return rows


def audible_problems(rows):
    """Why something other than MASTERED, or a moved fader, would end up in a bounce."""
    found = []
    by_name = {row["name"]: row for row in rows}
    for name in ("MASTERED", "Stereo Out"):
        row = by_name.get(name)
        if row is None or row["fader"] is None:
            found.append(f"cannot read the {name} fader")
        elif abs(logic_ax.number(row["fader"])) > 0.05:
            found.append(f"{name} fader reads {row['fader']}, not 0.0 dB")
    for row in rows:
        if row["solo"] == "on":
            found.append(f"{row['name']} is soloed")
        if row["name"] == "Stereo Out" and row["mute"] == "on":
            found.append("Stereo Out is muted")
        if row["name"] == "MASTERED" and row["mute"] != "off":
            found.append(f"MASTERED mute reads {row['mute']}")
        if row["name"] not in ("MASTERED", "Stereo Out", "Master") and row["mute"] != "on":
            found.append(f"{row['name']} is not muted")
    return found


def close_plugins(title=PLUGIN_WINDOW):
    title = title.replace("\\", "\\\\").replace('"', '\\"')
    osascript("-e", "with timeout of 30 seconds",
              "-e", 'tell application "System Events" to tell process "Logic Pro"',
              "-e", "repeat 4 times",
              "-e", f'if not (exists window "{title}") then exit repeat',
              "-e", f'click (value of attribute "AXCloseButton" of window "{title}")',
              "-e", "delay 0.7", "-e", "end repeat", "-e", "end tell", "-e", "end timeout")


def probe(path):
    done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(path)],
                          capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"cannot read {path}")
    info = json.loads(done.stdout)
    stream = info["streams"][0]
    return {"codec": stream["codec_name"], "rate": int(stream["sample_rate"]), "channels": stream["channels"],
            "seconds": float(info["format"]["duration"])}


def sound(path, seconds):
    """(peak dBFS, the second at which the last sound ends)."""
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-af",
                          f"volumedetect,silencedetect=noise={SILENT_DBFS}dB:d=0.5", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    peak = float(re.search(r"max_volume: (-?[\d.]+|-inf) dB", log).group(1))
    starts = [float(v) for v in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(v) for v in re.findall(r"silence_end: (-?[\d.]+)", log)]
    trailing = starts and (len(starts) > len(ends) or ends[-1] >= seconds - 0.05)
    return peak, max(starts[-1], 0.0) if trailing else seconds


def sample_peak(path):
    """Highest sample in dBFS. astats, because volumedetect stops at 0 dB."""
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-af",
                           "astats=measure_perchannel=none", "-f", "null", "-"], capture_output=True, text=True)
    found = re.search(r"Peak level dB: (-?[\d.]+|-?inf)", done.stderr)
    if done.returncode or not found:
        raise SystemExit(f"cannot read the peak of {path}; nothing bounced")
    return float(found[1])


def wait_stable(path, timeout=600, pause=2, same=4):
    last, count, end = -1, 0, time.monotonic() + timeout
    while time.monotonic() < end:
        size = path.stat().st_size if path.exists() else 0
        count = count + 1 if size == last and size > 1000 else 0
        if count >= same:
            return
        last = size
        time.sleep(pause)
    raise SystemExit(f"{path} did not finish in {timeout} s; look at the screen")


def bounce(logic, copy, args):
    out = Path(args.file).resolve()
    folder = Path(args.record).resolve().parent
    if folder not in out.parents:
        raise SystemExit(f"bounces go inside the master folder {folder}; nothing done")
    if out.suffix != ".wav" or not out.parent.is_dir() or out.exists():
        raise SystemExit(f"need a new .wav name in an existing folder, got {out}; nothing done")
    if args.export:
        if not args.approved:
            raise SystemExit("--export needs --approved <the picked 32-bit bounce>; nothing bounced")
        peak = sample_peak(args.approved)
        if peak > 0:
            raise SystemExit(f"the approved bounce goes {peak:.2f} dB over 0 dBFS: a 24-bit file would clip there. "
                             "Lower the level, bounce and approve again; nothing bounced")
    mix = probe(args.mix)
    _, mix_end = sound(args.mix, mix["seconds"])
    if args.seconds < mix_end - 0.1:
        raise SystemExit(f"the agreed range is {args.seconds} s but the mix has sound until {mix_end:.1f} s; "
                         "nothing bounced")
    problems = audible_problems(strips(logic, copy.stem))
    if problems:
        raise SystemExit("; ".join(problems) + "; nothing bounced")
    depth, dithering, wanted = FORMATS[args.export]
    close_plugins()  # a plug-in window covers the empty tracks area
    print(osascript(str(HERE / "bounce_master.applescript"), copy.stem, str(out.parent), out.name,
                    args.start, args.end, depth, dithering, timeout=600))
    wait_stable(out)
    made = probe(out)
    bad = []
    if made["codec"] != wanted:
        bad.append(f"{made['codec']}, not {wanted}")
    if made["rate"] != mix["rate"]:
        bad.append(f"{made['rate']} Hz, the mix is {mix['rate']} Hz")
    if made["channels"] != 2:
        bad.append(f"{made['channels']} channels, not 2")
    if made["seconds"] < args.seconds - 0.1:
        bad.append(f"{made['seconds']:.1f} s long, shorter than the agreed {args.seconds} s")
    if sound(out, made["seconds"])[0] <= SILENT_DBFS:
        bad.append("silent")
    if bad:
        raise SystemExit(f"{out.name} is {'; '.join(bad)}: do not use it, fix that and bounce under a new name")
    print(f"bounced: {out} ({made['codec']}, {made['rate']} Hz, {made['seconds']:.1f} s)")


SLOT_BUTTONS = ("open", "bypass", "list")


def point(logic, x, y, menu=False):
    """What is under x,y: the element, its window's title and position, and (role, texts) up to the window."""
    ax = logic.ax
    error, element = ax.AXUIElementCopyElementAtPosition(ax.AXUIElementCreateSystemWide(), x, y, None)
    if error or element is None:
        raise SystemExit("nothing readable under that point; nothing clicked")
    error, pid = ax.AXUIElementGetPid(element, None)
    error2, logic_pid = ax.AXUIElementGetPid(logic.app, None)
    if error or error2 or pid != logic_pid:
        raise SystemExit("the point is not on a Logic window; nothing clicked")
    window = logic.get(element, "AXWindow")
    if window is None and not menu:
        raise SystemExit("the point is in no window; nothing clicked")
    chain, current = [], element
    while current is not None and logic.get(current, "AXRole") != "AXWindow" and len(chain) < 30:
        texts = [logic.get(current, a) for a in ("AXTitle", "AXDescription", "AXValue")]
        chain.append((str(logic.get(current, "AXRole")), [t for t in texts if isinstance(t, str) and t]))
        current = logic.get(current, "AXParent")
    if menu and not any(role in ("AXMenu", "AXMenuItem") for role, _ in chain):
        raise SystemExit("the point is not in an open menu; nothing clicked")
    return {"element": element, "chain": chain,
            "title": None if menu else str(logic.get(window, "AXTitle")),
            "position": None if menu else logic.get(window, "AXPosition")}


def check_point(info, wanted_titles, expect):
    if wanted_titles and info["title"] not in wanted_titles:
        raise SystemExit(f"the point is in window {info['title']!r}, not {wanted_titles[0]!r}; nothing clicked")
    chain = info["chain"]
    texts = [t for _, found in chain for t in found]
    if any(role in ("AXButton", "AXMenuItem") for role, _ in chain) and any(NEVER_CLICK.search(t) for t in texts):
        raise SystemExit(f"never clicked by a script ({texts[:4]}): the user answers it. Nothing clicked")
    at = next((i for i, (role, _) in enumerate(chain) if role == "AXButton"), None)
    button = None if at is None else chain[at][1]
    if button and button[0] in SLOT_BUTTONS:  # every plug-in slot has the same three: name the plug-in too
        slot = next((found[0] for role, found in chain[at + 1:] if role == "AXGroup" and found), "?")
        if expect != f"{slot}/{button[0]}":
            raise SystemExit(f"that is the button '{slot}/{button[0]}': give --expect with exactly that. "
                             "Nothing clicked")
        return
    if button is not None and expect not in button:
        raise SystemExit(f"that is the button {button}: give --expect with its exact name. Nothing clicked")
    if expect and not any(expect in t for t in texts):
        raise SystemExit(f"expected {expect!r} under the point, found {texts[:8]}; nothing clicked")


def mouse(x, y, clicks, hover, check):
    """check() runs immediately before the move and before every click, and raises to stop."""
    import Quartz

    def post(kind, count):
        event = Quartz.CGEventCreateMouseEvent(None, kind, (x, y), Quartz.kCGMouseButtonLeft)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, count)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    for count in range(1, clicks + 1):
        check()
        post(Quartz.kCGEventMouseMoved, count)
        if not hover:
            post(Quartz.kCGEventLeftMouseDown, count)
            post(Quartz.kCGEventLeftMouseUp, count)
        time.sleep(0.05)


def if_front(action):
    """One System Events key action, sent only if Logic is frontmost at that moment."""
    return ["-e", 'tell application "System Events"',
            "-e", 'if not (frontmost of process "Logic Pro") then error "Logic is not frontmost; nothing typed"',
            "-e", action, "-e", "end tell"]


def frame(logic, element):
    """(left, top, right, bottom) of an element, or None."""
    ax, value = logic.ax, logic.get(element, "AXFrame")
    ok, rect = ax.AXValueGetValue(value, ax.kAXValueCGRectType, None) if value is not None else (False, None)
    if not ok:
        return None
    return rect.origin.x, rect.origin.y, rect.origin.x + rect.size.width, rect.origin.y + rect.size.height


def type_number(logic, args, wanted, control):
    """The inspector's number controls (region Gain): Logic reports the control as an AXIncrementor and the
    small box that opens inside it as a focused AXUnknown with no readable value. So the box is recognised by
    its place, and the control's own value is read back after Return. Seen live 2026-12-24."""
    if not re.fullmatch(r"-?\d+(\.\d+)?", args.type):
        raise SystemExit(f"{args.type!r} is not a plain number like -1.5; nothing typed")

    def number():
        found = re.match(r"\s*([-+\u2212]?\d+(?:[.,]\d+)?)", str(logic.get(control, "AXValue")))
        return float(found[1].replace("\u2212", "-").replace(",", ".")) if found else None

    def check_box():
        if not frontmost(logic):
            raise SystemExit("Logic is not frontmost; nothing typed")
        info = point(logic, args.x, args.y)
        box = logic.get(logic.app, "AXFocusedUIElement")
        inner = frame(logic, box) if box is not None and str(logic.get(box, "AXRole")) == "AXUnknown" else None
        outer = frame(logic, control)
        if (info["element"] != control or (wanted and info["title"] not in wanted) or not inner or not outer
                or not (inner[0] <= args.x <= inner[2] and inner[1] <= args.y <= inner[3])
                or not (outer[0] - 3 <= inner[0] and outer[1] - 3 <= inner[1]
                        and inner[2] <= outer[2] + 3 and inner[3] <= outer[3] + 3)):
            raise SystemExit(f"no number box is open in {args.expect!r} under the point; nothing typed")

    before = number()
    if before is None:
        raise SystemExit(f"{args.expect!r} has no readable number; nothing typed")
    text = args.type.replace(".", ",") if "," in str(logic.get(control, "AXValue")) else args.type
    check_box()
    osascript("-e", "on run argv", *if_front("keystroke (item 1 of argv)"), "-e", "end run", text)
    time.sleep(0.3)
    check_box()
    osascript(*if_front("key code 36"))
    time.sleep(0.5)
    if number() is None or abs(number() - float(args.type)) > 1e-6:
        raise SystemExit(f"{args.expect!r} reads {logic.get(control, 'AXValue')!r}, wanted {args.type}; it was "
                         f"{before}. NOT confirmed: look before anything else")
    print(f"{args.expect} read back {logic.get(control, 'AXValue')!r} (was {before})")


def type_value(logic, args, wanted):
    """Put args.type into the focused field under the point; Return only once it reads back."""
    time.sleep(0.7)
    under = None if args.menu else point(logic, args.x, args.y)["element"]
    if under is not None and str(logic.get(under, "AXRole")) == "AXIncrementor":
        if not args.expect or args.expect != logic.get(under, "AXDescription"):
            raise SystemExit(f"that is the number control {logic.get(under, 'AXDescription')!r}: give --expect with "
                             "its exact name; nothing typed")
        return type_number(logic, args, wanted, under)
    field = logic.get(logic.app, "AXFocusedUIElement")

    def check_field():
        if not frontmost(logic):
            raise SystemExit("Logic is not frontmost; nothing typed")
        focused = logic.get(logic.app, "AXFocusedUIElement")
        if focused is None or str(logic.get(focused, "AXRole")) != "AXTextField":
            raise SystemExit("no text field has focus; nothing typed")
        info = point(logic, args.x, args.y, args.menu)
        if focused != field or info["element"] != focused or (wanted and info["title"] not in wanted):
            raise SystemExit("the focused field is not the one under the point; nothing typed")

    def value():
        return str(logic.get(field, "AXValue"))

    check_field()
    logic.ax.AXUIElementSetAttributeValue(field, "AXValue", args.type)
    time.sleep(0.2)
    if value() != args.type:
        check_field()
        osascript("-e", "on run argv", *if_front("keystroke (item 1 of argv)"), "-e", "end run", args.type)
        time.sleep(0.3)
    if value() != args.type:
        raise SystemExit(f"the field reads {value()!r}, wanted {args.type!r}; NOT confirmed, the field is left open")
    if not args.menu:  # never Return into a menu
        check_field()
        osascript(*if_front("key code 36"))
    print(f"field read {args.type!r} before {'Return' if not args.menu else 'leaving the menu open'}")


def click(logic, copy, args):
    if args.hover and args.type is not None:
        raise SystemExit("--type needs a click; nothing done")
    wanted = [args.window] if args.window else [f"{copy.stem} - Tracks", f"{copy.stem}.logicx - Tracks"]
    if args.menu:
        wanted = []
    else:
        osascript("-e", 'tell application "System Events" to set frontmost of process "Logic Pro" to true')
        time.sleep(0.5)
    first = point(logic, args.x, args.y, args.menu)
    check_point(first, wanted, args.expect)

    def recheck():
        if not frontmost(logic):
            raise SystemExit("Logic is not frontmost; nothing clicked")
        now = point(logic, args.x, args.y, args.menu)
        if now["position"] != first["position"]:
            raise SystemExit("the window moved; nothing clicked")
        check_point(now, wanted, args.expect)

    mouse(args.x, args.y, args.clicks, args.hover, recheck)
    if args.type is not None:
        type_value(logic, args, wanted)
    where = "a menu" if args.menu else repr(first["title"])
    print(f"{'hovered' if args.hover else 'clicked'} in {where} at {args.x},{args.y}; now look, or read it back")


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json in the master folder")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("bounce")
    b.add_argument("file")
    b.add_argument("start")
    b.add_argument("end")
    b.add_argument("--mix", required=True, help="the mix WAV: rate and last sound are compared")
    b.add_argument("--seconds", type=float, required=True, help="length of the agreed range")
    b.add_argument("--export", action="store_true", help="the final 24-bit dithered file")
    b.add_argument("--approved", help="with --export: the picked 32-bit bounce, checked for samples over 0 dBFS")
    commands.add_parser("import").add_argument("wav")
    for name in ("controls-view", "close-plugins"):
        commands.add_parser(name).add_argument("--window", default=PLUGIN_WINDOW,
                                               help="plug-in window title: the strip's name")
    for name in ("save", "escape"):
        commands.add_parser(name)
    c = commands.add_parser("click")
    c.add_argument("--x", type=float, required=True)
    c.add_argument("--y", type=float, required=True)
    c.add_argument("--window", help="exact window title; default the copy's Tracks window")
    c.add_argument("--expect")
    c.add_argument("--clicks", type=int, choices=(1, 2), default=1)
    c.add_argument("--hover", action="store_true")
    c.add_argument("--menu", action="store_true", help="the point is an item of an open menu")
    c.add_argument("--type", help="typed after the click, then Return")
    return parser.parse_args(argv)


def run(logic, copy, args):
    if args.command == "escape":
        osascript(*if_front("key code 53"))
        print("Escape sent")
        return
    if args.command == "click" and args.menu:  # no Apple event to Logic while a menu is open
        click(logic, copy, args)
        return
    path = only_document(copy)
    if args.command == "bounce":
        bounce(logic, copy, args)
    elif args.command == "import":
        wav = Path(args.wav).resolve()
        if not wav.is_file():
            raise SystemExit(f"not found: {wav}")
        print(osascript(str(HERE / "import_audio.applescript"), copy.stem, str(wav)))
    elif args.command == "controls-view":
        print(osascript(str(HERE / "controls_view.applescript"), args.window))
    elif args.command == "close-plugins":
        close_plugins(args.window)
        print("plug-in windows closed")
    elif args.command == "save":
        save(path)
    else:
        click(logic, copy, args)


def main(argv=None):
    args = parse(argv)
    logic_ax.load_record(args.record)  # fail before touching Logic
    logic = logic_ax.Logic()
    copy = working_copy(logic, args.record, args.command)
    try:
        run(logic, copy, args)
    except SystemExit as stop:
        raise SystemExit(f"{stop.code}\nopen windows: {open_windows(logic)}. Read the state again before anything else.")


if __name__ == "__main__":
    main()
