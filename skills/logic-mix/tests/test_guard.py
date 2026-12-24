"""Guards of logic_ax.py, tested without Logic: no Accessibility call is made."""
import argparse
import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from logic_ax import check_copy, find_strip, set_mute, write  # noqa: E402


def project(tmp_path, name):
    path = tmp_path / f"{name}.logicx"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def record(tmp_path, original, copy):
    path = tmp_path / "copy-record.json"
    path.write_text(json.dumps({"original": original, "copy": copy}))
    return path


def test_recorded_copy_alone_is_accepted(tmp_path):
    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v1")
    assert check_copy(record(tmp_path, original, copy), [copy + "/"]) == Path(copy)


def test_original_named_mix_v2_is_refused(tmp_path):
    original, copy = project(tmp_path, "song - mix v2"), project(tmp_path, "song mix v3")
    with pytest.raises(SystemExit, match="original is open"):
        check_copy(record(tmp_path, original, copy), [original])


def test_copycat_is_refused(tmp_path):
    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v1")
    with pytest.raises(SystemExit, match="not the recorded copy"):
        check_copy(record(tmp_path, original, copy), [project(tmp_path, "Copycat")])


def test_earlier_version_is_refused(tmp_path):
    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v2")
    with pytest.raises(SystemExit, match="not the recorded copy"):
        check_copy(record(tmp_path, original, copy), [project(tmp_path, "song mix v1")])


def test_same_name_in_another_folder_is_refused(tmp_path):
    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v1")
    with pytest.raises(SystemExit, match="not the recorded copy"):
        check_copy(record(tmp_path, original, copy), [project(tmp_path / "other", "song mix v1")])


def test_missing_record_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="copy record"):
        check_copy(tmp_path / "copy-record.json", [project(tmp_path, "song mix v1")])


@pytest.mark.parametrize("content", ["not json", "{}", '{"original": "a.logicx", "copy": "b.logicx"}'])
def test_bad_record_is_refused(tmp_path, content):
    path = tmp_path / "copy-record.json"
    path.write_text(content)
    with pytest.raises(SystemExit, match="copy record"):
        check_copy(path, ["b.logicx"])


@pytest.mark.parametrize("missing", ["original", "copy"])
def test_recorded_path_that_does_not_exist_is_refused(tmp_path, missing):
    paths = {"original": project(tmp_path, "song"), "copy": project(tmp_path, "song mix v1")}
    opened = paths["copy"]
    paths[missing] = str(tmp_path / "gone.logicx")
    if missing == "original":  # the real original is recorded as the copy
        opened = paths["copy"] = project(tmp_path, "song")
    else:
        opened = paths["copy"]
    with pytest.raises(SystemExit, match=f"recorded {missing} does not exist"):
        check_copy(record(tmp_path, paths["original"], paths["copy"]), [opened])


def test_copy_equal_to_original_is_refused(tmp_path):
    original = project(tmp_path, "song mix v1")
    with pytest.raises(SystemExit, match="same project"):
        check_copy(record(tmp_path, original, original.upper().replace(".LOGICX", ".logicx")), [original])


def test_two_projects_open_is_refused(tmp_path):
    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v1")
    for second in (original, project(tmp_path, "another")):
        with pytest.raises(SystemExit, match="original is open|only the copy"):
            check_copy(record(tmp_path, original, copy), [copy, second])


def test_nothing_open_is_refused(tmp_path):
    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v1")
    with pytest.raises(SystemExit, match="only the copy"):
        check_copy(record(tmp_path, original, copy), [])


def test_strip_is_matched_by_name():
    names = ["guitar", "bass", "guitar"]
    assert find_strip(names, "bass", None) == 1
    assert find_strip(names, "guitar", 2) == 2
    for name, track, why in (("guitar", None, "more than one"), ("kick", None, "no strip"),
                             ("bass", 0, "not 'bass'"), ("bass", 9, "no track")):
        with pytest.raises(SystemExit, match=why):
            find_strip(names, name, track)


class FakeLogic:
    def __init__(self, value, works=True):
        self.value, self.works, self.presses = value, works, 0

    def get(self, element, attribute):
        return self.value

    def press(self, element):
        self.presses += 1
        if self.works:
            self.value = "on" if self.value == "off" else "off"


@pytest.mark.parametrize("start,want,presses", [("off", "on", 1), ("on", "off", 1), ("on", "on", 0)])
def test_mute_presses_only_when_needed(start, want, presses):
    logic = FakeLogic(start)
    assert set_mute(logic, object(), want) == (start, want)
    assert logic.presses == presses


def test_mute_readback_mismatch_is_reported():
    assert set_mute(FakeLogic("off", works=False), object(), "on") == ("off", "off")


def test_mute_with_unknown_state_is_not_pressed():
    logic = FakeLogic("1")
    with pytest.raises(SystemExit, match="cannot read mute"):
        set_mute(logic, object(), "on")
    assert logic.presses == 0


class FakeMixer:
    """One strip, 'bass'. Like Logic, each slider write moves one step."""

    def __init__(self):
        self.controls = {"volume fader": 173.0, "pan": 0.0, "mute": "off"}

    def get(self, element, attribute):
        if element in ("strip", "name"):
            return "bass"
        value = self.controls[element]
        if element == "volume fader" and attribute == "AXValueDescription":
            return f"{(value - 173) / 10:.1f} dB".replace(".", ",")
        return str(int(value)) if attribute == "AXValueDescription" else value

    def control(self, strip, description):
        return description

    def set(self, element, value):
        step = (value > self.controls[element]) - (value < self.controls[element])
        self.controls[element] += step

    def press(self, element):
        self.controls[element] = "on" if self.controls[element] == "off" else "off"


@pytest.mark.parametrize("change,expected", [
    ({"fader_db": -4.0}, "fader db before 0.0, requested -4.0, read back -4.0 ok"),
    ({"pan": -40}, "pan before 0.0, requested -40.0, read back -40.0 (description -40) ok"),
    ({"mute": "on"}, "mute before off, requested on, read back on ok"),
])
def test_write_reports_readback(change, expected, capsys, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    args = argparse.Namespace(name="bass", track=None, **{"fader_db": None, "pan": None, "mute": None, **change})
    with pytest.raises(SystemExit) as stop:
        write(FakeMixer(), ["strip"], args)
    assert stop.value.code == 0
    assert expected in capsys.readouterr().out.lower()


def test_an_untitled_project_counts_as_open(tmp_path):
    import logic_ax

    original, copy = project(tmp_path, "song"), project(tmp_path, "song mix v1")
    windows = [{"AXDocument": Path(copy).as_uri(), "AXTitle": "song mix v1 - Tracks"},
               {"AXTitle": "Untitled - Tracks"}, {"AXTitle": "bass"}]
    fake = argparse.Namespace(windows=lambda: windows, get=lambda window, attribute: window.get(attribute))
    found = logic_ax.Logic.open_projects(fake)
    assert "Untitled - Tracks" in found and len(found) == 2
    with pytest.raises(SystemExit, match="only the copy"):
        check_copy(record(tmp_path, original, copy), found)
