"""Blind check, comparison and ideas pages from made-up audio. ffmpeg encodes; no browser."""
import base64
import json
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from measure import loudness  # noqa: E402
from pages import main  # noqa: E402

SR = 44100


def write_wav(path, seconds, hz, level):
    t = np.arange(int(SR * seconds)) / SR
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((level * np.sin(2 * np.pi * hz * t) * 32767).astype("<i2").tobytes())


def build(tmp_path, kind, doc, name="out"):
    (tmp_path / "data.json").write_text(json.dumps(doc))
    main([kind, "--data", str(tmp_path / "data.json"), "--out", str(tmp_path / name)])
    page = (tmp_path / name / "index.html").read_text()
    return page, json.loads(page.split('id="data">')[1].split("</script>")[0])


def decoded(tmp_path, b64):
    path = tmp_path / "heard.m4a"
    path.write_bytes(base64.b64decode(b64))
    return loudness(path)["integrated_lufs"]


def test_blind_check_keeps_the_key_out_of_the_page(tmp_path):
    write_wav(tmp_path / "secretbass.wav", 20, 110, 0.3)
    clips = [{"at": 2 + 2 * i, "key": {"flagged": "planted-truth" if i % 2 else False}} for i in range(8)]
    page, data = build(tmp_path, "blind-check", {"title": "Notes", "audio": "secretbass.wav", "clips": clips})
    assert len(data["clips"]) == 8 and data["answers"] == ["sticks out", "fine", "cannot tell"]
    assert all(c["mark"] == pytest.approx(1.3 / 2.3, abs=0.01) and c["seconds"] == pytest.approx(2.3, abs=0.01)
               for c in data["clips"])
    assert "planted-truth" not in page and "secretbass" not in page and "http" not in page.split("base64,")[0]
    key = json.loads((tmp_path / "out/key.json").read_text())
    assert [k["clip"] for k in key] == list(range(1, 9)) and sorted(k["at"] for k in key) == [c["at"] for c in clips]
    assert sum(k["flagged"] == "planted-truth" for k in key) == 4


def versions(tmp_path):
    write_wav(tmp_path / "quiet.wav", 8, 440, 0.1)
    write_wav(tmp_path / "loud.wav", 8, 440, 0.6)
    return [{"name": "Quietname", "audio": "quiet.wav"}, {"name": "Loudname", "audio": "loud.wav"}]


def test_compare_is_equally_loud_and_cut_to_its_bars(tmp_path):
    doc = {"title": "Two", "bpm": 120, "bars": [2, 3], "jumps": {"Turn": 3}, "versions": versions(tmp_path)}
    page, data = build(tmp_path, "compare", doc)
    assert data["labels"] == ["Quietname", "Loudname"] and data["length"] == pytest.approx(4)
    assert data["bar"] == 2 and data["firstBar"] == 2 and data["jumps"] == [["Turn", 2]]
    levels = [decoded(tmp_path, b) for b in data["audio"][0]]
    assert abs(levels[0] - levels[1]) < 0.5
    assert not (tmp_path / "out/key.json").exists()


def test_compare_can_keep_levels(tmp_path):
    data = build(tmp_path, "compare", {"title": "Two", "match": False, "versions": versions(tmp_path)})[1]
    levels = [decoded(tmp_path, b) for b in data["audio"][0]]
    assert levels[1] - levels[0] > 10


def test_compare_matches_only_the_views_named(tmp_path):
    found = [dict(v, audio={"song": v["audio"], "alone": v["audio"]}) for v in versions(tmp_path)]
    data = build(tmp_path, "compare", {"title": "Two", "views": ["song", "alone"], "match": ["song"], "versions": found})[1]
    song, alone = ([decoded(tmp_path, b) for b in row] for row in data["audio"])
    assert abs(song[0] - song[1]) < 0.5 and alone[1] - alone[0] > 10 and data["matched"] == ["song"]
    with pytest.raises(SystemExit, match="nowhere"):
        build(tmp_path, "compare", {"title": "Two", "match": ["nowhere"], "versions": versions(tmp_path)}, "bad")


def test_notes_at_the_edges_get_the_same_clip_and_mark(tmp_path):
    write_wav(tmp_path / "bass.wav", 10, 110, 0.3)
    clips = [{"at": 0.2}, {"at": 5.0}, {"at": 9.8}]
    data = build(tmp_path, "blind-check", {"title": "Notes", "audio": "bass.wav", "clips": clips, "shuffle": False})[1]
    assert {(c["mark"], c["seconds"]) for c in data["clips"]} == {(0.5652, 2.3)}


def test_blind_compare_hides_names(tmp_path):
    found = [dict(v, audio={"in the song": v["audio"], "alone": v["audio"]}) for v in versions(tmp_path)]
    doc = {"title": "Two", "blind": True, "views": ["in the song", "alone"], "questions": ["Keep", "Worst"],
           "versions": found}
    page, data = build(tmp_path, "compare", doc)
    assert data["labels"] == ["A", "B"] and len(data["audio"]) == 2
    assert not any(word in page for word in ("Quietname", "Loudname", "quiet.wav", "loud.wav"))
    key = json.loads((tmp_path / "out/key.json").read_text())
    assert sorted(key.values()) == ["Loudname", "Quietname"] and list(key) == ["A", "B"]


def test_ideas_cards_and_their_own_levels(tmp_path):
    versions(tmp_path)
    doc = {"title": "Ideas", "bpm": 120, "now": "loud.wav",
           "ideas": [{"title": "Drop out", "who": "Arranger", "why": "</script> room", "bars": [2, 3],
                      "audio": "quiet.wav"}, {"title": "Alone", "audio": "quiet.wav", "now": None}]}
    page, data = build(tmp_path, "ideas", doc)
    first, second = data["ideas"]
    assert first["why"] == "</script> room" and first["bars"] == [2, 3] and first["length"] == pytest.approx(4)
    assert len(first["audio"][0]) == 2 and len(second["audio"][0]) == 1 and second["length"] == pytest.approx(8, abs=0.1)
    assert data["answers"] == ["keep", "no", "later"] and "</script> room" not in page
    levels = [decoded(tmp_path, b) for b in first["audio"][0]]
    assert levels[0] - levels[1] > 10                    # "as now" stays as loud as it is


@pytest.mark.parametrize("taken", ["index.html", "key.json"])
def test_never_overwrites(tmp_path, taken):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / taken).write_text("mine")
    with pytest.raises(SystemExit, match="already exists"):
        build(tmp_path, "compare", {"title": "Two", "blind": True, "versions": versions(tmp_path)})
    assert (tmp_path / "out" / taken).read_text() == "mine" and len(list((tmp_path / "out").iterdir())) == 1


def test_a_missing_field_is_named(tmp_path):
    with pytest.raises(SystemExit, match="versions"):
        build(tmp_path, "compare", {"title": "Two"})
