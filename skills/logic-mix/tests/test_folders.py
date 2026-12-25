"""folders.py on temporary folders only."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import folders  # noqa: E402


@pytest.fixture
def original(tmp_path, monkeypatch):
    monkeypatch.setattr(folders, "PROJECTS", tmp_path / "Logic")
    monkeypatch.setattr(folders, "WORK", tmp_path / "work")
    project = tmp_path / "Logic/song.logicx"
    project.mkdir(parents=True)
    (project / "ProjectData").write_text("music")
    return project


def test_mix_makes_the_folders_and_the_record(tmp_path, original):
    folders.main(["mix", "--song", "song", "--version", "5c", "--original", str(original)])
    record = json.loads((tmp_path / "work/song/mix v5c/copy-record.json").read_text())
    assert record == {"original": str(original.resolve()), "copy": str(tmp_path / "Logic/song/song - mix v5c.logicx")}
    assert list((tmp_path / "Logic/song").iterdir()) == []  # the user saves the copy
    with pytest.raises(SystemExit, match="already exists"):
        folders.main(["mix", "--song", "song", "--version", "5c", "--original", str(original)])


def test_throwaway_stays_out_of_the_logic_folder(tmp_path, original):
    folders.main(["throwaway", "--name", "test", "--original", str(original)])
    folder = tmp_path / "work/throwaway/throwaway - test"
    assert (folder / "throwaway - test.logicx/ProjectData").read_text() == "music"
    assert [p.name for p in (tmp_path / "Logic").iterdir()] == ["song.logicx"]
    with pytest.raises(SystemExit, match="already exists"):
        folders.main(["throwaway", "--name", "test", "--original", str(original)])


def test_song_from_a_template_leaves_the_template_alone(tmp_path, original):
    ask = ["song", "--song", "new", "--original", str(original)]
    folders.main(ask)
    made = tmp_path / "Logic/new/new.logicx"
    assert (made / "ProjectData").read_text() == "music" == (original / "ProjectData").read_text()
    record = json.loads((tmp_path / "work/new/recording/copy-record.json").read_text())
    assert record == {"original": str(original.resolve()), "copy": str(made)}
    (made / "ProjectData").write_text("recorded")
    with pytest.raises(SystemExit, match="already exists"):
        folders.main(ask)
    assert (made / "ProjectData").read_text() == "recorded" and (original / "ProjectData").read_text() == "music"


def test_drums_makes_one_folder_and_touches_no_project(tmp_path, original):
    folders.main(["drums", "--song", "song", "--version", "1"])
    assert [p.name for p in (tmp_path / "work/song/drums v1").iterdir()] == ["stems"]
    assert [p.name for p in (tmp_path / "Logic").iterdir()] == ["song.logicx"]
    for version, why in (("1", "already exists"), ("../2", "may not")):
        with pytest.raises(SystemExit, match=why):
            folders.main(["drums", "--song", "song", "--version", version])


@pytest.mark.parametrize("name", ["a/b", "..", ".x", " "])
def test_unsafe_names(tmp_path, original, name):
    with pytest.raises(SystemExit, match="may not"):
        folders.main(["mix", "--song", name, "--version", "1", "--original", str(original)])
    assert not (tmp_path / "work").exists()


def test_the_work_folder_is_not_in_icloud():
    from importlib import reload
    work = reload(folders).WORK
    assert work.parent == Path.home() and work.name == "logic-work"


@pytest.mark.parametrize("script", ["bounce", "group_bounce"])
def test_mix_bounces_refuse_the_logic_folder(script):
    done = subprocess.run(["osascript", str(SCRIPTS / f"{script}.applescript"), "x - mix v1", "/x/Music/Logic/song",
                           "a.wav", "1", "9"], capture_output=True, text=True)
    assert done.returncode and "not the Logic folder" in done.stderr
