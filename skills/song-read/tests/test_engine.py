"""Engine export: the paper-to-film engine's audio.json / spectrum.bin / wave.bin from a synthetic song."""
import json

import numpy as np
import pytest

from conftest import make_track, write
from songread import cli
from songread.engine import export

BPM, T0 = 128, 0.25
KEYS = {"duration", "bpm", "beat_period", "time_signature", "beats", "downbeats", "bar0", "sections", "fps", "rms",
        "low", "mid", "high", "vocal", "drums", "bass", "other", "bass_midi", "onsets", "wave", "spectrum"}


@pytest.fixture(scope="module")
def stem_song(tmp_path_factory):
    root = tmp_path_factory.mktemp("eng")
    y = make_track(BPM, 16, kick=(0, 4, 8, 12), snare=(4, 12), snare_from=5, bass_from=9, t0=T0)
    d = root / "stems"
    d.mkdir()
    write(d / "drums.wav", y)
    t = np.arange(len(y)) / 44100
    write(d / "bass.wav", (0.3 * np.sin(2 * np.pi * 55 * t) * (t > 8)).astype(np.float32))
    for k in ("vocals", "other"):
        write(d / f"{k}.wav", np.zeros_like(y))
    return write(root / "mix.wav", y), d


@pytest.fixture(scope="module")
def exported(stem_song, tmp_path_factory):
    wav, stems = stem_song
    out = tmp_path_factory.mktemp("out")
    spec = out.parent / "sections.json"
    spec.write_text(json.dumps([{"name": "intro", "start_bar": None, "end_bar": 4},
                                {"name": "groove", "start_bar": 4, "end_bar": None}]))
    assert cli.main(["engine", str(wav), "--stems", str(stems), "--bpm", str(BPM), "--first-beat", str(T0),
                     "--sections", str(spec), "--out", str(out)]) == 0
    return out


def test_files_and_sizes(exported):
    doc = json.loads((exported / "audio.json").read_text())
    assert set(doc) == KEYS
    n = doc["spectrum"]["frames"]
    assert n == len(doc["rms"]) == len(doc["vocal"]) == len(doc["bass_midi"]) == int(np.ceil(doc["duration"] * 100))
    assert (exported / "spectrum.bin").stat().st_size == n * (64 + 12)
    assert abs((exported / "wave.bin").stat().st_size / 4 - 11025 * doc["duration"]) <= 1
    assert set(doc["onsets"]) == {"kick", "snare", "hat", "vocal"} and len(doc["onsets"]["kick"]) >= 60
    assert doc["bar0"] == T0 and abs(doc["bpm"] - BPM) < 1e-6 and doc["downbeats"][0] == T0


def test_sections_from_bar_file(exported):
    doc = json.loads((exported / "audio.json").read_text())
    bar = 4 * 60 / BPM
    assert [s["name"] for s in doc["sections"]] == ["intro", "groove"]
    assert doc["sections"][0]["start"] == 0.0 and doc["sections"][1]["start"] == round(T0 + 4 * bar, 3)
    assert doc["sections"][1]["end"] == doc["duration"] and max(s["energy"] for s in doc["sections"]) == 1.0


def test_never_overwrites(stem_song, exported):
    wav, stems = stem_song
    before = (exported / "audio.json").read_bytes()
    with pytest.raises(SystemExit, match="never overwrites"):
        export(wav, exported, stems, BPM, T0)
    assert (exported / "audio.json").read_bytes() == before


def test_proposed_sections_and_no_stems(stem_song, tmp_path):
    wav, _ = stem_song
    path, doc, notes = export(wav, tmp_path, bpm=BPM, first_beat=T0)
    assert doc["sections"][0]["start"] == 0.0 and doc["sections"][-1]["end"] == doc["duration"]
    assert "vocal" not in doc and "bass_midi" not in doc and notes[0].startswith("no stems")
    assert (tmp_path / "spectrum.bin").stat().st_size == doc["spectrum"]["frames"] * 76
