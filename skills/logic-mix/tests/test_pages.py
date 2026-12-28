"""Checks of the song-read page on made-up audio and a made-up song.json. ffmpeg encodes; no browser."""
import copy
import hashlib
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from pages import main, song_read_data  # noqa: E402

SR, SECONDS = 44100, 8


def write_wav(path):
    t = np.arange(SR * SECONDS) / SR
    x = 0.4 * np.sin(2 * np.pi * 60 * t) * (t < 4) + 0.3 * np.sin(2 * np.pi * 800 * t) * (t >= 4)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def song(audio=None):
    def section(i, start, role, loud):
        return {"index": i, "start_s": start, "end_s": start + 4, "start_bar": 2 * i + 1, "end_bar": 2 * i + 2,
                "role": role, "loudness_rel": loud, "density": 6.0, "brightness": -3.0, "low_end": 0.5, "vocal": None,
                "direction": "rising", "power_change": 0.2, "repeats_section": None}
    sha = hashlib.sha256(audio.read_bytes()).hexdigest() if audio else "0" * 64
    return {"input": {"path": "made-up.wav", "sha256": sha, "duration_s": SECONDS},
            "grid": {"bpm": 120.0, "bar1_s": 0.0, "ambiguous": False, "downbeat_flagged": False,
                     "check": {"verdict": "ok"}, "phrase_check": {"verdict": "ok", "offset_bars": 0}},
            "sections": [section(0, 0, "intro", 0.5), section(1, 4, "peak", 1.0)],
            "bars": [{"bar": i + 1, "start": 2.0 * i} for i in range(4)],
            "strength": [{"bar": i + 1, "power": i / 3} for i in range(4)], "unknowns": []}


def text(data):
    return json.dumps(data)


def test_confirmed_grid_is_stated_plainly():
    data = song_read_data(song())
    assert data["tempo"] == "120 BPM" and data["questions"] == []
    assert data["sections"][1]["bars"] == "bars 3 to 4"
    assert "not confirmed" not in text(data)
    assert "The loudest section" in data["sections"][1]["facts"]
    assert "3 dB darker than the song’s typical bar" in data["sections"][0]["facts"]


@pytest.mark.parametrize("change", [
    lambda s: s["grid"].update(downbeat_flagged=True),
    lambda s: s["grid"].update(ambiguous=True),
    lambda s: s["grid"]["check"].update(verdict="suspect"),
    lambda s: s["grid"]["phrase_check"].update(verdict="flagged"),
    lambda s: s["unknowns"].append({"what": "w", "question": "Is bar 1 right?"}),
])
def test_flagged_values_are_never_facts(change):
    doc = song()
    change(doc)
    data = song_read_data(doc)
    assert data["tempo"] == "about 120 BPM, not confirmed"
    assert all(s["bars"].endswith("(not confirmed)") for s in data["sections"])
    assert data["unsure"]


def test_no_grid_means_no_bar_numbers():
    doc = song()
    doc["grid"].update(bpm=None, bar1_s=None, check=None, phrase_check=None, downbeat_flagged=None)
    data = song_read_data(doc)
    assert data["tempo"] == "no steady tempo found"
    assert [s["bars"] for s in data["sections"]] == ["", ""]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("page")
    audio = tmp / "made-up.wav"
    write_wav(audio)
    doc = song(audio)
    doc["unknowns"] = [{"what": "w", "question": "Is </script> bar 1?"}]
    (tmp / "song.json").write_text(json.dumps(doc))
    args = ["song-read", "--song", str(tmp / "song.json"), "--audio", str(audio), "--out", str(tmp / "out"),
            "--title", "<b>made up"]
    main(args)
    return tmp, args, (tmp / "out" / "index.html").read_text()


def payload(page):
    return json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)[1])


def test_page_stands_alone(built):
    tmp, _, page = built
    assert (tmp / "out" / "audio" / "song.m4a").stat().st_size > 1000
    assert not re.search(r"https?:|@import|url\((?!data:)|AudioContext|\{\{", page)
    assert "font/woff2;base64," in page and "<b>made up" not in page
    assert payload(page)["questions"][0]["question"] == "Is </script> bar 1?"


def test_energy_follows_the_audio(built):
    env = payload(built[2])["env"]
    low, mid, high = (np.array(env[k]) for k in ("low", "mid", "high"))
    half = len(low) // 2
    assert low[:half - 2].mean() > 80 and low[half + 2:].mean() < 5
    assert mid[half + 2:].mean() > 80 and mid[2:half - 2].mean() < 5
    assert high[2:-2].mean() < 5


def test_never_overwrites(built):
    tmp, args, page = built
    with pytest.raises(SystemExit, match="already exists"):
        main(args)
    assert (tmp / "out" / "index.html").read_text() == page


def test_refuses_other_audio(built, tmp_path):
    tmp, args, _ = built
    doc = copy.deepcopy(json.loads((tmp / "song.json").read_text()))
    doc["input"]["sha256"] = "1" * 64
    (tmp_path / "song.json").write_text(json.dumps(doc))
    with pytest.raises(SystemExit, match="not the audio"):
        main(["song-read", "--song", str(tmp_path / "song.json"), "--audio", args[4], "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()
