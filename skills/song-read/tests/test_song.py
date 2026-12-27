"""song.json: contents, stems mode, determinism, never overwrite, the command line."""
import json

import numpy as np
import pytest

from conftest import make_track, write
from songread import cli
from songread.song import analyze, write as write_song


def test_fields(four_floor_song):
    d = four_floor_song
    assert set(d) >= {"version", "input", "stems", "grid", "onsets", "bars", "strength", "unknowns", "generated_at"}
    assert set(d["input"]) == {"path", "sha256", "duration_s", "sample_rate", "channels"}
    assert set(d["grid"]) >= {"bpm", "meter", "beat_period", "first_beat", "bar1_s", "beats", "downbeats",
                              "candidates", "ambiguous", "steady_beat", "check"}
    assert d["stems"] is False and set(d["onsets"]) == {"kick", "snare", "hat"}
    assert set(d["strength"][0]) == {"bar", "crescendo", "repetition", "novelty", "power"}


def test_stems_mode(tmp_path):
    y = make_track(128, 16, kick=(0, 4, 8, 12), snare=(4, 12), snare_from=5)
    d = tmp_path / "stems"
    d.mkdir()
    write(d / "drums.wav", y)
    for k in ("vocals", "bass", "other"):
        write(d / f"{k}.wav", np.zeros_like(y))
    mix = write(tmp_path / "mix.wav", y)
    doc = analyze(mix, stems_dir=d)
    assert doc["stems"] and abs(doc["grid"]["bpm"] - 128) < 0.05
    assert "vocal" in doc["onsets"] and len(doc["onsets"]["snare"]) >= 20
    assert set(doc["bars"][2]["stems_db"]) == {"vocals", "drums", "bass", "other"}


def test_stems_folder_without_the_four_names_is_refused_in_words(tmp_path, capsys):
    """Logic's own export has names like "Lead vocal.wav"; it used to end in a libsndfile traceback."""
    d = tmp_path / "stems"
    d.mkdir()
    y = np.zeros(44100, dtype=np.float32)
    write(d / "Lead vocal.wav", y)
    mix = write(tmp_path / "mix.wav", y)
    with pytest.raises(SystemExit) as stop:
        cli.main(["analyze", str(mix), "--stems", str(d), "--out", str(tmp_path / "out")])
    assert "vocals.wav" in str(stop.value) and "leave --stems out" in str(stop.value)


def test_deterministic(four_floor, four_floor_song):
    a, b = dict(four_floor_song), analyze(four_floor)
    a.pop("generated_at"), b.pop("generated_at")
    assert json.dumps(a) == json.dumps(b)


def test_never_overwrite(four_floor_song, tmp_path):
    p1 = write_song(four_floor_song, tmp_path)
    changed = dict(four_floor_song, unknowns=[{"what": "x", "question": "y?"}])
    p2 = write_song(changed, tmp_path)
    p3 = write_song(changed, tmp_path)
    assert (p1.name, p2.name, p3.name) == ("song.json", "song-2.json", "song-3.json")
    assert json.loads(p1.read_text())["unknowns"] == four_floor_song["unknowns"]
    assert "unknowns" in (tmp_path / "song-2.diff.txt").read_text()
    assert "no field changed" in (tmp_path / "song-3.diff.txt").read_text()


def test_cli(four_floor, tmp_path, capsys):
    assert cli.main(["analyze", str(four_floor), "--bpm", "128", "--out", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip().endswith("song.json")
    assert json.loads((tmp_path / "song.json").read_text())["grid"]["bpm"] == 128.0
