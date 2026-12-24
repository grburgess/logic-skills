"""inserts.py with Logic stubbed: no Accessibility call is made."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import inserts  # noqa: E402


def element(role, name=None, children=(), y=0, **extra):
    return {"AXRole": role, "AXDescription": name, "children": list(children), "AXPosition": SimpleNamespace(y=y), **extra}


class FakeLogic:
    ax = SimpleNamespace(kAXValueCGPointType=0, AXValueGetValue=lambda value, kind, _: (True, value))

    def __init__(self, notice=None):
        self.open, self.pressed, self.notice = [], [], notice
        self.names = ["Radiator", "Decapitator"]  # listed out of order: position decides

    def strips(self, project):
        rows = [element("AXGroup", n, [element("AXButton", "open", plugin=n)], y=y)
                for n, y in zip(self.names, (60, 40))]
        return [element("AXLayoutItem", "bass", rows), element("AXLayoutItem", "vox")]

    def get(self, e, attribute):
        return e.get(attribute)

    def kids(self, e):
        return e["children"]

    def windows(self):
        return self.open

    def control(self, strip, name):
        return next((k for k in strip["children"] if k["AXDescription"] == name), None)

    def press(self, e):
        self.pressed.append(e.get("plugin") or e.get("AXTitle"))
        if e.get("AXTitle") == "OK":
            self.open, self.notice, self.names = [], None, ["Radiator", "Decapitato"]
        elif self.notice:
            self.open = [element("AXWindow", AXSubrole="AXDialog", children=[
                element("AXStaticText", AXValue=self.notice), element("AXButton", AXTitle="OK")])]
        else:
            self.open = [element("AXWindow", AXTitle="bass")]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)


def ask(slot=0, plugin="Decapitator", name="bass", track=0):
    return SimpleNamespace(slot=slot, plugin=plugin, name=name, track=track)


def test_a_renamed_strip_goes_by_its_name_field(monkeypatch):
    """Logic leaves the strip's own description at the old name."""
    renamed = element("AXLayoutItem", "bass", [element("AXTextField", "name", AXValue="bass DI")])
    logic = FakeLogic()
    logic.strips = lambda project: [renamed]
    assert inserts.inserts(logic, "p")[0][1] == "bass DI"


def test_lists_from_top_to_bottom():
    assert [(t, n, [r[1] for r in rows]) for t, n, rows in inserts.inserts(FakeLogic(), "p")] == [
        (0, "bass", ["Decapitator", "Radiator"]), (1, "vox", [])]


@pytest.mark.parametrize("wrong", [ask(plugin="Radiator"), ask(slot=5), ask(slot=-1), ask(name="vox"), ask(track=1)])
def test_a_wrong_slot_presses_nothing(wrong):
    fake = FakeLogic()
    with pytest.raises(SystemExit, match="nothing opened"):
        inserts.open_slot(fake, "p", wrong)
    assert fake.pressed == []


def test_opens(capsys):
    fake = FakeLogic()
    inserts.open_slot(fake, "p", ask())
    assert fake.pressed == ["Decapitator"] and "opened Decapitator" in capsys.readouterr().out


def test_load_notice_is_closed_and_the_shortened_name_found():
    fake = FakeLogic(notice=inserts.LOAD_NOTICE)
    inserts.open_slot(fake, "p", ask())
    assert fake.pressed == ["Decapitator", "OK", "Decapitato"]


def test_any_other_dialog_is_left_alone():
    fake = FakeLogic(notice="Delete everything?")
    with pytest.raises(SystemExit, match="look at the screen"):
        inserts.open_slot(fake, "p", ask())
    assert "OK" not in fake.pressed


def test_refuses_when_a_window_of_that_name_is_open():
    fake = FakeLogic()
    fake.open = [element("AXWindow", AXTitle="bass")]
    with pytest.raises(SystemExit, match="already open"):
        inserts.open_slot(fake, "p", ask())
