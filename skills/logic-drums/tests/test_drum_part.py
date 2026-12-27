"""The MIDI is read back by logic-record's reader, which knows nothing of this writer. Wrong parts write nothing."""
import json

import numpy as np
import pytest
from make_song import kits, steps, toy_kit
from synth_check import read_midi

import drum_part

TOP = "idea: test\nbpm: 120\nmetre: {metre}\nbars: {bars}\ntrack m = toy\ntrack d = toy drummer\n"


@pytest.fixture(autouse=True)
def toy(tmp_path, monkeypatch):
    monkeypatch.setattr(kits, "load", lambda name: toy_kit(tmp_path / "kit", name, "drummer" in name))


def written(tmp_path, text, bars=4, metre="4/4"):
    (tmp_path / "part.txt").write_text(TOP.format(bars=bars, metre=metre) + text)
    drum_part.main([str(tmp_path / "part.txt"), "--out", str(tmp_path / "out")])
    return {p.stem.split(" - ")[1]: p for p in (tmp_path / "out").iterdir()}


def beats(path, pitch):
    return [round(a, 3) for a, _, p, _ in read_midi(path)[0] if p == pitch]


FILLER = "\nd.snare ~X...............\n"


def test_steps_notes_loudness_and_metre(tmp_path):
    row = "x..x..X.g.......|x.s............."
    files = written(tmp_path, f"[a] 2 bars, 16 steps\nm.kick {row}{FILLER}play\n1-4 a\n")
    notes, _, bar_beats = read_midi(files["m"])
    assert [round(n[0], 3) for n in notes] == steps(row) + [b + 8 for b in steps(row)]
    assert [n[3] for n in notes][:6] == [90, 90, 118, 30, 90, 60] and {n[2] for n in notes} == {36} and bar_beats == 4
    assert b"\xff\x51" not in files["m"].read_bytes()  # a tempo in the file would ask Logic to change the project's


def test_swing_moves_only_the_off_sixteenths_of_its_lane(tmp_path):
    files = written(tmp_path, f"swing m.hat 60\n[a] 1 bar, 16 steps\nm.hat xxxxxxxxxxxxxxxx\nm.kick xxxx............{FILLER}play\n1-4 a\n")
    assert beats(files["m"], 42)[:4] == [0, 0.3, 0.5, 0.8]
    assert beats(files["m"], 36)[:4] == [0, 0.25, 0.5, 0.75]


def test_late_early_and_never_before_bar_one(tmp_path):
    files = written(tmp_path, f"late m.hat 25\nlate m.kick -10\n[a] 1 bar, 16 steps\nm.hat x...x...x...x...\nm.kick x...x...........{FILLER}play\n1-4 a\n")
    assert beats(files["m"], 42)[:2] == [0.05, 1.05] and beats(files["m"], 36)[:3] == [0, 0.98, 3.98]


def test_a_row_of_its_own_length_runs_on_over_the_bar(tmp_path):
    files = written(tmp_path, f"[a] 1 bar, 16 steps\nm.hat ~x....{FILLER}play\n1-4 a\n")
    assert beats(files["m"], 42) == [i * 5 / 4 for i in range(13)]


def test_fill_replaces_and_plus_adds(tmp_path):
    text = f"[a] 1 bar, 16 steps\nm.kick x...............{FILLER}[fill] 1 bar, 12 steps\nm.snare ......xxxxxX\n[hit] 1 bar, 4 steps\nm.crash X...\n"
    files = written(tmp_path, text + "play\n1-4 a\n2 fill\n3 +hit\n")
    assert beats(files["m"], 36) == [0, 8, 12] and beats(files["m"], 49) == [8]
    assert beats(files["m"], 38) == [round(4 + i / 3, 3) for i in range(6, 12)]


def test_seven_eight(tmp_path):
    files = written(tmp_path, "[a] 1 bar, 14 steps\nm.kick x.....x.......\nd.snare ....X.........\nplay\n1-4 a\n", metre="7/8")
    assert beats(files["m"], 36) == [0, 1.5, 3.5, 5, 7, 8.5, 10.5, 12] and read_midi(files["m"])[2] == 3.5


def test_vary_differs_between_bars_but_not_between_runs(tmp_path):
    text = f"vary m.hat 8\n[a] 1 bar, 16 steps\nm.hat gggggggggggggggg{FILLER}play\n1-4 a\n"
    first = [n[3] for n in read_midi(written(tmp_path, text)["m"])[0]]
    assert first[:16] != first[16:32] and all(22 <= v <= 38 for v in first)
    (tmp_path / "again").mkdir()
    assert first == [n[3] for n in read_midi(written(tmp_path / "again", text)["m"])[0]]


ROW = "[a] 1 bar, 16 steps\nm.kick x...............\nd.snare ....X...........\n"
BAD = {
    "m has no lane|has no lane 'gong'": ROW + "m.gong x...............\nplay\n1-4 a\n",
    "no track 'z'": ROW + "z.kick x...............\nplay\n1-4 a\n",
    "15 steps, the pattern needs 16": "[a] 1 bar, 16 steps\nm.kick x..............\nplay\n1-4 a\n",
    "not inside the song's bars 1-4": ROW + "play\n1-5 a\n",
    "one of: a": ROW + "play\n1-4 b\n",
    "a row uses": "[a] 1 bar, 16 steps\nm.kick x...o...........\nplay\n1-4 a\n",
    "one drummer cannot play crash . ride . snare": ROW + "d.crash ....x...........\nd.ride ....x...........\nplay\n1-4 a\n",
    "one drummer cannot play hat . hat_open": ROW + "d.hat x...............\nd.hat_open x...............\nplay\n1-4 a\n",
    "swing moves sixteenths": "swing m 60\n[a] 1 bar, 12 steps\nm.kick x.x.........\nd.snare ...X........\nplay\n1-4 a\n",
    "from 50 to 75": "swing m 80\n" + ROW + "play\n1-4 a\n",
    "track 'd' plays nothing": "[a] 1 bar, 16 steps\nm.kick x...............\nplay\n1-4 a\n",
    "has no play": ROW,
    "'track x' belongs above": ROW + "track x = toy\nplay\n1-4 a\n",
    "'track m' is there twice": "track m = other\n" + ROW + "play\n1-4 a\n",
    "'bars' is there twice": ROW + "play\n1-4 a\nbars: 2\n",
    "'swing m' is there twice": "swing m 54\nswing m 56\n" + ROW + "play\n1-4 a\n",
    "15 steps do not fit a bar of 4/4": "[a] 1 bar, 15 steps\nm.kick x..............\nplay\n1-4 a\n",
    "m.kick is there twice in this pattern": ROW + "m.kick ....x...........\nplay\n1-4 a\n",
    "'track M' is there twice": "track M = other\n" + ROW + "play\n1-4 a\n",
    "not understood": "please add drums\n" + ROW + "play\n1-4 a\n",
}


@pytest.mark.parametrize("why", BAD)
def test_wrong_parts_are_refused_and_write_nothing(tmp_path, why):
    with pytest.raises(SystemExit, match=why):
        written(tmp_path, BAD[why])
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("metre", ["0/4", "300/4", "4", "4/5"])
def test_impossible_metres_are_refused(tmp_path, metre):
    with pytest.raises(SystemExit, match="metre must look like"):
        written(tmp_path, ROW + "play\n1-4 a\n", metre=metre)
    assert not (tmp_path / "out").exists()


def test_a_machine_may_play_what_a_drummer_cannot(tmp_path):
    written(tmp_path, f"[a] 1 bar, 16 steps\nm.hat x...............\nm.hat_open x...............\nm.snare x...............\nm.clap x...............{FILLER}play\n1-4 a\n")


def test_nothing_is_overwritten(tmp_path):
    written(tmp_path, ROW + "play\n1-4 a\n")
    with pytest.raises(SystemExit, match="already there"):
        written(tmp_path, ROW + "play\n1-2 a\n")


def test_meeting_the_other_parts_is_counted(tmp_path):
    song = {"bars": 4, "bpm": 120, "metre": [4, 4], "parts": [
        {"name": "bass", "steps": 16, "lanes": {"notes": ["x.....x........."] * 2 + ["." * 16] * 2}}]}
    (tmp_path / "part.txt").write_text(TOP.format(bars=4, metre="4/4") + "[a] 1 bar, 16 steps\nm.kick x...x...........\nd.snare ....X...........\nplay\n1-4 a\n")
    lines = "\n".join(drum_part.report(drum_part.read((tmp_path / "part.txt").read_text()), json.loads(json.dumps(song))))
    assert "2 of 4 kick hits, 0 of 2 snare hits" in lines  # bars 1-2 only: the bass rests in 3 and 4
    song["bpm"] = 121
    with pytest.raises(SystemExit, match="the part says otherwise"):
        drum_part.report(drum_part.read((tmp_path / "part.txt").read_text()), song)


def test_triplets_do_not_meet_sixteenths(tmp_path):
    song = {"bars": 4, "bpm": 120, "metre": [4, 4], "parts": [{"name": "bass", "steps": 12, "lanes": {"notes": ["x" * 12] * 4}}]}
    part = drum_part.read(TOP.format(bars=4, metre="4/4") + "[a] 1 bar, 16 steps\nm.kick x...x.x......x..\nd.snare ....X...........\nplay\n1-4 a\n")
    assert "8 of 16 kick hits" in "\n".join(drum_part.report(part, song))


def test_a_number_sign_a_tab_and_half_bars(tmp_path):
    text = TOP.format(bars=4, metre="4/4").replace("idea: test", "idea: Riff in F #2") + "sound m.kick: tune to F #1, drive 4\n" + ROW + "play\n1-4 a\n"
    part = drum_part.read(text.replace("m.kick x", "m.kick\tx") + "# a remark\n")
    assert part.idea == "Riff in F #2" and part.sounds == [("m.kick", "tune to F #1, drive 4")] and len(part.hits["m"]) == 4
    with pytest.raises(SystemExit, match="whole number"):
        drum_part.read(text.replace("bars: 4", "bars: 4.9"))


def test_every_track_gets_its_own_file(tmp_path):
    files = written(tmp_path, ROW + "play\n1-4 a\n")
    assert set(files) == {"m", "d"}


def test_a_part_that_enters_late_keeps_its_empty_bars(tmp_path):
    """Logic drops empty time at the start of a file: live 2026-12-27, a part for bar 53 landed at bar 1."""
    files = written(tmp_path, f"[a] 1 bar, 16 steps\nm.kick X...............{FILLER}play\n3-4 a\n")
    data = files["m"].read_bytes()
    assert beats(files["m"], 36) == [8, 12]
    assert data.index(b"\x00\xb0\x03\x00") < data.index(b"\x90")  # a silent controller at bar 1, before the first note


def off(path, pitch, steps=4):
    """ms from the nearest step, at 120 bpm (a quarter note is 500 ms)."""
    return [round((a - round(a * steps) / steps) * 500, 1) for a, _, p, _ in read_midi(path)[0] if p == pitch]


def test_loose_moves_every_hit_a_little_and_the_same_way_each_run(tmp_path):
    """The user, 2026-12-27: "too much on the grid with no human fill"."""
    text = f"loose m 8\n[a] 1 bar, 16 steps\nm.hat xxxxxxxxxxxxxxxx\nm.kick x...x...x...x...{FILLER}play\n1-4 a\n"
    files = written(tmp_path, text)
    hat, kick = off(files["m"], 42), off(files["m"], 36)
    assert all(abs(v) <= 16.5 for v in hat) and 4 < np.std(hat) < 12 and len(set(hat)) > 30
    assert hat[4:64:4] != kick[1:]  # hand and foot do not move together
    assert set(off(files["d"], 38)) == {0.0}  # the other track stays a machine
    (tmp_path / "again").mkdir()
    assert files["m"].read_bytes() == written(tmp_path / "again", text)["m"].read_bytes()


def test_timing_rushes_a_fill_and_leaves_the_rest_alone(tmp_path):
    text = ("[a] 1 bar, 16 steps\nm.kick x...x...x...x...\nd.snare ....x.......x...\n"
            "[fill] 1 bar, 16 steps\ntiming 0 -10 -20 0\nm.kick x.x.x.x.x.x.x.x.\nd.snare ....x.......x...\nplay\n1-4 a\n2 fill\n")
    kick = off(written(tmp_path, text)["m"], 36)
    assert kick[:4] == [0] * 4 and kick[4:12] == pytest.approx([0, -5, -10, -15, -20, -10, 0, 0], abs=0.4) and kick[12:] == [0] * 8


@pytest.mark.parametrize("line, said", [("timing 0 5 5", "4 numbers"), ("timing 0 0 0 90", "from -40 to 40"), ("timing 0 0 a 0", "must be a number")])
def test_wrong_timing_writes_nothing(tmp_path, line, said):
    with pytest.raises(SystemExit, match=said):
        written(tmp_path, f"[a] 1 bar, 16 steps\n{line}\nm.kick x...x...x...x...{FILLER}play\n1-4 a\n")
    assert not (tmp_path / "out").exists()
