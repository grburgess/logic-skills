"""The listening page: hits where the MIDI has them, the song equally loud with and without drums, honest about its limits."""
import json
import re
from pathlib import Path

import numpy as np
import pytest
from make_song import RATE, drums, kits, tone, toy_kit, write

import drum_part
import preview
import song_map
from pages import theme_css

PART = """idea: {idea}
about: Test </script> "part".
without: {without}
bpm: 100
metre: 4/4
bars: 4
track m = toy
swing m.hat 60
late m.snare 12
sound m.kick: Decapitator
[a] 1 bar, 16 steps
m.kick X.........x.....
m.snare ....X.......X...
m.hat ...x..........xx
play
1-4 a
3 b
[b] 1 bar, 16 steps
m.kick X...............
"""
PART = PART.replace("play\n1-4 a\n3 b\n", "") + "play\n1-4 a\n3 b\n"


@pytest.fixture(autouse=True)
def toy(tmp_path, monkeypatch):
    monkeypatch.setattr(kits, "load", lambda name: toy_kit(tmp_path / "kit", name))


def test_hits_are_within_two_ms_of_the_midi(tmp_path):
    part = drum_part.read(PART.format(idea="t", without="nothing"))
    x = np.abs(preview.render(part, 10.6)).max(0)
    start = {}  # the sample's own first loud moment, so that only the placing is judged
    for lane in ("kick", "snare", "hat"):
        shot = np.abs(preview.one_shot(part.kits["m"].zone(lane, 100), 0)).max(0)
        start[lane] = np.argmax(shot > 0.2 * shot.max())
    checked = 0
    for beat, lane, velocity, _, _ in part.hits["m"]:
        at = round(beat * 0.6 * preview.RATE)
        if lane == "hat" and beat % 1 > 0.7:
            continue  # follows another hit too closely to be seen alone
        quiet, new = x[max(0, at - 400): at], x[at: at + 2000]
        loud = np.abs(preview.one_shot(part.kits["m"].zone(lane, velocity), 0)).max() * (velocity / 127) ** 2
        assert abs(np.argmax(new > 0.2 * loud) - start[lane]) <= 0.002 * preview.RATE
        assert not len(quiet) or quiet.max() < 0.2 * loud
        checked += 1
    assert checked >= 10


def test_the_song_is_equally_loud_with_and_without_drums(tmp_path):
    parts = [drum_part.read(PART.format(idea=i, without=w)) for i, w in (("a", "nothing"), ("b", "loop"))]
    song = np.stack([tone([(b, b + 0.9, 45) for b in range(16)], 100, 9.6)] * 2)[:, ::1] * 3
    out, _ = preview.mix(parts, {"song": song, "loop": song * 0.5}, 10)
    both = out["song"] + out["stem:loop"]
    ratio = both[:, 5000:300000] / np.pad(song * 1.5, ((0, 0), (0, 60000)))[:, 5000:300000].clip(1e-9)
    loud = np.abs(song[:, 5000:300000]) > 0.1
    assert np.ptp(ratio[loud & (song[:, 5000:300000] > 0)]) < 1e-6  # one gain for everything, so nothing pumps
    for i in range(2):
        assert np.abs(both + 2 * out[f"drums:{i}"]).max() <= 1.0  # no clipping with the slider at the top


def test_page(tmp_path):
    bass = write(tmp_path / "bass.wav", tone([(b, b + 0.9, 45) for b in range(16)], 100, 10))
    loop = write(tmp_path / "loop.wav", drums({"hat": "x.x." * 16}, 100, 10))
    song_map.main(["--bpm", "100", "--bars", "4", "--part", f"bass={bass}", "--drums", f"loop={loop}", "--out", str(tmp_path / "map")])
    for idea in "ab":
        (tmp_path / f"{idea}.txt").write_text(PART.format(idea=f"Idea {idea}", without="loop" if idea == "a" else "nothing"))
    ask = [str(tmp_path / "a.txt"), str(tmp_path / "b.txt"), "--map", str(tmp_path / "map/song-map.json"), "--stem", f"bass={bass}",
           "--stem", f"loop={loop}", "--title", "T", "--out", str(tmp_path / "page")]
    preview.main(ask)
    page = (tmp_path / "page/index.html").read_text()
    data = json.loads(re.search(r"const D = (.*), A = \{", page)[1])
    source = preview.PAGE.read_text()
    assert theme_css() in page and "function record(" in page and data["env"]["low"]
    assert not re.search(r"#[0-9a-fA-F]{6}\b|font-family:(?!var)|--(serif|sans):", source)
    assert page.count("</script>") == 1 and "__" not in re.sub(r"const D = .*", "", page)
    assert [i["without"] for i in data["ideas"]] == [["loop"], []]
    assert {g["name"]: g["where"] for g in data["ideas"][0]["grids"]} == {"a": "1-2, 4", "b": "3"}  # the fill replaces bar 3
    assert re.findall(r"(?:https?:)?//[\w.]+\.\w+/", re.sub(r'"[A-Za-z0-9+/=]{200,}"', "", page)) == []  # nothing from the network
    assert "without channel strips, room or buses" in page and "are estimates" in page
    with pytest.raises(SystemExit, match="already there"):
        preview.main(ask)


def test_only_rows_that_move_against_the_bar_are_marked():
    text = PART.format(idea="t", without="nothing").replace("m.hat ...x..........xx", "m.hat ~x...\nm.shaker ~x..\nm.tamb ~" + "x..." * 4 + "X..." * 4)
    rows = {r["lane"]: r for r in preview.picture(drum_part.read(text))[0]["rows"]}
    assert {lane: r["own"] for lane, r in rows.items()} == {"m.kick": False, "m.snare": False, "m.hat": False, "m.shaker": True, "m.tamb": True}


def test_a_few_short_hits_do_not_turn_the_page_down():
    text = PART.format(idea="t", without="nothing").replace("1-4 a\n3 b", "4 b").replace("[b] 1 bar, 16 steps\nm.kick", "[b] 1 bar, 16 steps\nm.hat")
    song = np.stack([tone([(b, b + 0.9, 45) for b in range(16)], 100, 9.6)] * 2) * 3
    out, _ = preview.mix([drum_part.read(text)], {"song": song}, 10)
    assert np.abs(out["drums:0"]).max() <= 1.41 * np.abs(out["song"]).max()


def test_stems_that_are_missing_double_or_unnamed(tmp_path):
    bass = write(tmp_path / "bass.wav", tone([(b, b + 0.9, 45) for b in range(16)], 100, 10))
    song_map.main(["--bpm", "100", "--bars", "4", "--part", f"bass={bass}", "--part", f"lead={bass}", "--out", str(tmp_path / "map")])
    (tmp_path / "a.txt").write_text(PART.format(idea="A", without="nothing"))
    ask = [str(tmp_path / "a.txt"), "--map", str(tmp_path / "map/song-map.json"), "--out", str(tmp_path / "page"), "--stem"]
    for wrong in ([f"bass={bass}", "--stem", f"bass={bass}"], [bass]):
        with pytest.raises(SystemExit, match="needs its own name"):
            preview.main(ask + wrong)
    preview.main(ask + [f"bass={bass}"])
    assert "No stem is named lead" in (tmp_path / "page/index.html").read_text()


def test_a_missing_sample_is_said(tmp_path):
    with pytest.raises(SystemExit, match="Sound Library"):
        preview.one_shot((0, 127, 0, 0, RATE, str(tmp_path / "gone.wav")), 0)


def test_the_player_is_made_by_the_click():
    """Safari, 2026-12-27: a player made while the page loads stayed silent after Play, with no message."""
    page = (Path(preview.__file__).parents[1] / "assets/preview_template.html").read_text()
    load, start = page.split("async function load()")[1].split("\n}")[0], page.split("function start()")[1].split("\n}")[0]
    assert "OfflineAudioContext" in load and "new AudioContext" not in load
    assert "new AudioContext" in start and "await" not in start


def test_drums_that_drive_can_start_louder():
    """2026-12-27: at 3 LU under a hard section the user called three pages weak, at 0 a bit too loud."""
    song = np.stack([tone([(b, b + 0.9, 45) for b in range(16)], 100, 9.6)] * 2)
    def level(**more):  # against the song: one gain turns everything on the page down together
        out, _ = preview.mix([drum_part.read(PART.format(idea="t", without="nothing"))], {"song": song * 3}, 10, **more)
        return 20 * np.log10(np.abs(out["drums:0"]).max() / np.abs(out["song"]).max())
    assert abs(level(under=14) - level(under=17) - 3) < 0.05 and level() == level(under=preview.UNDER)
