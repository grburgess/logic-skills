"""Made-up songs with known steps. Pitched parts also come from logic-record's synth, which was made for something else."""
import json

import numpy as np
import pytest
from make_song import RATE, drums, kits, tone, toy_kit, write, write_midi

import make_synth
import song_map

KICK, SNARE = "x.....x.x.......|x..x......x.....", "....x.......x...|....x.......x..."
HAT = "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."
ROWS = {"kick": KICK * 4, "snare": SNARE * 4, "hat": HAT * 4}
LANE = {"kick": "low", "snare": "mid", "hat": "high"}
SECONDS = {90: 22.5, 128: 16}


def one(path, bpm=90, bars=8, drums=False, start=1, metre=(4, 4)):
    return song_map.build(bpm, metre, bars, [], [("p", path, start, drums)])["parts"][0]


def on(row):
    return {i for i, mark in enumerate("".join(row).replace("|", "")) if mark != "."}


@pytest.mark.parametrize("bpm,swing,late", [(90, 0, 0), (128, 0, 0), (90, 0.04, 0), (128, 0, 25)])
def test_drums_in_audio(tmp_path, bpm, swing, late):
    part = one(write(tmp_path / "d.wav", drums(ROWS, bpm, SECONDS[bpm], swing, late, wobble_ms=3)), bpm, drums=True)
    truth = set().union(*(on(row) for row in ROWS.values()))
    found = set().union(*(on(rows) for rows in part["lanes"].values()))
    assert len(found & truth) >= 0.9 * len(truth) and len(found - truth) <= 0.05 * len(found)
    for kind, lane in LANE.items():
        assert len(on(ROWS[kind]) & on(part["lanes"][lane])) >= 0.9 * len(on(ROWS[kind]))
    text = " ".join(part["notes"])
    assert ("swing about 58 %" in text or "swing about 57 %" in text or "swing about 59 %" in text) == bool(swing)
    assert ("late against the grid" in text) == bool(late)


@pytest.mark.parametrize("kind", ["kick", "snare"])
def test_a_hit_at_the_very_start_is_heard_like_any_other(kind):
    first, later = song_map.find_hits(drums({kind: "x...x..."}, 90, 3), RATE)
    assert first[0] < 0.004 and first[2] == later[2]


def test_midi_is_exact_and_can_start_later(tmp_path):
    notes = [(b * 4 + s, b * 4 + s + 0.2, 36) for b in range(4) for s in (0, 0.75, 2.5)]
    path = write_midi(tmp_path / "b.mid", notes)
    assert one(path)["lanes"] == {"notes": ["X..X......X....." .replace("X", "x")] * 4 + ["." * 16] * 4}
    assert one(path, start=5)["lanes"]["notes"][3:5] == ["." * 16, "x..x......x....."]


def test_midi_drums_are_named(tmp_path):
    path = write_midi(tmp_path / "d.mid", [(b, b + 0.2, (36, 38)[b % 2]) for b in range(32)])
    assert set(one(path, drums=True)["lanes"]) == {"kick", "snare"}


def test_triplets(tmp_path):
    part = one(write_midi(tmp_path / "t.mid", [(i / 3, i / 3 + 0.2, 40) for i in range(96) if i % 3 != 1]))
    assert part["steps"] == 12 and part["lanes"]["notes"][0] == "x.xx.xx.xx.x"


def test_held_chords_are_one_note_a_bar_and_a_pad_is_not_called_out_of_time(tmp_path):
    chords = [(b * 4, b * 4 + 3.9, p) for b in range(8) for p in (57, 60, 64)]
    assert one(write(tmp_path / "c.wav", tone(chords, 90, 22.5, 0.06)))["lanes"]["notes"] == ["x" + "." * 15] * 8
    t = np.arange(int(22.5 * RATE)) / RATE
    pad = sum(np.sin(2 * np.pi * f * t) for f in (220, 220.7, 261.6, 260.6, 329.6)) * 0.03 * np.minimum(1, t / 3)
    part = one(write(tmp_path / "p.wav", pad))
    assert not any("DOES NOT FIT" in n for n in part["notes"]) and len(on(part["lanes"].get("notes", []))) <= 2


@pytest.mark.parametrize("kind", [{"shape": "saw"}, {"shape": "square", "detune": 8, "cutoff": 900}, {"shape": "saw", "vibrato": 15, "attack": 0.02}])
def test_notes_of_a_synth_made_for_another_test(tmp_path, kind):
    notes = make_synth.part(step=0.75, length=0.6)
    part = one(make_synth.write(tmp_path / "s.wav", make_synth.play(notes, 90, **kind)))
    truth, found = {round(a * 4) for a, _, _ in notes}, on(part["lanes"]["notes"])
    assert len(found & truth) >= 0.95 * len(truth) and len(found - truth) <= 0.05 * len(found)


def test_soft_attacks_are_called_a_guess(tmp_path):
    notes = [(b * 2, b * 2 + 1.9, (57, 60, 64, 62)[b % 4]) for b in range(16)]
    slow = make_synth.play(notes, 90, attack=0.25, release=0.2, cutoff=900)
    said = lambda x: any("SOFT ATTACKS" in n for n in one(make_synth.write(tmp_path / "s.wav", x))["notes"])
    assert said(slow) and not said(make_synth.play(notes, 90))


@pytest.mark.parametrize("bpm", [87, 93, 101])
def test_the_wrong_tempo_is_said_not_mapped(tmp_path, bpm):
    part = one(write(tmp_path / "d.wav", drums(ROWS, 90, 22.5)), bpm, drums=True)
    assert part["lanes"] == {} and "DOES NOT FIT" in part["notes"][0]


def test_silence_other_lengths_and_no_overwriting(tmp_path):
    a = write(tmp_path / "a.wav", drums(ROWS, 90, 22.5))
    b = write(tmp_path / "b.wav", np.zeros(RATE * 5))
    ask = ["--bpm", "90", "--bars", "8", "--sections", "verse:1-4,chorus:5-8", "--part", f"b={b}", "--drums", f"a={a}", "--out", str(tmp_path / "o")]
    song_map.main(ask)
    text = (tmp_path / "o/song-map.md").read_text()
    assert "differ in length" in text and "No clear attacks" in text and "chorus 5-8" in text
    with pytest.raises(SystemExit, match="already there"):
        song_map.main(ask)


def test_out_of_phase_stereo_is_still_heard(tmp_path):
    x = drums(ROWS, 90, 22.5)
    assert len(on(one(write(tmp_path / "w.wav", np.stack([x, -x])), drums=True)["lanes"]["low"])) == len(on(ROWS["kick"]))


def test_midi_drums_are_named_by_their_kit_or_stay_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(kits, "load", lambda name: toy_kit(tmp_path / "kit", name, acoustic=True))
    path = write_midi(tmp_path / "d.mid", [(b * 4 + i, b * 4 + i + 0.2, p) for b in range(4) for i, p in enumerate((36, 53, 47, 56))])
    ask = ["--bpm", "90", "--bars", "4", "--drums", f"beat={path}"]
    lanes = lambda out, *more: set(json.loads((song_map.main([*ask, *more, "--out", str(tmp_path / out)]) or tmp_path / out / "song-map.json").read_text())["parts"][0]["lanes"])
    assert lanes("a") == {"kick", "note 53", "note 47", "note 56"}
    assert lanes("b", "--kit", "beat=motown") == {"kick", "ride_bell", "tom_mid", "cowbell"}


def test_a_part_that_is_not_shown_is_not_called_silent(tmp_path):
    loose = write(tmp_path / "d.wav", drums(ROWS, 81, 22.5))
    bass = write_midi(tmp_path / "b.mid", [(b * 4, b * 4 + 0.2, 36) for b in range(4)])
    text = song_map.as_text(song_map.build(90, (4, 4), 8, [], [("bass", bass, 1, False), ("loop", loose, 1, True)]))
    assert "whole bars: 5-8" in text and "Not counted, because nothing of it is shown above: loop" in text


@pytest.mark.parametrize("percent", [70, 72, 75])
def test_a_strong_swing_is_not_a_wrong_tempo(tmp_path, percent):
    late = percent / 200 - 0.25
    row = [i / 4 + (late if i % 2 else 0) for i in range(128)]
    part = one(write_midi(tmp_path / "h.mid", [(b, b + 0.1, 42) for b in row]), drums=True)
    assert part["lanes"]["hat"] == ["x" * 16] * 8 and any(f"swing about {percent}" in n for n in part["notes"])
    audio = one(write(tmp_path / "h.wav", drums({"hat": "x" * 128, "kick": "x......." * 16}, 90, 22.5, late)), drums=True)
    assert len(on(audio["lanes"]["high"])) >= 120


def test_a_few_triplets_are_still_triplets(tmp_path):
    part = one(write_midi(tmp_path / "t.mid", [(b * 4 + i / 3, b * 4 + i / 3 + 0.1, 40) for b in range(3) for i in (1, 2)]))
    assert part["steps"] == 12 and part["lanes"]["notes"][:4] == [".xx........."] * 3 + ["." * 12]


def test_notes_after_the_last_bar_and_between_the_steps_are_said(tmp_path):
    notes = [(b, b + 0.2, 40) for b in range(32)]
    assert any("16 of 32 come after bar 4" in n for n in one(write_midi(tmp_path / "a.mid", notes), bars=4)["notes"])
    assert one(write_midi(tmp_path / "b.mid", notes))["notes"] == []
    fill = write_midi(tmp_path / "c.mid", notes + [(28 + i / 3, 28.1 + i / 3, 41) for i in (1, 2)])
    assert any("2 of 34 notes lie between" in n for n in one(fill)["notes"])


def test_pitch_ranges_are_explained_and_audio_takes_no_start_bar(tmp_path):
    loop = write(tmp_path / "d.wav", drums(ROWS, 90, 22.5))
    assert "pitch ranges, not drums" in song_map.as_text(song_map.build(90, (4, 4), 8, [], [("loop", loop, 1, True)]))
    with pytest.raises(SystemExit, match="only for MIDI"):
        song_map.main(["--bpm", "90", "--bars", "8", "--drums", f"loop={loop}@5", "--out", str(tmp_path / "o")])


@pytest.mark.parametrize("percent", [58, 62, 64])
def test_swung_notes_are_not_called_between_the_steps(tmp_path, percent):
    late = percent / 200 - 0.25
    part = one(write_midi(tmp_path / "h.mid", [(i / 4 + (late if i % 2 else 0), i / 4 + 0.2, 42) for i in range(128)]), drums=True)
    assert part["lanes"]["hat"] == ["x" * 16] * 8 and not any("between" in n for n in part["notes"])


def test_a_slightly_wrong_tempo_is_not_mapped_without_a_word(tmp_path):
    part = one(write_midi(tmp_path / "e.mid", [(i / 2 * 1.003, i / 2 * 1.003 + 0.2, 42) for i in range(128)]), bars=17, drums=True)
    assert any(word in " ".join(part["notes"]) for word in ("slightly off", "DOES NOT FIT", "lie between"))


def test_an_empty_bar_in_front_of_a_midi_file_is_taken_off(tmp_path):
    """Logic 13 put one in front of exports of several regions, 2026-12-27: "@0" puts them back."""
    path = write_midi(tmp_path / "b.mid", [(b * 4 + s, b * 4 + s + 0.2, 36) for b in range(1, 5) for s in (0, 2.5)])
    song_map.main(["--bpm", "90", "--bars", "8", "--part", f"b={path}@0", "--out", str(tmp_path / "o")])
    assert json.loads((tmp_path / "o/song-map.json").read_text())["parts"][0]["lanes"]["notes"] == ["x.........x....."] * 4 + ["." * 16] * 4
