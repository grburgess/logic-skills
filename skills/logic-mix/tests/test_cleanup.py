"""cleanup.py on a made-up song in a scratch folder. The real Trash and production folders are never used."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import cleanup  # noqa: E402

LEFTOVERS = {"stems/bass.wav", "stems-1/bass.wav", "groups-0/git.wav", "sketch-b/pad.wav", "round-1.wav",
             "round-2b.wav", "review-0/index.html", "review-0/audio/a.wav", "Song - review-0.zip",
             "blind-1/abc.wav", "listen-A/x.wav", "part4-preview/y.wav", "bounces/stage3.wav", "bounces/v2.wav",
             "bounces/final-attempt1.wav", "final/older.wav", "mixer-read-0.err"}
KEPT = {"copy-record.json", "changes.md", "plan.md", "digest.md", "song mix v1 handoff.md", "skill-notes.md",
        "notes-before-1.md", "mix.json", "params-stage1.json", "blind-1.txt", "blind-1/key/key.json",
        "stems/bass.wav.json", "round-0.wav", "bounces/stage0.wav", "final/master.wav", "oddity.xyz",
        "v5-A2.wav", "full.err", "stems/strange.pdf", ".DS_Store"}


def audio(path, seconds=1.0, level=0.1):
    path.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(path, 8000, np.full((int(8000 * seconds), 2), level, np.float32))
    return path


@pytest.fixture
def song(tmp_path):
    production, trash, music = tmp_path / "production", tmp_path / "Trash", tmp_path / "Logic"
    trash.mkdir()
    delivered = audio(production / "personal/mix/song - mix v1.wav", 2.0, 0.5)
    folder = music / "song - mix v1 files"
    folder.mkdir(parents=True)
    for i, name in enumerate(sorted(LEFTOVERS | KEPT)):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name == "final/master.wav":
            path.write_bytes(delivered.read_bytes())
        elif name.endswith(".wav"):
            audio(path, 0.1, 0.01 * (i % 9 + 1))
        else:
            path.write_text("" if name == "mixer-read-0.err" else "text")
    original = music / "song.logicx"
    for project in (original, music / "song - mix v1.logicx", folder / "inside.logicx"):
        project.mkdir()
        (project / "ProjectData").write_bytes(b"x" * 100)
    audio(folder / "inside.logicx/Media/stems/take.wav", 0.1)
    (folder / "copy-record.json").write_text(json.dumps({"original": str(original),
                                                         "copy": str(music / "song - mix v1.logicx")}))

    class Song:
        pass

    s = Song()
    s.folder, s.production, s.trash, s.delivered, s.music, s.tmp = folder, production, trash, delivered, music, tmp_path

    def run(*args):
        try:
            cleanup.main([str(a) for a in args], production=production, trash=trash)
        except SystemExit as stop:
            return str(stop.code)
        return ""

    def listing(*extra, name="list.json", finished=True):
        out = run(folder, "--delivered", delivered, "--final-seconds", "2", "--save", tmp_path / name,
                  *(["--finished"] if finished else []), *extra)
        assert out == "", out
        return json.loads((tmp_path / name).read_text())

    s.run, s.listing = run, listing
    return s


def offered(listing, folder):
    return {str(Path(e["path"]).relative_to(folder.resolve())) for e in listing["entries"] if e["remove"]}


def snapshot(root):
    return {str(p): (p.lstat().st_size, p.lstat().st_mtime_ns) for p in root.rglob("*") if p.name != "list.json"}


def test_list_mode_offers_the_leftovers_and_changes_nothing(song, capsys):
    before = snapshot(song.tmp)
    listing = song.listing()
    assert offered(listing, song.folder) == LEFTOVERS
    assert snapshot(song.tmp) == before
    out = capsys.readouterr().out
    assert "not recognised, your call" in out and "Logic projects of this song" in out
    assert {Path(p).name for p, _ in listing["projects"]} == {"song.logicx", "song - mix v1.logicx"}


def test_unfinished_song_offers_nothing(song):
    assert offered(song.listing(finished=False), song.folder) == set()


def test_keep_and_also(song):
    listing = song.listing("--keep", song.folder / "bounces/v2.wav", "--also", song.folder / "v5-A2.wav")
    assert offered(listing, song.folder) == LEFTOVERS - {"bounces/v2.wav"} | {"v5-A2.wav"}
    out = song.run(song.folder, "--delivered", song.delivered, "--final-seconds", "2", "--finished",
                   "--also", song.folder / "changes.md")
    assert "only takes files listed as not recognised" in out


def test_projects_and_production_are_never_offered_even_through_links(song):
    other = audio(song.production / "personal/master/other.wav")
    (song.folder / "stems/linked.wav").symlink_to(other)
    (song.folder / "groups-9").symlink_to(song.production / "personal/master")
    (song.folder / "blind-9").symlink_to(song.music / "song.logicx")
    listing = song.listing()
    assert offered(listing, song.folder) == LEFTOVERS
    assert not any(".logicx/" in e["path"] for e in listing["entries"])
    assert song.run("--apply", "--list", song.tmp / "list.json") == ""
    assert other.exists() and (song.music / "song.logicx/ProjectData").exists()
    assert (song.folder / "inside.logicx/Media/stems/take.wav").exists()


@pytest.mark.parametrize("folder", ["production/personal/mix", "Logic/song.logicx", "Logic",
                                    "Project Templates/x"])
def test_only_a_working_folder_is_accepted(song, folder):
    target = song.tmp / folder
    target.mkdir(parents=True, exist_ok=True)
    if folder != "Logic":
        (target / "copy-record.json").write_text("{}")
    out = song.run(target, "--delivered", song.delivered, "--final-seconds", "2")
    assert "working folder" in out


@pytest.mark.parametrize("case, message", [("missing", "no delivered WAV"), ("elsewhere", "not in a delivery folder"),
                                           ("length", "the final version"), ("unreadable", "cannot read")])
def test_refuses_without_a_good_delivered_wav(song, case, message):
    delivered, seconds = song.delivered, "2"
    if case == "missing":
        delivered = song.delivered.with_name("none.wav")
    elif case == "elsewhere":
        delivered = audio(song.tmp / "elsewhere.wav", 2.0)
    elif case == "length":
        seconds = "3"
    else:
        delivered.write_bytes(b"not audio")
    out = song.run(song.folder, "--delivered", delivered, "--final-seconds", seconds, "--finished")
    assert message in out


def test_apply_refuses_if_the_delivered_wav_has_gone(song):
    song.listing()
    song.delivered.unlink()
    assert "no delivered WAV" in song.run("--apply", "--list", song.tmp / "list.json")
    assert list(song.trash.iterdir()) == []


def test_apply_moves_only_the_list_and_deletes_nothing(song):
    sizes = {name: (song.folder / name).stat().st_size for name in LEFTOVERS}
    song.listing()
    late = audio(song.folder / "round-3.wav")  # made after the list: not approved
    assert song.run("--apply", "--list", song.tmp / "list.json") == ""
    assert late.exists()
    assert all(not (song.folder / name).exists() for name in LEFTOVERS)
    assert all((song.folder / name).exists() for name in KEPT)
    [batch] = song.trash.iterdir()
    assert {name: (batch / song.folder.name / name).stat().st_size for name in LEFTOVERS} == sizes


@pytest.mark.parametrize("change", ["content", "gone", "protected"])
def test_apply_refuses_the_whole_run_if_anything_changed(song, change):
    listing = song.listing()
    target = song.folder / "round-1.wav"
    if change == "content":
        audio(target, 0.5)
    elif change == "gone":
        target.unlink()
    else:  # a list edited by hand cannot take a kept file
        entry = next(e for e in listing["entries"] if e["path"].endswith("changes.md"))
        entry["remove"] = True
        (song.tmp / "list.json").write_text(json.dumps(listing))
    assert "nothing moved" in song.run("--apply", "--list", song.tmp / "list.json")
    assert list(song.trash.iterdir()) == []
    assert (song.folder / "changes.md").exists() and (song.folder / "stems/bass.wav").exists()


def test_trash_name_collision(song, monkeypatch):
    monkeypatch.setattr(cleanup.time, "strftime", lambda fmt: "now")
    there = song.trash / "logic cleanup now"
    there.mkdir()
    (there / "mine.txt").write_text("already in the Trash")
    (song.trash / "logic cleanup now 2").write_text("a file of that name")
    song.listing()
    assert song.run("--apply", "--list", song.tmp / "list.json") == ""
    assert (song.trash / "logic cleanup now 3" / song.folder.name / "round-1.wav").exists()
    assert os.listdir(there) == ["mine.txt"]
    assert (song.trash / "logic cleanup now 2").read_text() == "a file of that name"


def test_an_approved_list_is_never_overwritten(song):
    song.listing()
    with pytest.raises(FileExistsError):
        song.listing()


# --- a throwaway test master: no delivered WAV, the whole folder ---

def throwaway(tmp_path, name="throwaway - master v1", copy=None, original=None):
    folder = tmp_path / "Logic" / name
    project = folder / f"{name}.logicx"
    project.mkdir(parents=True)
    (project / "ProjectData").write_bytes(b"x" * 100)
    audio(folder / "bounces/test-32.wav", 0.1)
    (folder / "copy-record.json").write_text(json.dumps({
        "original": str(original or tmp_path / "templates/master session.logicx"), "copy": str(copy or project)}))
    return folder


def run_throwaway(tmp_path, *args):
    try:
        cleanup.main([str(a) for a in args], production=tmp_path / "production", trash=tmp_path / "Trash")
    except SystemExit as stop:
        return str(stop.code)
    return ""


def test_throwaway_master_is_listed_then_moved_whole(tmp_path, capsys):
    folder = throwaway(tmp_path)
    (tmp_path / "Trash").mkdir()
    before = snapshot(folder)
    assert run_throwaway(tmp_path, "--throwaway", folder, "--save", tmp_path / "list.json") == ""
    shown = capsys.readouterr().out
    assert "whole test master folder" in shown and "throwaway - master v1.logicx" in shown
    assert snapshot(folder) == before and list((tmp_path / "Trash").iterdir()) == []
    assert run_throwaway(tmp_path, "--apply", "--list", tmp_path / "list.json") == ""
    assert not folder.exists()
    (moved,) = (tmp_path / "Trash").glob("logic cleanup */throwaway - master v1")
    assert (moved / "throwaway - master v1.logicx/ProjectData").read_bytes() == b"x" * 100


@pytest.mark.parametrize("name", ["song - master v1", "throwaway song - master v1", "throwaway - mix v1 files",
                                  "throwaway - master v1 keep"])
def test_only_the_song_named_throwaway(tmp_path, name):
    assert "not a throwaway test master" in run_throwaway(tmp_path, "--throwaway", throwaway(tmp_path, name))


def test_the_record_must_say_throwaway_too(tmp_path):
    folder = throwaway(tmp_path, copy=tmp_path / "Logic/song - master v1/song - master v1.logicx")
    assert "does not say" in run_throwaway(tmp_path, "--throwaway", folder)


@pytest.mark.parametrize("break_it, message", [
    (lambda f: (f / "copy-record.json").unlink(), "no copy-record.json"),
    (lambda f: (f / "copy-record.json").write_text("{}"), "cannot read the copy record"),
    (lambda f: (f / "keep.logicx").mkdir(), "other Logic projects"),
    (lambda f: (f / "bounces/keep.logicx").mkdir(), "other Logic projects"),
    (lambda f: (f / f"{f.name}.logicx").rename(f.parent / "away.logicx"), "does not say"),
    (lambda f: (f / "copy-record.json").write_text(json.dumps(
        {"original": str(f / "a.logicx"), "copy": str(f / f"{f.name}.logicx")})), "does not say")])
def test_a_throwaway_folder_holding_more_than_a_test_is_refused(tmp_path, break_it, message):
    folder = throwaway(tmp_path)
    break_it(folder)
    assert message in run_throwaway(tmp_path, "--throwaway", folder)


def test_a_link_to_a_throwaway_folder_is_refused(tmp_path):
    folder = throwaway(tmp_path)
    link = tmp_path / "throwaway - master v1"
    link.symlink_to(folder)
    assert "a link" in run_throwaway(tmp_path, "--throwaway", link)


def test_throwaway_under_production_is_refused(tmp_path):
    folder = throwaway(tmp_path / "production")
    assert "never a working folder" in run_throwaway(tmp_path, "--throwaway", folder)


@pytest.mark.parametrize("change", [
    lambda f: (f / "new.wav").write_bytes(b"new"),
    lambda f: (f / "bounces/test-32.wav").unlink(),
    lambda f: (f / f"{f.name}.logicx/ProjectData").write_bytes(b"saved again"),
    lambda f: (f / "empty").mkdir()])
def test_a_changed_throwaway_folder_is_not_moved(tmp_path, change):
    folder = throwaway(tmp_path)
    (tmp_path / "Trash").mkdir()
    assert run_throwaway(tmp_path, "--throwaway", folder, "--save", tmp_path / "list.json") == ""
    change(folder)
    assert "changed since the list was made" in run_throwaway(tmp_path, "--apply", "--list", tmp_path / "list.json")
    assert folder.exists() and list((tmp_path / "Trash").iterdir()) == []


@pytest.mark.parametrize("extra", [["--finished"], ["--keep", "x"], ["--delivered", "x"], ["some folder"]])
def test_throwaway_takes_nothing_else(tmp_path, extra):
    folder = throwaway(tmp_path)
    assert run_throwaway(tmp_path, "--throwaway", folder, *extra) == "2"
    assert folder.exists()


def test_any_test_project_in_the_throwaway_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(cleanup, "WORK", tmp_path / "work")
    folder = throwaway(tmp_path, "throwaway - soundtoys")
    assert "not a throwaway" in run_throwaway(tmp_path, "--throwaway", folder)
    place = tmp_path / "work/throwaway/throwaway - soundtoys"
    place.parent.mkdir(parents=True)
    folder.rename(place)
    (place / "copy-record.json").write_text(json.dumps({
        "original": str(tmp_path / "song.logicx"), "copy": str(place / "throwaway - soundtoys.logicx")}))
    assert run_throwaway(tmp_path, "--throwaway", place) == ""


def test_projects_in_the_song_folder_are_shown(tmp_path):
    work, song = tmp_path / "work/song/mix v1", tmp_path / "Logic/song"
    work.mkdir(parents=True)
    for p in (tmp_path / "Logic/song.logicx", song / "song - mix v1.logicx", song / "song - mix v2.logicx"):
        p.mkdir(parents=True)
    (work / "copy-record.json").write_text(json.dumps({
        "original": str(tmp_path / "Logic/song.logicx"), "copy": str(song / "song - mix v1.logicx")}))
    assert {Path(p).name for p, _ in cleanup.projects([work])} == {
        "song.logicx", "song - mix v1.logicx", "song - mix v2.logicx"}
