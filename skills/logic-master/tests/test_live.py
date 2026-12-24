"""live.py with Logic, Accessibility, AppleScript and the mouse faked. The AppleScripts are compiled and read,
never run."""
import json
import re
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import live  # noqa: E402

real_strips, real_point, real_mouse, real_osascript = live.strips, live.point, live.mouse, live.osascript
real_peak = live.sample_peak
NAME = "song - master v1"
TRACKS = f"{NAME} - Tracks"


def rows(**changes):
    names = ["RAW", "MASTERED", "AUTO MASTER", "COMP 1", "COMP 2", "Stereo Out", "Master"]
    out = [{"name": n, "fader": "0.0 dB", "solo": "off",
            "mute": "off" if n in ("MASTERED", "Stereo Out", "Master") else "on"} for n in names]
    for row in out:
        row.update(changes.get(row["name"].replace(" ", "_"), {}))
    return out


def under(texts, role="AXStaticText", title=TRACKS, position=(0, 0), element="field"):
    return {"element": element, "chain": [(role, texts)], "title": title, "position": position}


class Element(dict):
    __hash__ = object.__hash__


class FakeLogic:
    """Frontmost app with one focused text field under the point."""

    def __init__(self, state):
        self.state, self.app = state, Element(AXFrontmost=True)
        self.field = Element(AXRole="AXTextField", AXValue="0.0")
        self.app["AXFocusedUIElement"] = self.field
        self.ax = types.SimpleNamespace(AXUIElementSetAttributeValue=self.put)
        self.takes_value = True

    def put(self, element, attribute, value):
        if self.takes_value:
            element[attribute] = value

    def get(self, element, attribute):
        return element.get(attribute)

    def open_projects(self):
        return self.state["open"]

    def windows(self):
        return [Element(AXTitle=TRACKS), Element(AXTitle="Bounce")]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    template = tmp_path / "templates" / "master session.logicx"
    folder = tmp_path / NAME
    copy = folder / f"{NAME}.logicx"
    template.mkdir(parents=True), copy.mkdir(parents=True), (folder / "bounces").mkdir()
    record = folder / "copy-record.json"
    record.write_text(json.dumps({"original": str(template), "copy": str(copy)}))
    mix = tmp_path / "mix.wav"
    mix.write_bytes(b"x")
    state = {"open": [str(copy)], "documents": str(copy), "rows": rows(), "calls": [], "info": None,
             "made": {"codec": "pcm_f32le", "rate": 44100, "channels": 2, "seconds": 256.0},
             "mix": {"codec": "pcm_f32le", "rate": 44100, "channels": 2, "seconds": 254.25},
             "peak": -1.0, "mix_end": 249.5, "approved_peak": -1.0}
    logic = FakeLogic(state)

    def osascript(*args, **options):
        if args[-1] == live.DOCUMENTS:
            return state["documents"]
        state["calls"].append(args)
        return "false" if "save (first document whose path is (item 1 of argv))" in args else "ok"

    def point(fake, x, y, menu=False):
        info = state["info"] or under(["MASTERED"], element=logic.field)
        return {**info, "title": None, "position": None} if menu else info

    def mouse(x, y, clicks, hover, check):
        for _ in range(clicks):
            check()
            state["calls"].append(("mouse", x, y, hover))

    monkeypatch.setattr(live.logic_ax, "Logic", lambda: logic)
    monkeypatch.setattr(live, "strips", lambda fake, project: state["rows"])
    monkeypatch.setattr(live, "osascript", osascript)
    monkeypatch.setattr(live, "wait_stable", lambda path: None)
    monkeypatch.setattr(live, "probe", lambda path: state["mix"] if Path(path) == mix else state["made"])
    monkeypatch.setattr(live, "sound",
                        lambda path, seconds: (state["peak"], state["mix_end"] if Path(path) == mix else seconds))
    monkeypatch.setattr(live, "sample_peak", lambda path: state["approved_peak"])
    monkeypatch.setattr(live, "point", point)
    monkeypatch.setattr(live, "mouse", mouse)
    monkeypatch.setattr(live.time, "sleep", lambda seconds: None)

    def run(*args):
        try:
            live.main(["--record", str(record), *args])
        except SystemExit as stop:
            return str(stop.code)
        return ""

    def bounce(name="stage0", *extra, seconds="256"):
        return run("bounce", str(folder / "bounces" / f"{name}.wav"), "1", "129", "--mix", str(mix),
                   "--seconds", seconds, *extra)

    state.update(run=run, bounce=bounce, folder=folder, template=template, copy=copy, logic=logic)
    return state


def keys(state):
    """The key actions that were sent, in order."""
    return [a for call in state["calls"] for a in call if isinstance(a, str) and a.startswith(("keystroke", "key code"))]


def bounce_call(state):
    return next((c for c in state["calls"] if c[0].endswith("bounce_master.applescript")), None)


# --- which project ---

@pytest.mark.parametrize("command", [["save"], ["close-plugins"], ["controls-view"], ["click", "--x", "1", "--y", "1"]])
def test_every_command_refuses_the_original(setup, command):
    setup["open"] = [str(setup["template"])]
    assert "original is open" in setup["run"](*command)
    assert setup["calls"] == []


@pytest.mark.parametrize("command", [["save"], ["controls-view"], ["click", "--x", "1", "--y", "1"]])
def test_an_untitled_project_stops_all_writing(setup, command):
    setup["documents"] = f"{setup['copy']}\nuntitled\n"
    out = setup["run"](*command)
    assert "only the copy may be open" in out and setup["calls"] == []


def test_save_names_the_copy_not_the_front_document(setup):
    assert setup["run"]("save") == ""
    call = setup["calls"][-1]
    assert "save (first document whose path is (item 1 of argv))" in call and call[-1] == str(setup["copy"])
    assert not any("save document 1" in a for a in call)


def test_an_error_names_what_is_open(setup):
    out = setup["run"]("import", "/nowhere.wav")
    assert "not found" in out and "open windows" in out and "Bounce" in out and "Read the state again" in out


# --- clicks and typing ---

def test_click_and_type_reads_back_before_return(setup):
    assert setup["run"]("click", "--x", "5", "--y", "6", "--clicks", "2", "--type", "6.0") == ""
    assert setup["logic"].field["AXValue"] == "6.0"
    assert keys(setup) == ["key code 36"]  # set through Accessibility: nothing typed
    assert any("frontmost of process" in a for a in setup["calls"][-1])


@pytest.mark.parametrize("break_it, message", [
    (lambda s: s["logic"].app.update(AXFocusedUIElement=None), "no text field has focus"),
    (lambda s: s["logic"].field.update(AXRole="AXButton"), "no text field has focus"),
    (lambda s: s.update(info=under(["MASTERED"], element=Element(AXRole="AXStaticText"))),
     "not the one under the point")])
def test_nothing_is_typed_without_the_expected_field(setup, break_it, message):
    break_it(setup)
    assert message in setup["run"]("click", "--x", "5", "--y", "6", "--type", "6.0")
    assert keys(setup) == []


def test_a_field_that_will_not_take_the_value_is_not_confirmed(setup):
    setup["logic"].takes_value = False
    out = setup["run"]("click", "--x", "5", "--y", "6", "--type", "6.0")
    assert "reads '0.0'" in out and "NOT confirmed" in out
    assert keys(setup) == ["keystroke (item 1 of argv)"]  # typed into the verified field, but no Return


def test_hover_with_type_is_refused(setup):
    assert "needs a click" in setup["run"]("click", "--x", "1", "--y", "1", "--hover", "--type", "a")
    assert setup["calls"] == []


def test_menu_click_and_type_never_return_and_send_no_apple_event(setup):
    setup["info"] = under(["secong master limit"], role="AXMenuItem", element=setup["logic"].field)
    assert setup["run"]("click", "--menu", "--x", "5", "--y", "6", "--expect", "secong", "--type", "Deca") == ""
    assert setup["calls"] == [("mouse", 5.0, 6.0, False)]


def test_escape_only_when_logic_is_frontmost(setup):
    assert setup["run"]("escape") == ""
    assert any("frontmost of process" in a for a in setup["calls"][-1]) and keys(setup) == ["key code 53"]


@pytest.mark.parametrize("info, extra, message", [
    (under(["x"], title="other - Tracks"), [], "is in window"),
    (under(["RAW"]), ["--expect", "MASTERED"], "expected 'MASTERED'"),
    (under(["OK"], role="AXButton"), [], "give --expect"),
    (under(["OK, install"], role="AXButton"), ["--expect", "OK, install"], "never clicked")])
def test_click_refuses_before_the_mouse_moves(setup, info, extra, message):
    setup["info"] = info
    assert message in setup["run"]("click", "--x", "5", "--y", "6", *extra)
    assert not any(call[0] == "mouse" for call in setup["calls"])


@pytest.mark.parametrize("title", ["Don\u2019t Save", "Don't Save", "Save", "Replace", "Delete", "Buy Now",
                                   "Purchase", "Update All", "Install", "Discard Changes", "Revert to"])
def test_never_clicked_even_when_named(title):
    with pytest.raises(SystemExit, match="never clicked"):
        live.check_point(under([title], role="AXButton"), [TRACKS], title)


@pytest.mark.parametrize("change", ["moved", "covered", "behind"])
def test_each_click_is_rechecked(setup, monkeypatch, change):
    """A double click: after the first, the window moves, something covers the point, or Logic loses the front."""
    posted = []
    quartz = types.SimpleNamespace(
        kCGEventMouseMoved=5, kCGEventLeftMouseDown=1, kCGEventLeftMouseUp=2, kCGMouseButtonLeft=0,
        kCGMouseEventClickState=1, kCGHIDEventTap=0, CGEventSetIntegerValueField=lambda *a: None,
        CGEventCreateMouseEvent=lambda source, kind, at, button: kind)

    def post(tap, kind):
        posted.append(kind)
        if kind == 2:
            if change == "moved":
                setup["info"] = under(["MASTERED"], position=(40, 0))
            elif change == "covered":
                setup["info"] = under(["MASTERED"], title="another window")
            else:
                setup["logic"].app["AXFrontmost"] = False

    quartz.CGEventPost = post
    monkeypatch.setitem(sys.modules, "Quartz", quartz)
    monkeypatch.setattr(live, "mouse", real_mouse)
    out = setup["run"]("click", "--x", "5", "--y", "6", "--clicks", "2")
    assert posted == [5, 1, 2], out
    assert "nothing clicked" in out


@pytest.mark.parametrize("roles, ok", [(["AXMenuItem", "AXMenu"], True), (["AXTextField", "AXMenu"], True),
                                       (["AXMenuButton"], False), (["AXMenuBarItem", "AXMenuBar"], False)])
def test_menu_means_an_open_menu(roles, ok):
    element = None
    for role in reversed(roles):
        element = Element(AXRole=role, AXParent=element)
    ax = types.SimpleNamespace(AXUIElementCreateSystemWide=lambda: None, AXUIElementGetPid=lambda e, n: (0, 1),
                               AXUIElementCopyElementAtPosition=lambda *a: (0, element))
    logic = types.SimpleNamespace(ax=ax, app=None, get=lambda e, a: e.get(a))
    if ok:
        assert real_point(logic, 1, 1, True)["chain"][0][0] == roles[0]
    else:
        with pytest.raises(SystemExit, match="open menu"):
            real_point(logic, 1, 1, True)


def test_osascript_has_a_timeout(monkeypatch):
    def run(command, **options):
        assert options["timeout"] == 180
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(live.subprocess, "run", run)
    with pytest.raises(SystemExit, match="look at the screen"):
        real_osascript("-e", "x")


# --- bounce ---

@pytest.mark.parametrize("export, depth, dither, codec", [
    ([], "32", "None", "pcm_f32le"), (["--export"], "24", "POW-r #1", "pcm_s24le")])
def test_bounce_passes_the_exact_name_and_format(setup, export, depth, dither, codec):
    setup["made"]["codec"] = codec
    export = export + ["--approved", "picked.wav"] if export else []
    assert setup["bounce"]("stage0", *export) == ""
    out = setup["folder"].resolve() / "bounces"
    assert bounce_call(setup)[1:] == (NAME, str(out), "stage0.wav", "1", "129", depth, dither)


@pytest.mark.parametrize("key, value, message", [
    ("codec", "pcm_s24le", "not pcm_f32le"), ("rate", 48000, "the mix is 44100 Hz"),
    ("channels", 1, "1 channels"), ("seconds", 200.0, "shorter than the agreed")])
def test_a_wrong_bounce_is_reported(setup, key, value, message):
    setup["made"][key] = value
    assert message in setup["bounce"]()


def test_a_silent_bounce_is_reported(setup, monkeypatch):
    monkeypatch.setattr(live, "sound", lambda path, seconds: (-200.0 if "bounces" in str(path) else -1.0, 249.5))
    assert "silent" in setup["bounce"]()


def test_a_range_shorter_than_the_mix_is_not_bounced(setup):
    assert "sound until 249.5 s" in setup["bounce"](seconds="200")
    assert bounce_call(setup) is None


def test_bounce_never_overwrites_or_leaves_the_master_folder(setup, tmp_path):
    existing = setup["folder"] / "bounces" / "stage0.wav"
    existing.write_bytes(b"keep")
    assert "need a new .wav" in setup["bounce"]()
    assert "inside the master folder" in setup["run"]("bounce", str(tmp_path / "out.wav"), "1", "9", "--mix",
                                                      str(tmp_path / "mix.wav"), "--seconds", "256")
    assert setup["calls"] == [] and existing.read_bytes() == b"keep"


@pytest.mark.parametrize("change, message", [
    ({"RAW": {"mute": "off"}}, "RAW is not muted"),
    ({"MASTERED": {"mute": "on"}}, "MASTERED mute reads on"),
    ({"Stereo_Out": {"mute": "on"}}, "Stereo Out is muted"),
    ({"MASTERED": {"fader": "-4.0 dB"}}, "MASTERED fader reads -4.0 dB"),
    ({"Stereo_Out": {"fader": None}}, "cannot read the Stereo Out fader"),
    ({"COMP_1": {"solo": "on"}}, "COMP 1 is soloed")])
def test_bounce_needs_only_mastered_audible(setup, change, message):
    setup["rows"] = rows(**change)
    assert message in setup["bounce"]()
    assert setup["calls"] == []


def test_probe_and_sound_on_a_real_file(tmp_path):
    rate = 44100
    tone = 0.1 * np.sin(2 * np.pi * 440 * np.arange(2 * rate) / rate)
    path = tmp_path / "tail.wav"
    wavfile.write(path, rate, np.column_stack([np.r_[tone, np.zeros(3 * rate)]] * 2).astype(np.float32))
    made = live.probe(path)
    assert (made["codec"], made["rate"], made["channels"], made["seconds"]) == ("pcm_f32le", rate, 2, 5.0)
    peak, end = live.sound(path, made["seconds"])
    assert peak == pytest.approx(-20, abs=0.2) and end == pytest.approx(2, abs=0.1)
    wavfile.write(path, rate, np.zeros((rate, 2), np.float32))
    assert live.sound(path, 1.0)[0] <= -60


def test_strips_reads_the_other_fader_label():
    class Fresh:
        def strips(self, project):
            return [{"volumeFader": {"AXValueDescription": "0.0 dB"}, "AXDescription": "MASTERED"}]

        def control(self, strip, description):
            return strip.get(description)

        def get(self, element, attribute):
            return element.get(attribute)

    assert real_strips(Fresh(), "p")[0]["fader"] == "0.0 dB"


def test_wait_stable(tmp_path, monkeypatch):
    path = tmp_path / "a.wav"
    path.write_bytes(b"x" * 2000)
    monkeypatch.setattr(live.time, "sleep", lambda seconds: None)
    live.wait_stable(path)
    with pytest.raises(SystemExit, match="did not finish"):
        live.wait_stable(tmp_path / "none.wav", timeout=0.01)


# --- the 24-bit export and a bounce over 0 dBFS ---

@pytest.mark.parametrize("peak, approved, message", [
    (-1.0, [], "needs --approved"), (0.01, ["--approved", "p.wav"], "0.01 dB over 0 dBFS")])
def test_no_export_without_an_approved_bounce_under_zero(setup, peak, approved, message):
    setup["approved_peak"] = peak
    assert message in setup["bounce"]("stage0", "--export", *approved)
    assert bounce_call(setup) is None


def test_a_full_scale_approved_bounce_is_exported(setup):
    setup["approved_peak"], setup["made"]["codec"] = 0.0, "pcm_s24le"
    assert setup["bounce"]("stage0", "--export", "--approved", "p.wav") == ""


def test_sample_peak_sees_over_full_scale(tmp_path):
    path = tmp_path / "over.wav"
    audio = np.zeros((1000, 2), np.float32)
    audio[5, 0] = -1.5
    wavfile.write(path, 8000, audio)
    assert real_peak(path) == pytest.approx(3.52, abs=0.01)
    wavfile.write(path, 8000, np.zeros((1000, 2), np.float32))
    assert real_peak(path) < -100
    with pytest.raises(SystemExit, match="cannot read the peak"):
        real_peak(tmp_path / "none.wav")


# --- the region's Gain: a number control whose open box cannot be read ---

class Gain:
    """An AXIncrementor at 100..160 x 10..30; the click opens a focused AXUnknown box inside it."""

    def __init__(self, setup, monkeypatch, shown="0,0 dB", takes=True):
        self.control = Element(AXRole="AXIncrementor", AXDescription="Gain", AXValue=shown,
                               AXFrame=(100, 10, 60, 20))
        self.box = Element(AXRole="AXUnknown", AXFrame=(102, 11, 56, 18))
        self.logic, self.takes, self.typed, self.after_typing = setup["logic"], takes, None, None
        self.logic.app["AXFocusedUIElement"] = self.box
        self.logic.ax.kAXValueCGRectType = 3
        self.logic.ax.AXValueGetValue = lambda value, kind, out: (True, types.SimpleNamespace(
            origin=types.SimpleNamespace(x=value[0], y=value[1]),
            size=types.SimpleNamespace(width=value[2], height=value[3])))
        setup["info"] = under(["Gain", shown], role="AXIncrementor", element=self.control)
        inner = live.osascript

        def osascript(*args, **options):
            out = inner(*args, **options)
            if any("keystroke (item 1 of argv)" == a for a in args):
                self.typed = args[-1]
                if self.after_typing:
                    self.after_typing()
            if any("key code 36" == a for a in args) and self.takes:
                self.control["AXValue"] = f"{self.typed} dB"
            return out

        monkeypatch.setattr(live, "osascript", osascript)
        self.setup = setup

    def type(self, value="6.0", expect="Gain", at=("130", "20")):
        return self.setup["run"]("click", "--x", at[0], "--y", at[1], f"--type={value}",
                                 *(["--expect", expect] if expect else []))


@pytest.mark.parametrize("shown, value, typed", [
    ("0,0 dB", "6.0", "6,0"), ("0.0 dB", "6.0", "6.0"), ("0,0 dB", "-1.5", "-1,5"),
    ("\u22123,0 dB", "-3", "-3")])
def test_number_box_types_the_shown_separator_and_reads_back(setup, monkeypatch, shown, value, typed):
    gain = Gain(setup, monkeypatch, shown)
    assert gain.type(value) == ""
    assert gain.typed == typed and keys(setup) == ["keystroke (item 1 of argv)", "key code 36"]


@pytest.mark.parametrize("break_it, at", [
    (lambda g: g.box.update(AXFrame=(90, 11, 56, 18)), ("130", "20")),   # box sticks out left
    (lambda g: g.box.update(AXFrame=(102, 2, 56, 18)), ("130", "20")),   # above
    (lambda g: g.box.update(AXFrame=(110, 11, 60, 18)), ("130", "20")),  # right
    (lambda g: g.box.update(AXFrame=(102, 18, 56, 18)), ("130", "20")),  # below
    (lambda g: None, ("101", "20")),                                     # point outside the box
    (lambda g: None, ("159", "20")),
    (lambda g: None, ("130", "10")),
    (lambda g: None, ("130", "30")),
    (lambda g: g.box.update(AXRole="AXTextField"), ("130", "20")),
    (lambda g: g.logic.app.update(AXFocusedUIElement=None), ("130", "20")),
    (lambda g: g.box.pop("AXFrame"), ("130", "20")),
    (lambda g: g.control.pop("AXFrame"), ("130", "20")),
    (lambda g: setattr(g.logic.ax, "AXValueGetValue", lambda *a: (False, None)), ("130", "20"))])
def test_nothing_typed_unless_the_box_is_in_the_control_under_the_point(setup, monkeypatch, break_it, at):
    gain = Gain(setup, monkeypatch)
    break_it(gain)
    assert "no number box is open" in gain.type(at=at)
    assert keys(setup) == []


@pytest.mark.parametrize("change", ["element", "window"])
def test_nothing_typed_if_the_point_changes_after_the_click(setup, monkeypatch, change):
    gain = Gain(setup, monkeypatch)
    other = (under(["Gain"], role="AXIncrementor", element=Element(AXRole="AXStaticText")) if change == "element"
             else under(["Gain"], role="AXIncrementor", title="another", element=gain.control))
    seen = []

    def point(*args):  # check_point, the mouse's recheck and type_value see the control; then it changes
        seen.append(1)
        return setup["info"] if len(seen) <= 3 else other

    monkeypatch.setattr(live, "point", point)
    assert "no number box is open" in gain.type()
    assert keys(setup) == []


@pytest.mark.parametrize("expect", [None, "Gai"])
def test_number_control_needs_its_exact_name(setup, monkeypatch, expect):
    gain = Gain(setup, monkeypatch)
    assert "give --expect with its exact name" in gain.type(expect=expect) and keys(setup) == []


def test_number_control_with_no_name_is_never_typed_into(setup, monkeypatch):
    gain = Gain(setup, monkeypatch)
    del gain.control["AXDescription"]
    assert "give --expect with its exact name" in gain.type(expect=None) and keys(setup) == []


def test_number_control_with_a_wrong_expect_is_not_clicked(setup, monkeypatch):
    gain = Gain(setup, monkeypatch)
    assert "expected 'Pan'" in gain.type(expect="Pan")
    assert setup["calls"][-1][0] != "mouse" and keys(setup) == []


@pytest.mark.parametrize("value", ["6,0", "1e3", "six", "+2", "6 dB"])
def test_only_a_plain_number_is_typed(setup, monkeypatch, value):
    gain = Gain(setup, monkeypatch)
    assert "not a plain number" in gain.type(value) and keys(setup) == []


def test_nothing_typed_into_a_control_without_a_number(setup, monkeypatch):
    gain = Gain(setup, monkeypatch, "Off")
    assert "no readable number" in gain.type() and keys(setup) == []


def test_number_box_needs_logic_in_front(setup, monkeypatch):
    gain = Gain(setup, monkeypatch)
    lose_front_after_the_click(setup, monkeypatch)
    assert "not frontmost" in gain.type() and keys(setup) == []


@pytest.mark.parametrize("loss, message", [("focus", "no number box is open"), ("front", "not frontmost")])
def test_no_return_if_focus_is_lost_after_typing(setup, monkeypatch, loss, message):
    gain = Gain(setup, monkeypatch)
    gain.after_typing = lambda: gain.logic.app.update(
        {"AXFocusedUIElement": None} if loss == "focus" else {"AXFrontmost": False})
    assert message in gain.type()
    assert keys(setup) == ["keystroke (item 1 of argv)"]


@pytest.mark.parametrize("after", ["0,0 dB", "0,6 dB", "Off"])
def test_a_number_not_taken_is_not_confirmed(setup, monkeypatch, after):
    gain = Gain(setup, monkeypatch, takes=False)
    gain.after_typing = lambda: gain.control.update(AXValue=after)
    out = gain.type()
    assert f"reads {after!r}" in out and "NOT confirmed" in out and "it was 0.0" in out


# --- plug-in slot buttons: every slot has the same three ---

def slot(button, plugin="Compressor"):
    return {"element": "b", "title": TRACKS, "position": (0, 0),
            "chain": [("AXButton", [button]), ("AXGroup", [plugin]), ("AXGroup", ["inserts"])]}


@pytest.mark.parametrize("button", ["open", "bypass", "list"])
def test_a_slot_button_needs_the_plugin_too(button):
    info = slot(button)
    live.check_point(info, [TRACKS], f"Compressor/{button}")
    for expect in (button, "Compressor", None, f"AdLimit/{button}", f"inserts/{button}"):
        with pytest.raises(SystemExit, match=f"'Compressor/{button}'"):
            live.check_point(info, [TRACKS], expect)


def test_a_slot_button_alone_is_refused_by_the_command(setup):
    setup["info"] = slot("open")
    assert "give --expect" in setup["run"]("click", "--x", "1", "--y", "1", "--expect", "open")
    assert not any(call[0] == "mouse" for call in setup["calls"])
    assert setup["run"]("click", "--x", "1", "--y", "1", "--expect", "Compressor/open") == ""


# --- the AppleScripts: compiled and read, never run ---

APPLESCRIPTS = ["bounce_master", "import_audio", "controls_view"]


def code(script):
    text = (SCRIPTS / f"{script}.applescript").read_text()
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("--")]


@pytest.mark.parametrize("script", APPLESCRIPTS)
def test_applescript_compiles(tmp_path, script):
    out = subprocess.run(["osacompile", "-o", str(tmp_path / "c.scpt"), str(SCRIPTS / f"{script}.applescript")],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


@pytest.mark.parametrize("script", APPLESCRIPTS)
def test_every_key_follows_its_check(script):
    lines = code(script)
    checks = {"key code 36": "my mustHaveField(", "key code 53": "my mustBeFront()",
              "keystroke": "my mustHaveWindow("}
    for number, line in enumerate(lines):
        for key, check in checks.items():
            if line.startswith(key):
                assert lines[number - 1].startswith(check), f"{script}: {line!r} after {lines[number - 1]!r}"
    assert any(line.startswith("with timeout of") for line in lines)
    typed = [line for line in lines if line.startswith("keystroke")]
    assert all(line == 'keystroke "g" using {command down, shift down}' for line in typed), typed


def test_bounce_opens_and_closes_the_file_menu_before_clicking_bounce():
    lines = code("bounce_master")
    opened = lines.index("click fileMenu")
    clicked = next(n for n, line in enumerate(lines)
                   if line.startswith('click (first menu item of menu 1 of menu item "Bounce"'))
    between = lines[opened:clicked]
    assert lines[opened - 1] == "my mustBeFront()" and "key code 53" in between
    assert between[between.index("key code 53") - 2] == 'if value of attribute "AXSelected" of fileMenu is true then'
    assert any(line.startswith('if value of attribute "AXSelected" of fileMenu is true then error') for line in between)
    after = lines[clicked:]
    assert after[1] == "repeat 20 times"
    assert 'if exists (first window whose name starts with "Bounce") then exit repeat' in after


def test_import_presses_the_dialog_button_and_needs_the_dialog():
    lines = code("import_audio")
    assert sum(line == "key code 36" for line in lines) == 1  # only in the Go to Folder sheet
    assert "click importIt" in lines
    assert any(line.startswith('if my importButton() is missing value then error "no Import dialog') for line in lines)


def test_controls_view_only_presses_menu_buttons():
    lines = code("controls_view")
    assert 'if (role of e) is "AXMenuButton" then' in lines
    assert lines.index('if (role of e) is "AXMenuButton" then') < lines.index("click e")
    assert not re.search(r"try\s+set d to \(role of e\)", "\n".join(lines))


# --- guards that a later edit could drop without any other test failing ---

def lose_front_after_the_click(setup, monkeypatch):
    def mouse(x, y, clicks, hover, check):
        check()
        setup["logic"].app["AXFrontmost"] = False

    monkeypatch.setattr(live, "mouse", mouse)


def test_guard_nothing_typed_if_logic_loses_the_front(setup, monkeypatch):
    lose_front_after_the_click(setup, monkeypatch)
    assert "not frontmost" in setup["run"]("click", "--x", "5", "--y", "6", "--type", "6.0")
    assert setup["logic"].field["AXValue"] == "0.0" and keys(setup) == []


@pytest.mark.parametrize("takes_value", [True, False])
@pytest.mark.parametrize("loss", ["front", "focus"])
def test_guard_no_key_if_front_or_focus_is_lost_after_setting(setup, takes_value, loss):
    logic = setup["logic"]

    def put(element, attribute, value):
        if takes_value:
            element[attribute] = value
        if loss == "front":
            logic.app["AXFrontmost"] = False
        else:
            logic.app["AXFocusedUIElement"] = Element(AXRole="AXTextField", AXValue="6.0", AXTitle="another")

    logic.ax.AXUIElementSetAttributeValue = put
    assert "nothing typed" in setup["run"]("click", "--x", "5", "--y", "6", "--type", "6.0")
    assert keys(setup) == []


def test_guard_a_point_on_another_program_is_refused():
    element, app = Element(AXRole="AXStaticText"), Element()
    ax = types.SimpleNamespace(AXUIElementCreateSystemWide=lambda: None,
                               AXUIElementCopyElementAtPosition=lambda *a: (0, element),
                               AXUIElementGetPid=lambda e, n: (0, 1 if e is app else 2))
    logic = types.SimpleNamespace(ax=ax, app=app, get=lambda e, a: e.get(a))
    with pytest.raises(SystemExit, match="not on a Logic window"):
        real_point(logic, 1, 1)


def test_guard_only_a_master_copy(setup, tmp_path):
    other = tmp_path / "song - mix v1.logicx"
    other.mkdir()
    (setup["folder"] / "copy-record.json").write_text(
        json.dumps({"original": str(setup["template"]), "copy": str(other)}))
    setup["open"], setup["documents"] = [str(other)], str(other)
    assert "not a master copy" in setup["run"]("save")
    assert setup["calls"] == []


def test_guard_the_document_list_names_untitled_projects():
    assert 'on error\nset out to out & "untitled" & linefeed\nend try' in live.DOCUMENTS


@pytest.mark.parametrize("modified, message", [("false", ""), ("true", "modified reads 'true'")])
def test_save_waits_and_reads_modified_back(setup, monkeypatch, modified, message):
    seen = {}

    def osascript(*args, **options):
        if args[-1] == live.DOCUMENTS:
            return setup["documents"]
        seen.update(args=args, options=options)
        return modified

    monkeypatch.setattr(live, "osascript", osascript)
    out = setup["run"]("save")
    assert out.startswith("save sent, but " + message) if message else out == ""
    assert seen["options"]["timeout"] == 660 and "with timeout of 600 seconds" in seen["args"]


FRONT = 'if frontmost is false then error "Logic is not frontmost; nothing typed. Open: " & my openNames()'
HANDLERS = [FRONT,
            'if (name of (value of attribute "AXFocusedWindow") as text) is not windowName then error "the dialog is not in front; nothing typed. Open: " & my openNames()',
            'if (role of f) is not "AXTextField" then error "no text field has focus; no Return. Open: " & my openNames()',
            'if (value of f as text) is not wanted then error "the focused field reads " & (value of f as text) & "; no Return. Open: " & my openNames()']
TRACKS_GUARDS = ['if (count of trackWindows) is not 1 then error "expected one Tracks window"',
                 'if item 1 of trackWindows is not (projectName & " - Tracks") and item 1 of trackWindows is not (projectName & ".logicx - Tracks") then']
PROMPT = 'if t contains "want to save" or t contains "already exists" then error "stopped at a prompt, answer it yourself: " & t'
GUARDS = {
    "import_audio": HANDLERS + TRACKS_GUARDS + [
        PROMPT,
        'if (count of argv) is not 2 then error',
        'if wavPath does not end with ".wav" then error',
        'do shell script "test -f " & quoted form of wavPath',
        'if projectName does not contain " - master v" then error "not marked as a master copy: " & projectName',
        'if my importButton() is not missing value then error "a file dialog is already open; nothing done. Open: " & my openNames()',
        'if my importButton() is missing value then error "no Import dialog; nothing typed. Open: " & my openNames()',
        'if not (exists sheet 1 of window 1) then error "no Go to Folder sheet; nothing typed. Open: " & my openNames()',
        'if exists sheet 1 of window 1 then error "the Go to Folder sheet did not close; dialog left open"',
        'if importIt is missing value then error "the Import dialog is gone; nothing confirmed. Open: " & my openNames()'],
    "bounce_master": HANDLERS + TRACKS_GUARDS + [
        PROMPT,
        'if (count of argv) is not 7 then error',
        'if fileName does not end with ".wav" then error',
        'do shell script "test -d " & quoted form of outDir',
        'do shell script "test ! -e " & quoted form of outPath',
        'if not (exists menu item "Select" of editMenu) then error "could not focus the tracks area to clear the selection; nothing bounced"',
        'if not (exists (first text field of sg whose name is "Save As:")) then error "no Save dialog; nothing typed. Open: " & my openNames()',
        'if exists sheet 1 of window 1 then error "the Go to Folder sheet did not close; dialog left open"',
        'if value of (first text field of sg whose name is "Save As:") is not fileName then error "file name did not take; dialog left open"',
        'if (value of pop up buttons of sg) does not contain folderName then error "folder did not take; dialog left open"',
        'if not (exists menu 1 of target) then',
        'error "the " & kind & " menu did not open; set it by hand. Open: " & my openNames()',
        'if not (exists (first menu item of menu 1 of target whose name starts with wanted)) then',
        'error "no " & wanted & " in the " & kind & " menu; dialog left open"',
        'error "cancelled. " & kind & " reads " & found & ", wanted " & wanted',
        'error "cancelled. dialog has bars " & found & ", normalize " & normalizeValue & ", audio tail " & tailValue',
        'if (count of matches) is not 1 then',
        'error "cancelled. found " & (count of matches) & " " & kind & " pop-ups; set it by hand"',
        'if projectName does not contain " - master v" then error "not marked as a master copy: " & projectName',
        'if name of bounceWindow does not contain projectName then error "bounce dialog is for another project: " & name of bounceWindow',
        'if bars is not {startBar, endBar} or normalizeValue is not "Off" or tailValue is not 1 then',
        'if not (exists splitter group 1 of window 1) then error "no Save dialog; nothing typed. Open: " & my openNames()',
        'if not (exists sheet 1 of window 1) then error "no Go to Folder sheet; nothing typed. Open: " & my openNames()',
        'if found does not start with wanted then',
        'if value of attribute "AXSelected" of fileMenu is true then error "the File menu is still open; nothing bounced"',
        'if not (exists (first window whose name starts with "Bounce")) then'],
    "controls_view": HANDLERS + [
        'if (count of argv) is not 1 then error',
        'if (count of (windows whose name is windowTitle)) is not 1 then error "need exactly one window titled " & windowTitle'],
}


@pytest.mark.parametrize("script", APPLESCRIPTS)
def test_guard_lines_are_in_the_applescript(script):
    lines = code(script)
    missing = [guard for guard in GUARDS[script] if not any(line.startswith(guard) for line in lines)]
    assert not missing, missing


@pytest.mark.parametrize("script, click", [
    ("import_audio", 'click (first menu item of menu 1 of menu item "Import"'), ("import_audio", "click importIt"),
    ("bounce_master", "click target"), ("bounce_master", "click (first menu item of menu 1 of target"),
    ("controls_view", "click e")])
def test_guard_front_is_checked_before_the_click(script, click):
    lines = code(script)
    found = [n for n, line in enumerate(lines) if line.startswith(click)]
    assert found
    for n in found:
        before = lines[max(0, n - 6):n]
        assert "my mustBeFront()" in before, f"{script}: no front check before {lines[n]!r}"


@pytest.mark.parametrize("script", APPLESCRIPTS)
def test_guard_handlers_check_the_front_first(script):
    lines = code(script)
    for handler in ("on mustHaveWindow(windowName)", "on mustHaveField(wanted)"):
        assert lines[lines.index(handler) + 1] == "my mustBeFront()", handler


@pytest.mark.parametrize("script, calls", [("import_audio", 2), ("bounce_master", 4)])
def test_guard_save_prompts_are_looked_for(script, calls):
    assert code(script).count("my stopOnPrompt()") == calls


@pytest.mark.parametrize("stem,command,allowed", [
    ("song - master v1", "bounce", True), ("song - master v1", "click", True),
    ("song - mix v1", "click", True), ("song - mix v1", "controls-view", True), ("song - mix v1", "save", False),
    ("song - mix v1", "bounce", False), ("throwaway - test", "close-plugins", True), ("throwaway - test", "bounce", False),
    ("song", "click", False)])
def test_which_copies_a_command_accepts(monkeypatch, stem, command, allowed):
    monkeypatch.setattr(live.logic_ax, "load_record", lambda record: None)
    monkeypatch.setattr(live.logic_ax, "check_copy", lambda record, paths: Path(f"/x/{stem}.logicx"))
    logic = type("L", (), {"open_projects": lambda self: []})()
    if allowed:
        assert live.working_copy(logic, "r", command).stem == stem
    else:
        with pytest.raises(SystemExit, match="not a master copy"):
            live.working_copy(logic, "r", command)
