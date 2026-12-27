"""intern.py and its guard with Logic and the server stood in for: nothing here touches Logic."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import intern  # noqa: E402
import intern_guard  # noqa: E402

STRIPS = [["bass", ["Noise Gate"]], ["synth audio 2", ["EchoBoy"]], ["Stereo Out", []]]


class Studio:
    wrong_plugin = None

    """Logic and the server in one: what the server is told to do shows up in the Mixer, unless it lies."""

    def __init__(self, lies=(), state="A"):
        self.strips, self.lies, self.state, self.calls = copy.deepcopy(STRIPS), lies, state, []
        self.on, self.outputs, self.default, self.at, self.server_order = {}, {}, "Audio 7", 2, None
        self.windows = []
        self.hidden, self.scrolls = set(), True  # names of strips scrolled out of the Mixer window
        self.dead_buttons, self.panes, self.selections = False, 0, []

    def mixer(self):
        rows = [{"name": n} for n, _ in self.strips]
        return rows if self.server_order is None else [rows[i] for i in self.server_order]

    # what Logic's Mixer window shows
    def mixer_window(self):
        return [{"AXDescription": n, "kids": [
            {"AXDescription": "group", "AXRole": "AXPopUpButton"},
            {"AXDescription": "output" if n in self.hidden else self.outputs.get(n, "Stereo Out")},
            {"AXDescription": "send button"}, {"AXDescription": "channel mode"},
            {"AXDescription": "input" if n in self.hidden else "Input 3"},
            *({"AXDescription": b, "key": (n, b), "AXValue": "on" if self.on.get((n, b)) else "off"}
              for b in ("mute", "solo", "record", "monitoring") if n != "Stereo Out" or b == "mute")]} for n, _ in self.strips]

    def get(self, element, attribute):
        if attribute == "AXValue" and element.get("key"):
            return "on" if self.on.get(element["key"]) else "off"
        return element.get(attribute)

    def kids(self, element):
        return element["kids"]

    def control(self, strip, name):
        return next((k for k in strip["kids"] if k["AXDescription"] == name), None)

    def press(self, element):
        self.calls.append(("press", element["key"]))
        name, button = element["key"]
        if not self.dead_buttons:
            self.on[element["key"]] = not self.on.get(element["key"])
            element.pop("AXValue"), element.update(key=None)  # redrawn: the old button reads nothing
            if button == "solo" and self.on.get((name, "mute")):
                self.on[(name, "mute")] = False

    def select(self, index):
        self.selections.append(index)
        if self.scrolls:
            self.hidden.discard(self.tracks()[index])

    def tracks(self):
        return [n for n, _ in self.strips if n != "Stereo Out"]

    def call(self, tool, command, params):
        if command == "get_inventory":
            self.panes += params["reveal_mixer"]
            return {}
        self.calls.append((command, params))
        if command in self.lies:
            return {"state": "A", "success": True}
        if command == "New Audio Track":
            self.strips.insert(self.at, [self.default, []])
        elif command == "duplicate":
            self.strips.insert(params["index"] + 1, copy.deepcopy(self.strips[params["index"]]))
        elif command == "rename":
            self.strips[params["index"]][0] = params["name"]
        elif command == "insert_plugin":
            self.strips[params["track"]][1].append(self.wrong_plugin or params["plugin_name"][:10])
        elif command == "output menu":
            self.outputs[params["track"]] = params["to"]
        return {"state": self.state}


class Window:
    """The same studio as logic_ax.Logic shows it."""

    def __init__(self, studio):
        self.strips = lambda project: studio.mixer_window()
        self.windows = lambda: studio.windows
        self.get, self.kids, self.control, self.press = studio.get, studio.kids, studio.control, studio.press


@pytest.fixture
def studio(monkeypatch, tmp_path):
    made = {}

    def start(jobs, **kind):
        s = made["s"] = Studio(**kind)
        monkeypatch.setattr(intern.Worker, "project", lambda self: "copy")
        monkeypatch.setattr(intern.Worker, "rows", lambda self: [(n, list(p)) for n, p in s.strips])
        monkeypatch.setattr(intern.Headers, "front", lambda self: None)
        monkeypatch.setattr(intern.Headers, "names", lambda self: s.tracks())
        monkeypatch.setattr(intern, "pick_output", lambda logic, strip, to: s.call(
            "menu", "output menu", {"track": strip["AXDescription"], "to": to}))
        monkeypatch.setattr(intern, "press_menu", lambda logic, menu, item: s.call("menu", item, {}))
        monkeypatch.setattr(intern.Headers, "select", lambda self, index: s.select(index))
        monkeypatch.setattr(intern, "wait_for", lambda read, good, seconds=10: read())
        path = tmp_path / "intern-1.json"
        path.write_text(json.dumps(jobs))
        return s, path, lambda: intern.run(tmp_path / "copy-record.json", path, jobs, Window(s), s)
    return start


def test_new_track_is_named_and_seen_in_the_mixer(studio):
    s, _, go = studio([{"job": "new-track", "kind": "audio", "name": "synth 4"}])
    go()
    assert [n for n, _ in s.strips] == ["bass", "synth audio 2", "synth 4", "Stereo Out"]


def test_a_new_track_waits_while_logic_loads(studio, monkeypatch):
    """Logic shows no window for some seconds after a new instrument track."""
    s, _, go = studio([{"job": "new-track", "kind": "audio", "name": "keys"}])
    hidden = []

    def project(self):
        if s.calls and len(hidden) < 3:
            hidden.append(1)
            raise SystemExit("only the copy may be open, found []")
        return "copy"

    def wait_for(read, good, seconds=10):
        for _ in range(9):
            if good(value := read()):
                break
        return value

    monkeypatch.setattr(intern.Worker, "project", project)
    monkeypatch.setattr(intern, "wait_for", wait_for)
    go()
    assert len(hidden) == 3


def test_duplicate_names_the_new_one_not_the_original(studio):
    s, _, go = studio([{"job": "duplicate-track", "track": "synth audio 2", "name": "synth audio 4"}])
    go()
    assert s.strips[1:3] == [["synth audio 2", ["EchoBoy"]], ["synth audio 4", ["EchoBoy"]]]


def test_later_jobs_may_use_new_names(studio):
    s, _, go = studio([{"job": "rename", "track": "bass", "to": "bass DI"}, {"job": "arm", "track": "bass DI", "on": True},
                       {"job": "add-plugin", "track": "bass DI", "plugin": "Compressor"}])
    go()
    assert s.on == {("bass DI", "record"): True} and s.strips[0] == ["bass DI", ["Noise Gate", "Compressor"]]


@pytest.mark.parametrize("command, job", [
    ("New Audio Track", {"job": "new-track", "kind": "audio", "name": "x"}),
    ("rename", {"job": "rename", "track": "bass", "to": "x"}),
    ("insert_plugin", {"job": "add-plugin", "track": "bass", "plugin": "Compressor"}),
    ("output menu", {"job": "output", "track": "bass", "to": "Bus 2"}),
    ("duplicate", {"job": "duplicate-track", "track": "bass", "name": "x"}),
])
def test_a_false_success_fails_and_stops_the_list(studio, capsys, command, job):
    s, _, go = studio([job, {"job": "arm", "track": "synth audio 2", "on": True}], lies=(command,))
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert "1. FAILED" in capsys.readouterr().out and len(s.calls) == 1


def test_unconfirmed_plugin_fails(studio):
    _, _, go = studio([{"job": "add-plugin", "track": "bass", "plugin": "Gain"}], state="B")
    with pytest.raises(SystemExit, match="stopped"):
        go()


@pytest.mark.parametrize("job, button", [("mute", "mute"), ("solo", "solo"), ("arm", "record"), ("monitor", "monitoring")])
def test_buttons_are_pressed_once_and_read(studio, job, button):
    ask = {"job": job, "track": "bass", "on": True}
    s, _, go = studio([ask, ask])  # the second finds it on already
    go()
    assert s.calls == [("press", ("bass", button))] and s.on == {("bass", button): True}


def test_a_switch_undone_by_a_later_job_is_reported(studio):
    _, _, go = studio([{"job": "mute", "track": "bass", "on": True}, {"job": "rename", "track": "bass", "to": "b"},
                       {"job": "solo", "track": "b", "on": True}])
    with pytest.raises(SystemExit, match="turned this back:\nturn mute on on 'b': reads off now"):
        go()


def test_a_strip_out_of_view_is_scrolled_to_first(studio):
    s, _, go = studio([{"job": "output", "track": "bass", "to": "Bus 2"}, {"job": "mute", "track": "synth audio 2", "on": True}])
    s.hidden = {"bass"}
    go()
    assert s.selections == [0, 1, 0] and s.outputs == {"bass": "Bus 2"}


@pytest.mark.parametrize("job", [{"job": "new-track", "kind": "audio", "name": "keys"},
                                 {"job": "rename", "track": "synth audio 2", "to": "keys"}])
def test_a_stale_name_out_of_view_is_scrolled_to(studio, monkeypatch, job):
    """Logic keeps showing the old name of a strip that is out of view."""
    s, _, go = studio([job])
    real, moved = intern.Worker.names, []
    monkeypatch.setattr(intern.Worker, "scroll_to", lambda self, index: moved.append(index))
    monkeypatch.setattr(intern.Worker, "names", lambda self: [
        "Audio 7" if n == "keys" and not moved else n for n in real(self)])
    go()
    assert moved == [2 if job["job"] == "new-track" else 1]


def test_another_track_renamed_by_mistake_fails(studio, monkeypatch):
    s, _, go = studio([{"job": "rename", "track": "bass", "to": "x"}])
    real = s.call
    monkeypatch.setattr(s, "call", lambda t, c, p: real(t, c, {**p, "index": 1}))
    with pytest.raises(SystemExit, match="stopped"):
        go()


def test_a_strip_that_stays_out_of_view_is_not_changed(studio, capsys):
    s, _, go = studio([{"job": "output", "track": "bass", "to": "Bus 2"}])
    s.hidden, s.scrolls = {"bass"}, False
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert not s.calls and "not shown in the Mixer window" in capsys.readouterr().out


def test_only_strips_read_both_times_are_compared():
    a, b, none = ("a", ["x"]), ("a", ["y"]), ("a", None)
    assert intern.same([a], [a]) and intern.same([a], [none]) and intern.same([none], [b])
    assert not intern.same([a], [b]) and not intern.same([a], [a, a]) and not intern.same([a], [("c", None)])


class MenuLogic:
    """One strip whose output button opens a menu, as Logic 13 builds it: a stack's bus sits one level deeper."""

    def __init__(self, monkeypatch, works=True, escapes=3):
        def item(title, *kids):
            return {"AXTitle": title, "kids": [{"AXRole": "AXMenu", "kids": list(kids)}] if kids else []}
        self.done, self.works, self.escapes = [], works, escapes
        self.menu = {"AXRole": "AXMenu", "kids": [
            item(None), item("Bus 21 → Aux 10"), item("No Output"), item("Output", item("Stereo Output"), item("Surround")),
            item("Bus", item("arturia", item("Bus 1 → arturia")), item("Bus 2"), item("Bus 20"), item("Bus 7 → Plate"),
                 item("Bus 9"), item("Bus 9 → x"), item("33 - 64", item("Bus 40")))]}
        self.area = {"kids": []}
        self.strip = {"AXParent": self.area, "kids": [{"AXDescription": "group"}, {"AXDescription": "Stereo Out", "opens": 1}]}
        self.ax = type("AX", (), {"AXUIElementSetMessagingTimeout": lambda *a: 0})()
        monkeypatch.setattr(intern, "key", self.key)
        monkeypatch.setattr(intern, "wait_for", lambda read, good, seconds=10: read())

    def get(self, e, attribute):
        return e.get(attribute)

    def kids(self, e):
        return e["kids"]

    def key(self, logic, code):
        assert code == 53
        self.escapes -= 1
        if not self.escapes:
            self.area["kids"] = []

    def press(self, e):
        self.area["kids"] = [self.menu] if e.get("opens") and self.works else []
        if not e.get("opens"):
            self.done.append(e["AXTitle"])


@pytest.mark.parametrize("to, picked", [("Bus 2", "Bus 2"), ("Bus 7", "Bus 7 → Plate"), ("Bus 1", "Bus 1 → arturia"),
                                        ("Bus 40", "Bus 40"), ("Stereo Out", "Stereo Output")])
def test_output_menu_item_is_picked(monkeypatch, to, picked):
    logic = MenuLogic(monkeypatch)
    intern.pick_output(logic, logic.strip, to)
    assert logic.done == [picked] and logic.escapes == 3


def test_output_menu_without_one_fit_is_closed_again(monkeypatch):
    for to in ("Bus 9", "Bus 3"):
        logic = MenuLogic(monkeypatch)
        with pytest.raises(SystemExit, match="fit Bus .; nothing changed"):
            intern.pick_output(logic, logic.strip, to)
        assert logic.done == [] and logic.area["kids"] == []


def test_a_menu_that_stays_open_is_reported(monkeypatch):
    logic = MenuLogic(monkeypatch, escapes=99)
    with pytest.raises(SystemExit, match="still open"):
        intern.pick_output(logic, logic.strip, "Bus 3")


def test_an_open_or_missing_output_menu_presses_nothing(monkeypatch):
    logic = MenuLogic(monkeypatch, works=False)
    with pytest.raises(SystemExit, match="did not open"):
        intern.pick_output(logic, logic.strip, "Bus 2")
    logic.area["kids"] = [logic.menu]
    with pytest.raises(SystemExit, match="a menu is open"):
        intern.pick_output(logic, logic.strip, "Bus 2")
    assert logic.done == []


@pytest.mark.parametrize("source, fine", [("Bus 2", True), (None, True), ("Bus 9", False)])
def test_a_new_aux_must_belong_to_the_bus(studio, monkeypatch, capsys, source, fine):
    s, _, go = studio([{"job": "output", "track": "bass", "to": "Bus 2"}])
    real = intern.Worker.routes
    monkeypatch.setattr(intern.Worker, "routes", lambda self: real(self) + (
        [("Aux 9", source and (source, "Stereo Out"))] if s.outputs else []))
    if fine:
        go()
        assert "made the strip 'Aux 9'" in capsys.readouterr().out
    else:
        with pytest.raises(SystemExit, match="stopped"):
            go()


class Keys(intern.Headers):
    """Headers with the arrow keys stood in for."""

    def __init__(self, now, ready=True, step=1):
        self.now, self.is_ready, self.step, self.pressed = now, ready, step, []

    def front(self):
        pass

    def ready(self):
        return self.is_ready

    def focus(self):  # does not help unless a test says so
        self.is_ready = self.is_ready or getattr(self, "focus_helps", False)

    def selected(self):
        return list(self.now)

    def arrow(self, down):
        self.pressed.append(down)
        self.now = [self.now[0] + (self.step if down else -self.step)]


def test_select_steps_to_the_track():
    keys = Keys([5])
    keys.select(8)
    keys.select(7)
    assert keys.now == [7] and keys.pressed == [True, True, True, False]


def test_select_puts_the_keyboard_in_the_tracks_area_itself(monkeypatch):
    """Live 2026-12-27: a click had left the keyboard in a track's name, and the whole list stopped at job 1."""
    monkeypatch.setattr(intern, "wait_for", lambda read, good, seconds=10: read())
    keys = Keys([5], ready=False)
    keys.focus_helps = True
    keys.select(6)
    assert keys.now == [6]


@pytest.mark.parametrize("keys, presses", [(Keys([5], ready=False), 0), (Keys([2, 5]), 0), (Keys([5], step=2), 1),
                                           (Keys([5], step=0), 1)])
def test_select_stops_when_a_step_is_not_as_expected(monkeypatch, keys, presses):
    monkeypatch.setattr(intern, "wait_for", lambda read, good, seconds=10: read())
    with pytest.raises(SystemExit, match="nothing changed"):
        keys.select(9)
    assert len(keys.pressed) == presses


def test_a_button_that_does_nothing_fails(studio):
    s, _, go = studio([{"job": "arm", "track": "bass", "on": True}])
    s.dead_buttons = True
    with pytest.raises(SystemExit, match="stopped"):
        go()


def test_a_duplicate_with_another_output_fails(studio, capsys):
    s, _, go = studio([{"job": "duplicate-track", "track": "bass", "name": "bass 2"}])
    s.outputs["bass"] = "Bus 9"
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert "input and output differ" in capsys.readouterr().out


def test_route_is_read_by_its_neighbours():
    strip = Studio().mixer_window()[0]
    assert intern.route(Studio(), strip) == ("Input 3", "Stereo Out")
    odd = {"kids": [{"AXDescription": "group"}, {"AXDescription": "audio plug-in"}, {"AXDescription": "channel mode"}]}
    assert intern.route(Studio(), odd) == (None, None)  # Stereo Out itself looks like this


@pytest.mark.parametrize("jobs", [
    [{"job": "arm", "track": "bass", "on": True}, {"job": "arm", "track": "vocal", "on": True}],
    [{"job": "rename", "track": "bass", "to": "b"}, {"job": "arm", "track": "bass", "on": True}],
    [{"job": "new-track", "kind": "audio", "name": "bass"}],
    [{"job": "arm", "track": "bass", "on": True}, {"job": "rename", "track": "Stereo Out", "to": "x"}],
])
def test_one_wrong_name_refuses_the_whole_list(studio, jobs):
    s, _, go = studio(jobs)
    with pytest.raises(SystemExit, match="nothing done"):
        go()
    assert s.calls == []


def test_output_is_set_and_read(studio):
    s, _, go = studio([{"job": "output", "track": "bass", "to": "Bus 2"}])
    go()
    assert s.outputs == {"bass": "Bus 2"}


def test_a_new_track_that_cannot_be_told_from_the_users_is_not_renamed(studio, capsys):
    s, _, go = studio([{"job": "new-track", "kind": "audio", "name": "pads"}])
    s.default, s.at = "bass", 0  # Logic gives the new one the name of the user's track, right above it
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert [n for n, _ in s.strips] == ["bass", "bass", "synth audio 2", "Stereo Out"]
    assert "cannot tell" in capsys.readouterr().out


def test_nothing_is_changed_when_the_server_numbers_strips_differently(studio):
    s, _, go = studio([{"job": "add-plugin", "track": "bass", "plugin": "Gain"}])
    s.server_order = [1, 0, 2]
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert s.calls == []


def test_another_plugin_than_asked_fails(studio):
    s, _, go = studio([{"job": "add-plugin", "track": "bass", "plugin": "Compressor"}])
    s.wrong_plugin = "Gain"
    with pytest.raises(SystemExit, match="stopped"):
        go()


@pytest.mark.parametrize("shown, full", [("PitchCor", "Pitch Correction"), ("Tube EQ", "Vintage Tube EQ"),
                                         ("AdLimit", "Adaptive Limiter"), ("Channel EQ", "Channel EQ")])
def test_shortened_plugin_names(shown, full):
    assert intern.is_short_for(shown, full) and not intern.is_short_for("Gain", full) and not intern.is_short_for("", full)


@pytest.mark.parametrize("shown, full", [("Limiter", "Adaptive Limiter"), ("Delay", "Stereo Delay"), ("EQ", "Channel EQ")])
def test_a_similar_plugin_name_is_not_enough(shown, full):
    assert not intern.is_short_for(shown, full)


def test_a_cut_off_run_leaves_a_trace(studio, monkeypatch):
    _, path, go = studio([{"job": "arm", "track": "bass", "on": True}])

    def killed(self, job):
        raise KeyboardInterrupt
    monkeypatch.setattr(intern.Worker, "do", killed)
    with pytest.raises(KeyboardInterrupt):
        go()
    assert "started, no result" in path.with_name("intern-1-result.json").read_text()


def test_a_slow_list_stops_between_jobs(studio, monkeypatch):
    s, _, go = studio([{"job": "arm", "track": "bass", "on": True}])
    monkeypatch.setattr(intern, "MAX_SECONDS", -1)
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert s.calls == []


ALERT = {"AXDescription": "alert", "kids": [{"AXRole": "AXStaticText", "AXValue": "No input source selected!"},
                                            {"AXRole": "AXButton", "AXTitle": "OK"}]}


def test_an_alert_is_quoted_and_not_answered(studio, monkeypatch, capsys):
    """Seen live: arming a track whose input the audio device does not have."""
    s, _, go = studio([{"job": "arm", "track": "bass", "on": True}, {"job": "mute", "track": "bass", "on": True}])
    monkeypatch.setattr(s, "press", lambda element: (s.calls.append(element["key"]), s.windows.append(ALERT)))
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert "Logic says: No input source selected! (still open" in capsys.readouterr().out
    assert s.calls == [("bass", "record")] and s.windows == [ALERT]


def test_no_job_starts_while_an_alert_is_open(studio):
    s, _, go = studio([{"job": "mute", "track": "bass", "on": True}])
    s.windows = [ALERT]
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert not s.calls


def test_a_track_without_the_button_fails(studio, capsys):
    _, _, go = studio([{"job": "arm", "track": "Stereo Out", "on": True}])
    with pytest.raises(SystemExit, match="stopped"):
        go()
    assert "no readable record button" in capsys.readouterr().out


def test_the_same_list_planned_again_needs_its_own_code(record, capsys):
    codes = []
    for _ in range(2):
        intern.plan(record, '[{"job": "mute", "track": "a", "on": true}]')
        codes.append(capsys.readouterr().out.split("code: ")[1].strip())
    with pytest.raises(SystemExit, match="code"):
        intern.load_plan(record, "intern-2.json", codes[0])
    assert intern.load_plan(record, "intern-2.json", codes[1])


def test_repeated_name_is_refused():
    with pytest.raises(SystemExit, match="2 tracks"):
        intern.check_names([{"job": "arm", "track": "a", "on": True}], ["a", "a"])


def test_a_list_runs_only_once(studio):
    s, _, go = studio([{"job": "arm", "track": "bass", "on": True}])
    go()
    with pytest.raises(SystemExit, match="already started"):
        go()
    assert len(s.calls) == 1


# --- the list and its code ---

@pytest.fixture
def record(tmp_path):
    path = tmp_path / "copy-record.json"
    path.write_text("{}")
    return path


def test_plan_then_load_needs_the_same_list_and_code(record, capsys):
    intern.plan(record, '[{"job": "rename", "track": "a", "to": "b"}]')
    out = capsys.readouterr().out
    code = out.split("code: ")[1].strip()
    assert "rename 'a' to 'b'" in out
    assert intern.load_plan(record, "intern-1.json", code)[1][0]["to"] == "b"
    with pytest.raises(SystemExit, match="code"):
        intern.load_plan(record, "intern-1.json", "00000000")
    (record.parent / "intern-1.json").write_text('[{"job": "rename", "track": "a", "to": "c"}]')
    with pytest.raises(SystemExit, match="code"):
        intern.load_plan(record, "intern-1.json", code)


def test_plan_never_starts_logic(record, monkeypatch):
    monkeypatch.setattr(intern.logic_ax, "Logic", lambda: pytest.fail("touched Logic"))
    monkeypatch.setattr(intern, "Server", lambda: pytest.fail("started the server"))
    intern.main(["--record", str(record), "plan", '[{"job": "mute", "track": "a", "on": true}]'])


@pytest.mark.parametrize("job", [
    {"job": "delete", "track": "a"}, {"job": "save"}, {"job": "bounce"}, "delete everything", {},
    {"job": "rename", "track": "a"}, {"job": "rename", "track": "a", "to": ""}, {"job": "mute", "track": "a", "on": "off"},
    {"job": "fader", "track": "a", "db": 12}, {"job": "fader", "track": "a", "db": True}, {"job": "pan", "track": "a", "value": 64},
    {"job": "output", "track": "a", "to": "Bus 0"}, {"job": "output", "track": "a", "to": "Input 3"},
    {"job": "add-plugin", "track": "a", "plugin": "decapitator"}, {"job": ["x"]}, {"job": "add-plugin", "track": "a", "plugin": "UADx 1176"},
    {"job": "mute", "track": "a", "on": True, "and": "save"}, {"job": "rename", "track": "a", "to": "b\nc"},
])
def test_unknown_or_odd_jobs_are_refused(record, job):
    with pytest.raises(SystemExit, match="nothing planned"):
        intern.plan(record, json.dumps([job]))
    assert not list(record.parent.glob("intern-*"))


# --- the server connection ---

FAKE = """
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    print(json.dumps({"jsonrpc": "2.0", "method": "notifications/message", "params": {}}))
    if m["method"] == "initialize": r = {"serverInfo": {"version": "%s"}}
    elif m["method"] == "resources/read": r = {"contents": [{"text": json.dumps({"strips": [{"id": 0, "name": "bass"}]})}]}
    else: r = {"content": [{"type": "text", "text": json.dumps({"state": m["params"]["arguments"]["params"]["want"]})}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


def test_server_talk_and_refusal():
    server = intern.Server((sys.executable, "-c", FAKE % intern.SERVER_VERSION))
    assert server.mixer() == [{"id": 0, "name": "bass"}]
    assert server.call("logic_tracks", "arm", {"want": "A"}) == {"state": "A"}
    with pytest.raises(SystemExit, match="refused"):
        server.call("logic_tracks", "arm", {"want": "C"})
    server.close()


def test_empty_and_stale_lists_are_not_used(monkeypatch):
    server = object.__new__(intern.Server)
    replies = [{"strips": []}, {"data_source": "cache_stale", "strips": ["old"]}, {"data_source": "ax", "strips": ["new"]}]
    monkeypatch.setattr(server, "ask", lambda *a: {"contents": [{"text": json.dumps(replies.pop(0))}]}, raising=False)
    monkeypatch.setattr(intern.time, "sleep", lambda s: None)
    assert server.mixer() == ["new"]
    replies[:] = [{"data_source": "cache_stale", "strips": ["old"]}]
    with pytest.raises(SystemExit, match="no fresh list"):
        server.resource("logic://mixer", "strips", seconds=-1)


@pytest.mark.parametrize("reply, state", [({"error": "operation_timeout", "effect_unknown": True, "state": "C"}, "unknown"),
                                          ({"error": "operation_timeout", "state": "C"}, None), ({"state": "C"}, None)])
def test_a_server_timeout_is_unknown_and_not_a_refusal(monkeypatch, reply, state):
    server = object.__new__(intern.Server)
    monkeypatch.setattr(server, "ask", lambda *a: {"isError": True, "content": [{"text": json.dumps(reply)}]}, raising=False)
    monkeypatch.setattr(intern.time, "sleep", lambda s: None)
    if state:
        assert server.call("t", "c", {}) == {"state": state}
    else:
        with pytest.raises(SystemExit, match="refused"):
            server.call("t", "c", {})


def test_after_a_timeout_logic_decides(studio):
    job = {"job": "add-plugin", "track": "bass", "plugin": "Gain"}
    _, path, go = studio([job], state="unknown")
    go()
    path.with_name("intern-1-result.json").unlink()
    s, _, go = studio([job], state="unknown")
    s.wrong_plugin = "Limiter"
    with pytest.raises(SystemExit, match="stopped"):
        go()


def test_other_server_version_is_refused():
    with pytest.raises(SystemExit, match="nothing done"):
        intern.Server((sys.executable, "-c", FAKE % "9.9.9"))


# --- the guard ---

GOOD = f"uv run {SCRIPTS / 'intern.py'} --record '/a b/copy-record.json'"


@pytest.mark.parametrize("command", [
    f"{GOOD} list", f"{GOOD} run intern-1.json --code 12ab34cd",
    GOOD + """ plan '[{"job": "rename", "track": "a $(x) & b", "to": "c; d"}]'""",
])
def test_guard_lets_the_script_through(command):
    assert intern_guard.problem({"tool_name": "Bash", "tool_input": {"command": command, "timeout": 600000}}) is None


def test_guard_knows_the_script_by_its_home_path(monkeypatch):
    """The agent's file names the script as ~/..., so that it works on any Mac. A ~ anywhere else is refused."""
    monkeypatch.setenv("HOME", str(SCRIPTS.parent))
    ask = lambda command: intern_guard.problem({"tool_name": "Bash", "tool_input": {"command": command}})
    assert ask("uv run ~/scripts/intern.py --record '/a/b.json' list") is None
    for command in ("uv run ~/scripts/other.py --record x list", "uv run '~/scripts/intern.py' --record x list",
                    "uv run ~root/scripts/intern.py --record x list", "uv run ~/scripts/intern.py --record ~/x list",
                    "uv run ~/scripts/intern.py --record x list; ls", "~/scripts/intern.py list x y"):
        assert ask(command), command


def test_guard_wants_the_long_timeout_for_a_run():
    assert "600000" in intern_guard.problem({"tool_name": "Bash", "tool_input": {"command": f"{GOOD} run intern-1.json --code x"}})


@pytest.mark.parametrize("command", [
    "ls", "osascript -e 'quit'", f"{GOOD} list; ls", f"{GOOD} list && ls", f"{GOOD} list | sh", f"{GOOD} list & ls",
    f"{GOOD} list\nls", f"{GOOD} plan $(ls)", f"{GOOD} plan `ls`", f"{GOOD} plan \"' $(ls) '\"", f"{GOOD} list > /tmp/x",
    f"{GOOD} plan 'a' <(ls)", "uv run /tmp/intern.py list x", f"uv run --with x {SCRIPTS / 'intern.py'} list",
    f"X=1 {GOOD} list", f"python3 {SCRIPTS / 'intern.py'} list x", f"{GOOD} plan 'unclosed", "",
])
def test_guard_refuses_everything_else(command):
    call = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(SCRIPTS / "intern_guard.py")], input=json.dumps(call), text=True,
                          capture_output=True)
    assert done.returncode == 2 and "refused" in done.stderr


def test_guard_lets_the_report_through():
    assert intern_guard.problem({"tool_name": "SubagentHandback", "tool_input": {"message": "done"}}) is None


def test_guard_refuses_other_tools_and_broken_input():
    assert intern_guard.problem({"tool_name": "Write", "tool_input": {}})
    done = subprocess.run([sys.executable, str(SCRIPTS / "intern_guard.py")], input="{", text=True, capture_output=True)
    assert done.returncode == 2


# --- found by the independent check of 2026-12-24 ---

def hide(monkeypatch, s):
    """Rows as Logic gives them: a strip out of view has a name and nothing else."""
    monkeypatch.setattr(intern.Worker, "rows", lambda self: [(n, None if n in s.hidden else list(p)) for n, p in s.strips])


def test_an_old_name_out_of_view_refuses_the_whole_list(studio, monkeypatch):
    s, _, go = studio([{"job": "mute", "track": "bass", "on": True}, {"job": "mute", "track": "Audio 7", "on": True}])
    s.strips.insert(2, ["Audio 7", []])
    s.hidden = {"Audio 7"}
    hide(monkeypatch, s)
    monkeypatch.setattr(intern.Headers, "names", lambda self: ["bass", "synth audio 2", "renamed"])
    with pytest.raises(SystemExit, match="Audio 7.*out of view"):
        go()
    assert not s.calls


@pytest.mark.parametrize("on", [True, False])
def test_switches_are_checked_in_view_at_the_end(studio, on):
    s, _, go = studio([{"job": "mute", "track": "bass", "on": on}, {"job": "mute", "track": "synth audio 2", "on": True}])
    s.on[("bass", "mute")] = not on
    get, press = s.get, s.press
    s.get = lambda e, a: "off" if a == "AXValue" and e.get("key") and e["key"][0] in s.hidden else get(e, a)

    def then_scroll(element):
        name = element["key"][0]
        press(element)
        if name == "synth audio 2":
            s.hidden = {"bass"}
            if not on:
                s.on[("bass", "mute")] = True  # turned back, but the placeholder says off
    s.press = then_scroll
    if on:
        go()
    else:
        with pytest.raises(SystemExit, match="turned this back"):
            go()


def test_a_duplicate_is_fine_when_the_original_scrolls_away(studio, monkeypatch):
    s, _, go = studio([{"job": "duplicate-track", "track": "bass", "name": "bass 2"}])
    hide(monkeypatch, s)
    call = s.call

    def then_scroll(tool, command, params):
        reply = call(tool, command, params)
        if command == "rename":
            s.hidden = {"bass"}
        return reply
    s.call = then_scroll
    go()
    assert [n for n, _ in s.strips][:2] == ["bass", "bass 2"]


@pytest.mark.parametrize("name", ["Pro-Q 3", "Ozone 11", "SSL Native Bus Compressor 2", "Decapitator", "UADx LA-2A", "Alchemy"])
def test_only_logics_own_effects(name):
    assert "not one of Logic's own effects" in intern.check_job({"job": "add-plugin", "track": "a", "plugin": name})


def test_an_alert_after_a_done_job_is_told_and_stops(studio, capsys):
    s, path, go = studio([{"job": "arm", "track": "bass", "on": True}, {"job": "mute", "track": "bass", "on": True}])
    press = s.press
    s.press = lambda e: (press(e), s.windows.append(ALERT))
    with pytest.raises(SystemExit, match="Logic shows an alert"):
        go()
    out = capsys.readouterr().out
    assert "1. DONE" in out and "Logic says" in out and "2. NOT DONE" in out and len(s.calls) == 1


@pytest.mark.parametrize("scrolls", [True, False])
def test_an_old_name_in_the_servers_pane_is_scrolled_to(studio, monkeypatch, scrolls):
    """The server reads the main window's Mixer pane, which has its own scroll position. Seen live 2026-12-24."""
    s, _, go = studio([{"job": "add-plugin", "track": "bass", "plugin": "Gain"}])
    names, moved = s.mixer, []
    monkeypatch.setattr(intern.Worker, "scroll_to", lambda self, index: moved.append(index))
    s.mixer = lambda: names() if moved and scrolls else [{"name": "old"}, *names()[1:]]
    if scrolls:
        go()
        assert moved == [0] and s.strips[0] == ["bass", ["Noise Gate", "Gain"]]
    else:
        with pytest.raises(SystemExit, match="stopped"):
            go()
        assert not s.calls
