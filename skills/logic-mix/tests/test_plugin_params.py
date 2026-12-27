"""plugin_params.py with Logic stubbed: no Accessibility call is made."""
import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import plugin_params  # noqa: E402


def element(role, value=None, children=(), **extra):
    return {"AXRole": role, "AXValue": value, "children": list(children), **extra}


class FakeLogic:
    """One Compressor window on 'bass'. Each slider write moves one step."""

    def __init__(self, open_paths, stuck=False):
        self.paths, self.stuck, self.writes = open_paths, stuck, 0
        self.slider = element("AXSlider", 100.0)
        self.display = element("AXGroup", display=lambda: f"{(self.slider['AXValue'] - 100) / 10:.1f} dB".replace(".", ","))
        self.box = element("AXCheckBox", 0)
        rows = [self.row("Threshold:", self.slider, self.display), self.row("Auto Release:", self.box)]
        table = element("AXTable", children=rows)
        self.window = element("AXWindow", children=[element("AXStaticText", "Compressor"), table],
                              AXTitle="bass")

    @staticmethod
    def row(label, *controls):
        return element("AXRow", children=[element("AXCell", children=[element("AXStaticText", label), *controls])])

    def open_projects(self):
        return self.paths

    def windows(self):
        return [self.window]

    def get(self, e, attribute):
        if attribute == "AXValue" and "display" in e:
            return e["display"]()
        return e.get(attribute)

    def kids(self, e):
        return e["children"]

    def set(self, e, value):
        self.writes += 1
        if not self.stuck:
            e["AXValue"] += (value > e["AXValue"]) - (value < e["AXValue"])

    def press(self, e):
        self.writes += 1
        if not self.stuck:
            e["AXValue"] = 1 - e["AXValue"]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    original, copy = tmp_path / "song.logicx", tmp_path / "song - mix v1.logicx"
    original.mkdir(), copy.mkdir()
    record = tmp_path / "copy-record.json"
    record.write_text(json.dumps({"original": str(original), "copy": str(copy)}))
    monkeypatch.setattr("time.sleep", lambda seconds: None)

    def run(*args, open_path=copy, stuck=False):
        fake = FakeLogic([str(open_path)], stuck)
        monkeypatch.setattr(plugin_params, "Logic", lambda: fake)
        monkeypatch.setattr(sys, "argv", ["plugin_params.py", "--record", str(record), "--window", "bass",
                                          "--plugin", "Compressor", *args])
        try:
            plugin_params.main()
        except SystemExit as stop:
            return stop.code, fake
        return 0, fake

    run.original = original
    return run


@pytest.mark.parametrize("command", [["list"], ["set", "--param", "Threshold", "--value", "-4"]])
def test_guard_refuses_the_original(setup, command, capsys):
    code, fake = setup(*command, open_path=setup.original)
    assert "original is open" in str(code)
    assert fake.writes == 0 and capsys.readouterr().out == ""


def test_list_prints_display_and_raw(setup, capsys):
    code, fake = setup("list")
    assert code == 0 and fake.writes == 0
    assert json.loads(capsys.readouterr().out) == [
        {"param": "Threshold", "value": "0,0 dB", "raw": 100.0},
        {"param": "Auto Release", "value": "off", "raw": None}]


@pytest.mark.parametrize("args,read_back", [
    (["--param", "Threshold", "--value", "-4"], "-4,0 dB"),
    (["--param", "Threshold", "--raw", "83"], "-1,7 dB"),
    (["--param", "Auto Release", "--value", "on"], "on"),
])
def test_set_reads_back(setup, args, read_back, capsys):
    code, _ = setup("set", *args)
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"read back {read_back}" in out and "OK" in out


@pytest.mark.parametrize("args", [["--param", "Threshold", "--value", "-4"],
                                  ["--param", "Threshold", "--raw", "83"],
                                  ["--param", "Auto Release", "--value", "on"]])
def test_readback_mismatch_exits_nonzero(setup, args, capsys):
    code, _ = setup("set", *args, stuck=True)
    assert code == 1 and "MISMATCH" in capsys.readouterr().out


def test_unknown_parameter_writes_nothing(setup):
    code, fake = setup("set", "--param", "Ratio", "--value", "2")
    assert "no parameter" in str(code) and fake.writes == 0


@pytest.mark.parametrize("expect,written", [("Auto Release=off", True), ("Auto Release=on", False),
                                            ("Ratio=2", False)])
def test_expect_guards_the_write(setup, expect, written):
    code, fake = setup("set", "--param", "Threshold", "--value", "-4", "--expect", expect)
    assert (code == 0) is written and (fake.writes > 0) is written
    if not written:
        assert "nothing written" in str(code)


def test_decapitator_can_be_read():
    assert "Decapitator" in plugin_params.PLUGINS


@pytest.mark.parametrize("text,value", [("1,25 kHz", 1250), ("1,5 s", 1500), ("100 ms", 100),
                                        ("\u22125,5 dB", -5.5), ("3,7:1", 3.7), ("30 Hz", 30)])
def test_display_units(text, value):
    assert plugin_params.display_number(text) == pytest.approx(value)


class FakeAx:
    """Popup menus: AXPress on the popup opens the menu, AXPress on an item chooses it."""
    kAXValueCGRectType = 0

    def __init__(self):
        self.cancelled = False

    def AXUIElementSetMessagingTimeout(self, element, seconds):
        pass

    def AXValueGetValue(self, value, kind, _):
        return True, value

    def AXUIElementPerformAction(self, e, action):
        if action == "AXCancel":
            self.cancelled = True
        elif e["AXRole"] == "AXPopUpButton":
            e["children"] = [element("AXMenu", children=[element("AXMenuItem", AXTitle=t, popup=e) for t in e["items"]])]
        elif e["AXRole"] == "AXMenuItem":
            e["popup"]["AXValue"], e["popup"]["children"] = e["AXTitle"], []


class Soundtoys(FakeLogic):
    """An EchoBoy window whose sliders take a jump."""

    def __init__(self, paths, slot=None):
        super().__init__(paths)
        self.ax = FakeAx()
        self.mix = element("AXSlider", 3900.0, AXMinValue=0.0, AXMaxValue=10000.0)
        self.style = element("AXSlider", 0.0, AXMinValue=0.0, AXMaxValue=2.0)
        self.menu = element("AXPopUpButton", "Dual", items=["Single", "Dual"])
        words = ("Tube", "Solid State", "Clean")
        self.capped = lambda: min(self.mix["AXValue"], 5000)
        rows = [self.row("Mix:", self.mix, element("AXGroup", display=lambda: f"{self.mix['AXValue'] / 100:.1f} %")),
                self.row("Gain:", self.mix, element("AXGroup", display=lambda: f"{self.capped() / 100:.1f} dB")),
                self.row("Analog:", self.style, element("AXGroup", display=lambda: words[int(self.style["AXValue"])])),
                self.row("Mode:", self.menu)]
        self.window = element("AXWindow", AXTitle="bass",
                              children=[element("AXStaticText", "EchoBoy"), element("AXTable", children=rows)])

    def set(self, e, value):
        self.writes += 1
        e["AXValue"] = float(value)


@pytest.fixture
def echoboy(setup, tmp_path, monkeypatch):
    def run(param, *value):
        fake = Soundtoys([str(tmp_path / "song - mix v1.logicx")])
        monkeypatch.setattr(plugin_params, "Logic", lambda: fake)
        monkeypatch.setattr(sys, "argv", ["plugin_params.py", "--record", str(tmp_path / "copy-record.json"), "--window",
                                          "bass", "--plugin", "EchoBoy", "set", "--param", param, *value])
        try:
            plugin_params.main()
        except SystemExit as stop:
            return stop.code, fake
    return run


def test_a_slider_that_jumps_needs_few_writes(echoboy):
    code, fake = echoboy("Mix", "--value", "12")
    assert code == 0 and fake.mix["AXValue"] == pytest.approx(1200, abs=5) and fake.writes < 30


def test_raw_jumps_back(echoboy):
    code, fake = echoboy("Mix", "--raw", "7159")
    assert code == 0 and fake.mix["AXValue"] == 7159 and fake.writes == 1


def test_a_value_out_of_reach_is_put_back(echoboy):
    code, fake = echoboy("Gain", "--value", "80")
    assert "put back" in str(code) and fake.mix["AXValue"] == 3900


def test_words_on_a_slider(echoboy):
    code, fake = echoboy("Analog", "--value", "clean")
    assert code == 0 and fake.style["AXValue"] == 2
    code, fake = echoboy("Analog", "--value", "Tape")
    assert "put back to Tube" in str(code) and fake.style["AXValue"] == 0
    code, fake = echoboy("Mix", "--value", "loud")
    assert "takes a number" in str(code) and fake.writes == 0


def test_menu_item_by_exact_name(echoboy):
    code, fake = echoboy("Mode", "--value", "Single")
    assert code == 0 and fake.menu["AXValue"] == "Single"
    code, fake = echoboy("Mode", "--value", "Sing")
    assert "nothing chosen" in str(code) and fake.menu["AXValue"] == "Dual" and fake.ax.cancelled


def test_scrolls_until_the_menu_is_visible():
    from types import SimpleNamespace as N
    bar = element("AXScrollBar", 0.0)

    def rect(y, h):
        return N(origin=N(y=y), size=N(height=h))

    area = element("AXScrollArea", AXFrame=rect(0, 100), AXVerticalScrollBar=bar)
    popup = element("AXPopUpButton", AXParent=area)
    fake = Soundtoys([])
    get = fake.get
    fake.get = lambda e, a: rect(120 - 100 * bar["AXValue"], 20) if e is popup and a == "AXFrame" else get(e, a)
    plugin_params.scroll_to(fake, popup)
    assert 0.4 <= bar["AXValue"] <= 1


def test_dials_that_share_a_name_take_their_section(tmp_path):
    """Vintage Tube EQ, live 2026-12-27: two halves, each with "In", "Low Freq" and "High Freq"."""
    logic = FakeLogic([])
    dial = lambda value: (element("AXSlider", value), element("AXGroup", str(value)))  # noqa: E731
    rows = [logic.row("Program EQ"), logic.row("Low Boost", *dial(1.0)), logic.row("Low Freq", *dial(2.0)),
            logic.row("Mid-Range EQ"), logic.row("Low Freq", *dial(3.0)), logic.row("Drive", *dial(4.0))]
    window = element("AXWindow", children=[element("AXTable", children=rows)])
    found = {name: plugin_params.shown(logic, controls) for name, controls in plugin_params.parameters_of(logic, window)}
    assert found == {"Program EQ": None, "Low Boost": "1.0", "Program EQ/Low Freq": "2.0", "Mid-Range EQ": None,
                     "Mid-Range EQ/Low Freq": "3.0", "Drive": "4.0"}


def test_the_drum_instruments_are_known():
    """Set and read back live on 2026-12-27, with the names added in a scratch copy."""
    assert {"Sampler", "Drum Kit Designer"} <= set(plugin_params.PLUGINS)
