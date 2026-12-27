#!/usr/bin/env python3
# Proven live 2026-12-24 on one throwaway copy (Logic 13): every job done and read back at least 3 times. Not seen live: an
# alert after a job that was done, and a switch turned back by a later job.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices", "pyobjc-framework-Quartz"]
# ///
"""Simple jobs in Logic, from a list the user approved. Used by the logic-intern agent.

  uv run intern.py --record copy-record.json list
  uv run intern.py --record copy-record.json plan '[{"job": "rename", "track": "Audio 1", "to": "bass"}]'
  uv run intern.py --record copy-record.json run intern-1.json --code CODE

list: tracks with fader, pan, mute, solo, arm, input, output and plug-ins. Changes nothing.
      A strip scrolled out of the Mixer window is only named: Logic does not give its real values.
plan: checks the list, saves it beside the record, prints it in plain words with a code. Does not touch Logic.
run: does exactly the saved list, in order, once. The code shows that it is the list the user saw. All track names
are checked before the first change, every change is read back, and the first failure stops the list.

Jobs (a track is always named exactly as in "list"):
  new-track        kind (audio or instrument), name
  duplicate-track  track, name           same plug-ins, input and output (these are compared); no regions
  rename           track, to
  fader            track, db
  pan              track, value (-64 to 63)
  mute, solo, arm, monitor   track, on (true or false)
  add-plugin       track, plugin, channels (optional: Mono, Stereo, ...)   only Logic's own effects, full name
  output           track, to ("Stereo Out" or "Bus 2")   Logic makes an aux for a bus that has none

The Mixer window (Tracks view) must be open. Everything is read back from it by this script, not by the MCP server.
add-plugin also opens the Mixer pane of the main window, because the server sees only that one.
"""
import argparse
import contextlib
import hashlib
import io
import json
import re
import select
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inserts  # noqa: E402
import logic_ax  # noqa: E402

SERVER = "/opt/homebrew/bin/LogicProMCP"
SERVER_VERSION = "3.22.1"  # the only version these calls were read against
BY_HAND = ("the user adds it by hand, or duplicate a track that already has it")
MAX_SECONDS = 420  # no new job starts after this: the agent's shell is cut off at 600
IN_TRACKS_AREA = ("rename", "duplicate-track")  # the server finds these by track header
# Logic 13's own effects: the folders in its Plug-In Settings without instruments and MIDI effects, and four that have none
EFFECTS = frozenset((
    "Adaptive Limiter|Amp Designer|Auto-Funk|AutoFilter|Bass Amp Designer|Beat Breaker|Bitcrusher|"
    "Blue Echo|BPM Counter|Candy Fuzz|Channel EQ|Chorus|ChromaGlow|ChromaVerb|Classic Wah|"
    "Clip Distortion|Compressor|Correlation Meter|DeEsser|DeEsser 2|Delay Designer|Direction Mixer|"
    "Distortion|Distortion II|Double Dragon|Dr. Octave|Echo|Ensemble|Enveloper|EnVerb|"
    "EVOC 20 Filterbank|EVOC 20 TrackOscillator|Exciter|Expander|Flange Factory|Flanger|Fuzz Machine|"
    "Fuzz-Wah|Gain|Graphic EQ|Grinder|Grit|Happy Face Fuzz|Heavenly Chorus|Hi-Drive|Level Meter|"
    "Limiter|Linear Phase EQ|Mastering Assistant|Match EQ|Microphaser|Modern Wah|Modulation Delay|"
    "Monster Fuzz|Multichannel Gain|MultiMeter|Multipressor|Noise Gate|OctaFuzz|Overdrive|Pedalboard|"
    "Phase Distortion|Phase Tripper|Phaser|Phat FX|Phaze 2|Pitch Correction|Pitch Shifter|"
    "Quantec Room Simulator|Rawk! Distortion|Remix FX|Retro Chorus|Ringshifter|Robo Flanger|"
    "Roswell Ringer|Roto Phase|Rotor Cabinet|Sample Delay|Scanner Vibrato|SilverVerb|Single Band EQ|"
    "Space Designer|Spectral Gate|Spin Box|Spreader|Spring Box|Squash Compressor|Step FX|Stereo Delay|"
    "Stereo Spread|SubBass|Surround Balancer|Surround Compressor|Tape Delay|Test Oscillator|The Vibe|"
    "Tie Dye Delay|Total Tremolo|Trem-O-Tone|Tremolo|Tru-Tape Delay|Tube Burner|Tuner|"
    "Vintage Console EQ|Vintage Drive|Vintage Graphic EQ|Vintage Tube EQ|Vocal Transformer|Wham"
).split("|"))
# short forms seen on slots in this user's projects
SLOT_NAMES = {"Pitch Correction": "PitchCor", "Adaptive Limiter": "AdLimit", "Linear Phase EQ": "Linear EQ",
              "Vintage Tube EQ": "Tube EQ"}
BUTTONS = {"mute": "mute", "solo": "solo", "arm": "record", "monitor": "monitoring"}  # names on the strip
SWITCHES = tuple(BUTTONS)
FIELDS = {"new-track": ("kind", "name"), "duplicate-track": ("track", "name"), "rename": ("track", "to"),
          "fader": ("track", "db"), "pan": ("track", "value"), "add-plugin": ("track", "plugin"),
          "output": ("track", "to"), **{s: ("track", "on") for s in SWITCHES}}
OPTIONAL = {"add-plugin": ("channels",)}


# --- the list ---

def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_job(job):
    """Why this job cannot be done, or None."""
    if not isinstance(job, dict) or not isinstance(job.get("job"), str) or job["job"] not in FIELDS:
        return f"unknown job; the jobs are {', '.join(FIELDS)}"
    kind, needed = job["job"], FIELDS[job["job"]]
    extra = set(job) - {"job", *needed, *OPTIONAL.get(kind, ())}
    missing = [f for f in needed if f not in job]
    if missing or extra:
        return f"needs {', '.join(needed)}" + (f"; does not take {', '.join(sorted(extra))}" if extra else "")
    for field in ("track", "name", "plugin", "channels") + (("to",) if kind in ("rename", "output") else ()):
        text = job.get(field, "x")
        if not isinstance(text, str) or not text.strip() or text != text.strip() or not text.isprintable():
            return f"{field} must be a plain name"
    if kind == "new-track" and job["kind"] not in ("audio", "instrument"):
        return "kind must be audio or instrument"
    if kind in SWITCHES and not isinstance(job["on"], bool):
        return "on must be true or false"
    if kind == "fader" and not (is_number(job["db"]) and -60 <= job["db"] <= 6):
        return "db must be from -60 to 6"
    if kind == "pan" and not (type(job["value"]) is int and -64 <= job["value"] <= 63):
        return "value must be a whole number from -64 to 63"
    if kind == "output" and not re.fullmatch(r"Stereo Out|Bus ([1-9]|[1-9]\d|1\d\d|2[0-4]\d|25[0-6])", job["to"]):
        return 'to must be "Stereo Out" or "Bus N"'
    if kind == "add-plugin" and job["plugin"] not in EFFECTS:
        return f"{job['plugin']} is not one of Logic's own effects, written in full: {BY_HAND}"
    return None


def words(job):
    kind = job["job"]
    if kind == "new-track":
        return f"make a new {job['kind']} track named {job['name']!r}"
    if kind == "duplicate-track":
        return f"duplicate {job['track']!r} with its settings, named {job['name']!r}"
    if kind == "rename":
        return f"rename {job['track']!r} to {job['to']!r}"
    if kind == "fader":
        return f"set the fader of {job['track']!r} to {job['db']} dB"
    if kind == "pan":
        return f"set the pan of {job['track']!r} to {job['value']}"
    if kind == "add-plugin":
        shape = f" ({job['channels']})" if "channels" in job else ""
        return f"add {job['plugin']}{shape} in the first empty slot of {job['track']!r}"
    if kind == "output":
        return f"send the output of {job['track']!r} to {job['to']}"
    label = {"arm": "record arm", "monitor": "input monitoring"}.get(kind, kind)
    return f"turn {label} {'on' if job['on'] else 'off'} on {job['track']!r}"


def code(jobs, record, name):
    """Belongs to one saved list: the same jobs planned again get another code, so they need another approval."""
    text = json.dumps([str(Path(record).resolve()), name, jobs], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def show(jobs):
    return "\n".join(f"{i}. {words(job)}" for i, job in enumerate(jobs, 1))


def plan(record, text):
    try:
        jobs = json.loads(text)
    except ValueError as error:
        raise SystemExit(f"not a JSON list: {error}; nothing planned")
    if not isinstance(jobs, list) or not jobs:
        raise SystemExit("give a list with at least one job; nothing planned")
    wrong = [f"job {i}: {problem}" for i, problem in enumerate(map(check_job, jobs), 1) if problem]
    if wrong:
        raise SystemExit("\n".join(wrong) + "\nnothing planned")
    folder = Path(record).resolve().parent
    number = 1 + max([int(p.stem.split("-")[1]) for p in folder.glob("intern-*.json")
                      if re.fullmatch(r"intern-\d+", p.stem)], default=0)
    path = folder / f"intern-{number}.json"
    with path.open("x") as handle:
        json.dump(jobs, handle, indent=1, ensure_ascii=False)
    print(f"{show(jobs)}\nlist: {path.name}\ncode: {code(jobs, record, path.name)}")


def load_plan(record, name, given):
    if not re.fullmatch(r"intern-\d+\.json", name):
        raise SystemExit("name the list as plan printed it, such as intern-1.json; nothing done")
    path = Path(record).resolve().parent / name
    try:
        jobs = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        raise SystemExit(f"cannot read {path}: {error}; nothing done")
    if code(jobs, record, name) != given or any(map(check_job, jobs)):
        raise SystemExit("the code does not fit this list: it is not the one that was shown. Nothing done")
    return path, jobs


def check_names(jobs, names, where="the Mixer", kinds=tuple(FIELDS)):
    """Follow the list through the names Logic shows now. Any missing or repeated name refuses the whole list."""
    names, wrong = list(names), []
    for i, job in enumerate(jobs, 1):
        track, new = job.get("track"), job.get("name") or (job["to"] if job["job"] == "rename" else None)
        if track is not None and job["job"] in kinds and names.count(track) != 1:
            wrong.append(f"job {i}: {names.count(track)} tracks in {where} are named {track!r}")
            continue
        if job["job"] == "rename":
            names.remove(track)
        if new is not None:
            if new in names:
                wrong.append(f"job {i}: there is already a track named {new!r}")
            names.append(new)
    if wrong:
        raise SystemExit("\n".join(wrong) + f"\nnothing done. Shown in {where}: {', '.join(names)}")


# --- Logic ---

class Server:
    """The pinned logic-pro-mcp, started for one run. Only the calls below are ever sent."""

    def __init__(self, command=(SERVER,)):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.number, self.buffer = 0, b""
        info = self.ask("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                       "clientInfo": {"name": "logic-intern", "version": "1"}})
        version = info.get("serverInfo", {}).get("version")
        if version != SERVER_VERSION:
            self.close()
            raise SystemExit(f"logic-pro-mcp is {version}, these jobs were written for {SERVER_VERSION}; nothing done")
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def ask(self, method, params, timeout=90):
        self.number += 1
        self.send({"jsonrpc": "2.0", "id": self.number, "method": method, "params": params})
        end = time.monotonic() + timeout
        while True:
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                reply = json.loads(line) if line.strip() else {}
                if reply.get("id") == self.number and "method" not in reply:
                    if "error" in reply:
                        raise SystemExit(f"the server refused {method}: {reply['error']}")
                    return reply["result"]
            if not select.select([self.process.stdout], [], [], max(0, end - time.monotonic()))[0]:
                raise SystemExit(f"no answer to {method} in {timeout} s: look at the screen")
            chunk = self.process.stdout.read1(65536)
            if not chunk:
                raise SystemExit("the server stopped: look at the screen")
            self.buffer += chunk

    def call(self, tool, command, params):
        result = self.ask("tools/call", {"name": tool, "arguments": {"command": command, "params": params}})
        text = " ".join(c.get("text", "") for c in result.get("content", []))
        try:
            reply = json.loads(text)
        except ValueError:
            reply = {}
        if isinstance(reply, dict) and reply.get("error") == "operation_timeout" and reply.get("effect_unknown"):
            time.sleep(16)  # it takes no other change for 15 s
            return {"state": "unknown"}  # often done all the same: the caller reads Logic and decides
        if result.get("isError") or not isinstance(reply, dict) or reply.get("state") == "C":
            raise SystemExit(f"{command} was refused: {text[:400]}")
        return reply

    def resource(self, uri, key, seconds=45):  # it looks at the Mixer only every 12 to 20 s
        """The list, once the server has a fresh one: it can hand out an empty or old copy, above all after starting."""
        end = time.monotonic() + seconds
        while True:
            found = json.loads(self.ask("resources/read", {"uri": uri})["contents"][0]["text"])
            if found.get(key) and "stale" not in str(found.get("data_source")):
                return found[key]
            if time.monotonic() > end:
                raise SystemExit(f"the server has no fresh list for {uri} after {seconds} s")
            time.sleep(0.5)

    def mixer(self):
        return self.resource("logic://mixer", "strips")

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()


def wait_for(read, good, seconds=10):
    """Read until good(value). Return the last value either way."""
    end = time.monotonic() + seconds
    while True:
        value = read()
        if good(value) or time.monotonic() > end:
            return value
        time.sleep(0.1)


def added(before, after):
    """Every index that could be the one new item, everything else unchanged. Equal neighbours give more than one."""
    return [i for i in range(len(after)) if after[:i] + after[i + 1:] == before]


def is_short_for(shown, full):
    """Logic cuts slot names to 10 letters and has its own short forms. An unknown form fails: add it once seen."""
    return shown in (full, full[:10], SLOT_NAMES.get(full))


ROUTE = re.compile(r"(Input|Output|Bus) \d|Stereo Out|No (Input|Output)|Surround")


def route_buttons(logic, strip):
    """(input, output) buttons of a strip, None where it has none. They are named by their value, so they are found by
    their neighbours: the output follows "group", the input follows "channel mode"."""
    found, before = {}, None
    for element in logic.kids(strip):
        name = logic.get(element, "AXDescription")
        if before in ("group", "channel mode") and ROUTE.match(str(name)):
            found[before] = element
        before = name
    return found.get("channel mode"), found.get("group")


def route(logic, strip):
    """(input, output) as the strip shows them."""
    return tuple(None if b is None else logic.get(b, "AXDescription") for b in route_buttons(logic, strip))


def drawn(logic, strip):
    """False while the strip is scrolled out of the Mixer window: Logic then gives placeholders, not its real state."""
    return not {"input", "output"} & {logic.get(k, "AXDescription") for k in logic.kids(strip)}


def same(before, now):
    """No strip that could be read both times has changed."""
    return (len(before) == len(now) and all(a == b and (x is None or y is None or x == y)
                                            for (a, x), (b, y) in zip(before, now)))


def alerts(logic):
    """The text of every alert Logic shows. They are only reported: the user answers them."""
    return [" ".join(str(t) for k in logic.kids(w) if logic.get(k, "AXRole") == "AXStaticText" and (t := logic.get(k, "AXValue")))
            for w in logic.windows() if logic.get(w, "AXDescription") == "alert"]


def key(logic, code):
    """One key press, sent to Logic only."""
    import Quartz
    pid = logic.ax.AXUIElementGetPid(logic.app, None)[1]
    for pressed in (True, False):
        Quartz.CGEventPostToPid(pid, Quartz.CGEventCreateKeyboardEvent(None, code, pressed))


def leaves(logic, menu):
    """The items of a menu and its submenus that can be chosen: (title, item)."""
    for item in logic.kids(menu):
        below = [k for k in logic.kids(item) if logic.get(k, "AXRole") == "AXMenu"]
        for submenu in below:
            yield from leaves(logic, submenu)
        if not below:
            yield str(logic.get(item, "AXTitle")), item


def pick_output(logic, strip, to):
    """Choose an output in the strip's own menu, and leave no menu open: an open menu blocks all of Logic."""
    area, button = logic.get(strip, "AXParent"), route_buttons(logic, strip)[1]
    if button is None:
        raise SystemExit("the strip has no output button; nothing changed")

    def menus():
        return [k for k in logic.kids(area) if logic.get(k, "AXRole") == "AXMenu"]

    if menus():
        raise SystemExit("a menu is open in the Mixer: close it by hand; nothing changed")
    logic.ax.AXUIElementSetMessagingTimeout(button, 1.0)  # the press does not return while the menu is open
    logic.press(button)
    opened = wait_for(menus, bool, 5)
    if len(opened) != 1:
        raise SystemExit("the output menu did not open; nothing changed")
    title = "Stereo Output" if to == "Stereo Out" else to
    fits = [item for name, item in leaves(logic, opened[0]) if name == title or name.startswith(f"{title} → ")]
    if len(fits) == 1:
        logic.press(fits[0])
        wait_for(menus, lambda m: not m, 3)  # it closes by itself: an Escape after that would reach Logic's window
    for _ in range(5):  # one Escape for each open level
        if not wait_for(menus, lambda m: not m, 1):
            break
        key(logic, 53)
    if menus():
        raise SystemExit("the output menu is still open: close it by hand")
    if len(fits) != 1:
        raise SystemExit(f"{len(fits)} items of the output menu fit {to}; nothing changed")


KEYBOARD_AT = ("Tracks", "Tracks header", "Tracks contents", "Mixer")  # there, up and down only select a track


class Headers:
    """The track headers of the main window. Accessibility cannot select a track, so this uses the arrow keys."""

    def __init__(self, logic, project):
        self.logic, self.title = logic, f"{project} - Tracks"

    def window(self):
        found = [w for w in self.logic.windows() if self.logic.get(w, "AXTitle") == self.title]
        if len(found) != 1:
            raise SystemExit(f"no window {self.title!r}")
        return found[0]

    def rows(self, element=None, depth=0):
        element = element or self.window()
        if self.logic.get(element, "AXDescription") == "Tracks header":
            return self.logic.kids(element)
        if depth < 9 and self.logic.get(element, "AXRole") in ("AXWindow", "AXGroup", "AXSplitGroup", "AXScrollArea"):
            for child in self.logic.kids(element):
                found = self.rows(child, depth + 1)
                if found:
                    return found
        return []

    def names(self):
        """The track names from top to bottom. A closed stack hides its tracks."""
        return [next((str(self.logic.get(k, "AXDescription")) for k in reversed(self.logic.kids(row))
                      if self.logic.get(k, "AXRole") == "AXTextField"), "") for row in self.rows()]

    def selected(self):
        return [i for i, row in enumerate(self.rows()) if self.logic.get(row, "AXSelected")]

    def ready(self):
        """Logic is in front and the keyboard is where an arrow key can only select a track."""
        get, app = self.logic.get, self.logic.app
        window, element = get(app, "AXFocusedWindow"), get(app, "AXFocusedUIElement")
        return bool(get(app, "AXFrontmost") and window and element and get(window, "AXTitle") == self.title
                    and get(element, "AXRole") == "AXGroup" and get(element, "AXDescription") in KEYBOARD_AT)

    def focus(self):
        """Put the keyboard in the tracks area, as bounce.applescript does. A click on a track's name leaves it in a text field."""
        get, kids = self.logic.get, self.logic.kids
        for outer in kids(self.window()):
            for inner in kids(outer) if get(outer, "AXDescription") == "Tracks" else ():
                if get(inner, "AXRole") == "AXGroup" and get(inner, "AXDescription") == "Tracks":
                    self.logic.ax.AXUIElementSetAttributeValue(inner, "AXFocused", True)

    def arrow(self, down):
        key(self.logic, 125 if down else 126)

    def front(self):
        subprocess.run(["osascript", "-e", 'tell application "Logic Pro" to activate'], timeout=20, check=True)
        window = self.window()
        self.logic.ax.AXUIElementPerformAction(window, "AXRaise")
        self.logic.ax.AXUIElementSetAttributeValue(window, "AXMain", True)

    def select(self, index):
        """Make this the only selected track, one read-back step at a time."""
        self.front()
        now = self.selected()
        for _ in range(500):
            if now == [index]:
                return
            if len(now) != 1:
                raise SystemExit(f"{len(now)} tracks are selected: select one by hand; nothing changed")
            if not wait_for(self.ready, bool, 1):
                self.focus()
            if not wait_for(self.ready, bool, 3):
                raise SystemExit("the keyboard is not in the tracks area or the Mixer pane of the main window: click an "
                                 "empty place there; nothing changed")
            wanted = [now[0] + (1 if index > now[0] else -1)]
            self.arrow(index > now[0])
            now = wait_for(self.selected, lambda s: s == wanted, 3)
            if now != wanted:
                raise SystemExit(f"an arrow key selected {now}, not {wanted}; nothing changed")
        raise SystemExit("could not reach the track; nothing changed")


def press_menu(logic, menu, item):
    """Press one item of Logic's menu bar, found by its exact title."""
    bar = logic.get(logic.app, "AXMenuBar")
    found = [i for m in logic.kids(bar) if logic.get(m, "AXTitle") == menu for i in logic.kids(logic.kids(m)[0])
             if logic.get(i, "AXTitle") == item and logic.get(i, "AXEnabled")]
    if len(found) != 1:
        raise SystemExit(f"no usable menu item {menu} > {item}; nothing changed")
    logic.press(found[0])


class Worker:
    def __init__(self, record, logic, server):
        self.record, self.logic, self.server = record, logic, server

    def project(self):
        return logic_ax.check_copy(self.record, self.logic.open_projects()).stem

    def rows(self):
        """(name, [plug-ins]) of every Mixer strip, None if not drawn. Logic cuts a name to 10 letters once the plug-in
        has loaded."""
        strips = self.logic.strips(self.project())
        return [(name, [row[1][:10] for row in rows] if drawn(self.logic, strip) else None)
                for strip, (_, name, rows) in zip(strips, inserts.inserts(self.logic, self.project()))]

    def readable(self):
        try:
            return bool(self.project() and self.logic.strips(self.project()))
        except SystemExit:
            return False

    def names(self):
        return [name for name, _ in self.rows()]

    def routes(self):
        """(name, (input, output)) of every Mixer strip, None if not drawn."""
        return [(logic_ax.strip_name(self.logic, s), route(self.logic, s) if drawn(self.logic, s) else None)
                for s in self.logic.strips(self.project())]

    def scroll_to(self, index):
        """The Mixer scrolls when the selection changes, so step to the next track and back."""
        headers = Headers(self.logic, self.project())
        headers.select(index - 1 if index else 1)
        headers.select(index)

    def names_after(self, good, index):
        """The Mixer's names, once they are good. A strip out of view keeps its old name until it is scrolled to."""
        now = wait_for(self.names, good, 3)
        if not good(now):
            self.scroll_to(index)
            now = wait_for(self.names, good)
        return now

    def bring_into_view(self, name):
        def seen():
            strips = self.logic.strips(self.project())
            names = [logic_ax.strip_name(self.logic, s) for s in strips]
            return drawn(self.logic, strips[logic_ax.find_strip(names, name, None)])

        if not seen():
            self.scroll_to(self.select(name))
            if not wait_for(seen, bool):
                raise SystemExit(f"{name!r} is not shown in the Mixer window: scroll to it by hand; nothing changed")

    def tracks(self):
        return Headers(self.logic, self.project()).names()

    def select(self, name):
        names = self.tracks()
        if names.count(name) != 1:
            raise SystemExit(f"{names.count(name)} tracks named {name!r} are visible in the tracks area (a closed stack "
                             "hides its tracks)")
        Headers(self.logic, self.project()).select(names.index(name))
        return names.index(name)

    def do(self, job):
        self.project()  # the right copy, and only it, directly before every job
        if "track" in job:
            self.bring_into_view(job["track"])
        return getattr(self, job["job"].replace("-", "_"))(job)

    def new_track(self, job):
        # Logic's own menu: the server makes the track too, but then times out checking it when a stack is closed
        item = "New Audio Track" if job["kind"] == "audio" else "New Software Instrument Track"

        def make():
            Headers(self.logic, self.project()).front()
            press_menu(self.logic, "Track", item)

        return self.make(make, job["name"])

    def duplicate_track(self, job):
        index = self.select(job["track"])
        original = dict(self.rows())[job["track"]], dict(self.routes())[job["track"]]  # now, while it is in view
        done = self.make(lambda: self.server.call("logic_tracks", "duplicate", {"index": index, "expected_name": job["track"]}),
                         job["name"], below=index)
        self.bring_into_view(job["name"])
        plugins, routes = dict(self.rows()), dict(self.routes())
        for label, old, now in zip(("plug-ins", "input and output"), original, (plugins, routes)):
            if now[job["name"]] != old:
                raise SystemExit(f"{label} differ: {old} and {now[job['name']]}")
        return f"{done}; plug-ins {plugins[job['name']]}; input {routes[job['name']][0]}, output {routes[job['name']][1]}"

    def make(self, action, name, below=None):
        before = self.tracks()
        strips = self.names()
        action()
        wait_for(self.readable, bool, 60)  # Logic shows no project window while it loads a new track's instrument
        after = wait_for(self.tracks, lambda now: added(before, now))
        found = added(before, after)
        if below is not None and found == [below, below + 1]:
            found = [below + 1]  # original and copy still share a name: Logic puts the copy below
        if len(found) != 1:
            raise SystemExit(f"cannot tell which track is the new one, so nothing was renamed; before {before}, now {after}")
        index = found[0]
        if after[index] != name:
            Headers(self.logic, self.project()).select(index)
            self.server.call("logic_tracks", "rename", {"index": index, "name": name})
        return self.named(after[:index] + [name] + after[index + 1:], index, len(strips) + 1)

    def named(self, wanted, index, strips):
        """Every track header as wanted, and this one's new name once in a Mixer of so many strips. Other names in the
        Mixer are not compared: those of strips out of view can be old."""
        name, heads = wanted[index], wait_for(self.tracks, lambda t: t == wanted)
        if heads != wanted:
            raise SystemExit(f"the tracks should be {wanted}, they are {heads}")

        def right(names):
            return len(names) == strips and names.count(name) == 1

        now = self.names_after(right, index)
        if not right(now):
            raise SystemExit(f"the Mixer should have {strips} strips, one of them {name!r}; it shows {now}")
        return f"the Mixer shows {name!r}"

    def rename(self, job):
        index, before, strips = self.select(job["track"]), self.tracks(), len(self.names())
        self.server.call("logic_tracks", "rename", {"index": index, "name": job["to"]})
        return self.named(before[:index] + [job["to"]] + before[index + 1:], index, strips)

    def set_strip(self, job, **value):
        args = SimpleNamespace(**{"name": job["track"], "track": None, "mute": None, "pan": None, "fader_db": None, **value})
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                logic_ax.write(self.logic, self.logic.strips(self.project()), args)
        except SystemExit as stop:
            if stop.code != 0:
                raise SystemExit(out.getvalue().strip() or str(stop.code))
        return out.getvalue().strip()

    def fader(self, job):
        return self.set_strip(job, fader_db=job["db"])

    def pan(self, job):
        return self.set_strip(job, pan=job["value"])

    def button(self, job):
        """Looked up anew each time: Logic redraws a strip when it is armed, and the old button is then dead."""
        strips = self.logic.strips(self.project())
        strip = strips[logic_ax.find_strip([logic_ax.strip_name(self.logic, s) for s in strips], job["track"], None)]
        return self.logic.control(strip, BUTTONS[job["job"]])

    def reads(self, job):
        button = self.button(job)
        return None if button is None else str(self.logic.get(button, "AXValue"))

    def switch(self, job):
        before, want = self.reads(job), "on" if job["on"] else "off"
        if before not in ("on", "off"):
            raise SystemExit(f"{job['track']!r} has no readable {BUTTONS[job['job']]} button")
        if before != want:
            self.logic.press(self.button(job))
        after = wait_for(lambda: self.reads(job), lambda now: now == want)
        if after != want:
            raise SystemExit(f"was {before}, reads {after}")
        return f"was {before}, reads {after}"

    mute = solo = arm = monitor = switch

    def strip_index(self, name):
        """The strip's number, only if the server and this script see the same strips in the same order."""
        Headers(self.logic, self.project()).front()  # the server reads the pane only while this window is in front
        self.server.call("logic_plugins", "get_inventory", {"track": 0, "reveal_mixer": True})  # opens the pane

        def server_names():
            return [s["name"] for s in self.server.mixer()]

        seen, own = server_names(), self.names()
        old = [mine for its, mine in zip(seen, own) if its != mine] if len(seen) == len(own) else []
        for renamed in old:  # the pane scrolls on its own, and keeps the old name of a strip out of its view
            self.scroll_to(self.select(renamed))
        if old:
            seen = wait_for(server_names, lambda names: names == own, 45)
        if seen != own:
            raise SystemExit(f"the server sees other Mixer strips than the Mixer window shows, so a number could mean "
                             f"another track; not changed. Server: {seen}; window: {own}")
        return logic_ax.find_strip(own, name, None)

    def add_plugin(self, job):
        index, before = self.strip_index(job["track"]), self.rows()
        params = {"track": index, "plugin_name": job["plugin"], "confirmed": True}
        if "channels" in job:
            params["configuration"] = job["channels"]
        reply = self.server.call("logic_mixer", "insert_plugin", params)

        def right(rows):
            new = added(before[index][1], rows[index][1] or []) if len(rows) == len(before) else []
            return (bool(new) and is_short_for(rows[index][1][new[0]], job["plugin"])
                    and same(before[:index] + before[index + 1:], rows[:index] + rows[index + 1:]))

        now = wait_for(self.rows, right)
        if not right(now) or reply.get("state") not in ("A", "unknown"):
            raise SystemExit(f"plug-ins were {before[index]}, now {now[index:index + 1]}; server: {json.dumps(reply)[:300]}")
        return f"plug-ins now {now[index][1]}"

    def output(self, job):
        Headers(self.logic, self.project()).front()
        strips, before, to = self.logic.strips(self.project()), self.routes(), job["to"]
        index = logic_ax.find_strip([n for n, _ in before], job["track"], None)
        source, old = before[index][1]
        wanted = before[:index] + [(job["track"], (source, to))] + before[index + 1:]

        def new_aux(now):
            """The strips besides the wanted ones. Logic makes an aux for a bus that had none."""
            extra = added([n for n, _ in wanted], [n for n, _ in now])
            rest = [row for i, row in enumerate(now) if i not in extra]
            return [now[i] for i in extra] if same(wanted, rest) else None

        def right(now):
            extra = new_aux(now)
            return ((job["track"], (source, to)) in now and extra is not None
                    and (not extra or len(extra) == 1 and (extra[0][1] is None or extra[0][1][0] == to)))

        if old != to:
            pick_output(self.logic, strips[index], to)
        now = wait_for(self.routes, right)
        if not right(now):
            raise SystemExit(f"input and output were {before[index]}, now {now}")
        made = "".join(f"; Logic made the strip {n!r} for it" for n, _ in new_aux(now))
        return f"output was {old}, reads {to}{made}"


def undone_later(worker, jobs):
    """Switches that a later job turned back: Logic clears the mute of a track that is soloed, for example."""
    last = {}
    for job in jobs:
        if job["job"] == "rename":
            for key in [k for k in last if k[0] == job["track"]]:
                last[(job["to"], key[1])] = {**last.pop(key), "track": job["to"]}
        elif job["job"] in SWITCHES:
            last[(job["track"], job["job"])] = job
    changed = []
    for job in last.values():
        try:
            worker.bring_into_view(job["track"])  # out of view Logic gives a placeholder, not the switch
            now = worker.reads(job)
        except SystemExit:
            now = "nothing (not in view)"
        if now != ("on" if job["on"] else "off"):
            changed.append(f"{words(job)}: reads {now} now")
    return changed


def run(record, path, jobs, logic, server):
    worker = Worker(record, logic, server)
    result = path.with_name(path.stem + "-result.json")
    if result.exists():
        raise SystemExit(f"this list was already started, see {result.name}: make a new plan; nothing done")
    rows, heads = worker.rows(), worker.tracks()
    check_names(jobs, [name for name, _ in rows])
    check_names(jobs, heads, "the tracks area", IN_TRACKS_AREA)
    old = sorted({name for name, plugins in rows if plugins is None and heads.count(name) != 1
                  and name in [job.get("track") for job in jobs]})
    if old:
        raise SystemExit(f"{', '.join(old)}: out of view in the Mixer and not in the tracks area, so the name can be old; "
                         "nothing done. Scroll the Mixer to it, then use list")
    log, start = [], time.monotonic()

    def note(ok, answer):
        entry = {"job": words(job), "ok": ok, "read": answer}
        result.write_text(json.dumps([*log, entry], indent=1, ensure_ascii=False))
        return entry

    with result.open("x") as handle:
        handle.write("[]")
    for i, job in enumerate(jobs, 1):
        note(None, "started, no result: look at Logic")  # stays if this process is cut off
        try:
            if time.monotonic() - start > MAX_SECONDS:
                raise SystemExit(f"not started: the list took over {MAX_SECONDS} s; plan the rest again")
            if alerts(logic):
                raise SystemExit("not started: Logic shows an alert")
            answer, ok = worker.do(job), True
        except SystemExit as stop:
            answer, ok = str(stop.code), False
        except Exception as error:  # a half-read window must still end in a clear report
            answer, ok = f"{type(error).__name__}: {error}", False
        shown = alerts(logic)
        if shown:
            answer += f". Logic says: {'; '.join(shown)} (still open: the user answers it)"
        log.append(note(ok, answer))
        print(f"{i}. {'DONE' if ok else 'FAILED'}: {words(job)}: {answer}")
        if not ok or shown:
            for later, rest in enumerate(jobs[i:], i + 1):
                print(f"{later}. NOT DONE: {words(rest)}")
            if ok:
                raise SystemExit("stopped: Logic shows an alert. The jobs marked DONE are done")
            raise SystemExit("stopped. If the failed job had started, it may have changed something: look at Logic, then use list")
    changed = undone_later(worker, jobs)
    if changed:
        raise SystemExit("every job was done, but a later one turned this back:\n" + "\n".join(changed))
    print("all done. Not saved: the user saves")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json of the copy")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("plan").add_argument("jobs", help="JSON list of jobs")
    runner = commands.add_parser("run")
    runner.add_argument("plan")
    runner.add_argument("--code", required=True)
    args = parser.parse_args(argv)
    if args.command == "plan":
        if not Path(args.record).is_file():
            raise SystemExit(f"no copy record at {args.record}; nothing planned")
        return plan(args.record, args.jobs)
    if args.command == "run":
        path, jobs = load_plan(args.record, args.plan, args.code)
    logic_ax.load_record(args.record)  # fail before touching Logic
    logic = logic_ax.Logic()
    project = logic_ax.check_copy(args.record, logic.open_projects()).stem
    if args.command == "list":
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            logic_ax.read(logic, logic.strips(project))
        plugins = [[r[1] for r in rows] for _, _, rows in inserts.inserts(logic, project)]
        strips = logic.strips(project)
        for row, names, strip in zip(json.loads(out.getvalue()), plugins, strips):
            if not drawn(logic, strip):
                print(json.dumps({"track": row["name"], "not shown": "scroll the Mixer to it, then list again"},
                                 ensure_ascii=False))
                continue
            record, (source, target) = logic.control(strip, "record"), route(logic, strip)
            print(json.dumps({"track": row["name"], "fader": row["fader"], "pan": row["pan"], "mute": row["mute"],
                              "solo": row["solo"], "arm": None if record is None else str(logic.get(record, "AXValue")),
                              "input": source, "output": target, "plug-ins": names}, ensure_ascii=False))
        return None
    server = Server()
    try:
        run(args.record, path, jobs, logic, server)
    finally:
        server.close()


if __name__ == "__main__":
    main()
