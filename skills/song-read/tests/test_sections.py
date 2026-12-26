"""Section proposal, the song.json schema and song.md, on synthetic songs."""
import copy
import json
import re

import jsonschema
import numpy as np
import pytest

from conftest import SR, make_track, write
from songread import songmd
from songread.sections import boundaries, propose
from songread.song import analyze, validate, write as write_song

BPM, T0 = 128, 0.25
BAR = 4 * 60 / BPM


@pytest.fixture(scope="module")
def changes_wav(tmp_path_factory):
    """32 bars at 128 BPM, bar 1 at 0.25 s: drums throughout except bars 17-24, a 55 Hz bass from bar 9."""
    drums = make_track(BPM, 32, kick=(0, 4, 8, 12), snare=(4, 12)).astype(np.float64)
    t = np.arange(len(drums)) / SR
    bar = np.floor((t - T0) / BAR) + 1                        # bar number of each sample
    drums[(bar >= 17) & (bar <= 24)] = 0.0
    bass = 0.25 * np.sin(2 * np.pi * 55 * t) * (bar >= 9)
    y = drums + bass
    return write(tmp_path_factory.mktemp("sec") / "changes.wav", (0.8 * y / np.abs(y).max()).astype(np.float32))


@pytest.fixture(scope="module")
def changes_song(changes_wav):
    return analyze(changes_wav, bpm=BPM, first_beat=T0)


def test_boundaries_found_within_one_bar(changes_song):
    starts = [s["start_bar"] for s in changes_song["sections"]][1:]
    for want in (9, 17, 25):                                   # bass in, drums out, drums back
        assert any(abs(b - want) <= 1 for b in starts), (want, starts)
    assert len(starts) <= 5


def test_sections_tile_the_song_and_carry_numbers(changes_song):
    secs = changes_song["sections"]
    assert secs[0]["start_s"] == 0.0 and abs(secs[-1]["end_s"] - changes_song["input"]["duration_s"]) < 1e-6
    assert all(a["end_s"] == b["start_s"] for a, b in zip(secs, secs[1:]))
    assert max(s["loudness_rel"] for s in secs) == 1.0
    gap = next(s for s in secs if s["start_bar"] in (16, 17, 18))
    assert gap["density"] < min(s["density"] for s in secs if s is not gap)   # no drums, fewest onsets
    assert gap["low_end"] > secs[0]["low_end"]                 # only the bass left
    assert all(s["vocal"] is None for s in secs)               # no stems, no vocal estimate
    assert changes_song["arc"]["peak_section"] in [s["index"] for s in secs]
    assert len(changes_song["arc"]["power"]) == len(changes_song["bars"])


def test_no_grid_uses_blocks(changes_song):
    doc = copy.deepcopy(changes_song)
    doc["grid"].update(downbeats=[], beats=[])
    b = boundaries(doc)
    assert b[0] == 0 and all(y - x >= 6 for x, y in zip(b, b[1:]))
    secs, arc = propose(doc)
    assert "blocks" in arc["summary"]


def test_schema_accepts_a_real_read(four_floor_song):
    validate(four_floor_song)
    assert {"sections", "arc"} <= set(four_floor_song)


@pytest.mark.parametrize("breakage", ["no_sections", "bad_sha", "bad_role", "loudness_over_one"])
def test_schema_refuses_a_broken_read(four_floor_song, breakage, tmp_path):
    doc = copy.deepcopy(four_floor_song)
    if breakage == "no_sections":
        del doc["sections"]
    elif breakage == "bad_sha":
        doc["input"]["sha256"] = "xyz"
    elif breakage == "bad_role":
        doc["sections"][0]["role"] = "banger"
    else:
        doc["sections"][0]["loudness_rel"] = 1.5
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)
    with pytest.raises(jsonschema.ValidationError):
        write_song(doc, tmp_path)                              # nothing invalid reaches disk
    assert not list(tmp_path.glob("song*"))


VOCAB = re.compile(r"\b(intro|groove|build|drop|peak|break|breath|outro|section|rising|falling|holding|quiet|fade)\b")


def _check_md(text):
    assert songmd.word_count(text) <= songmd.MAX_WORDS
    for line in text.splitlines():
        if VOCAB.search(line) and not line.startswith("- "):  # unknown lines carry the question, not a measurement
            assert re.search(r"\d", line), line


def test_song_md_is_short_and_every_word_has_its_number(changes_song, four_floor_song):
    for doc in (changes_song, four_floor_song):
        text = songmd.render(doc)
        _check_md(text)
        assert text.count("\n") >= len(doc["sections"]) + 3
        assert "Grid: 128.00 BPM" in text and "Arc:" in text


def test_song_md_stays_short_with_many_sections(changes_song):
    doc = copy.deepcopy(changes_song)
    s0 = doc["sections"][0]
    doc["sections"] = [dict(s0, index=k, repeats_section=k - 1 if k else None) for k in range(16)]
    _check_md(songmd.render(doc))


def test_song_md_written_beside_each_read(changes_song, tmp_path):
    p1 = write_song(changes_song, tmp_path)
    p2 = write_song(changes_song, tmp_path)
    assert (tmp_path / "song.md").exists() and (tmp_path / "song-2.md").exists()
    assert (tmp_path / "song.md").read_text() == songmd.render(json.loads(p1.read_text()))
    assert p2.name == "song-2.json"


# --- roles and brightness (2.1) -----------------------------------------------------------------------------------

def test_drums_out_gap_is_a_break(changes_song):
    gap = next(s for s in changes_song["sections"] if s["start_bar"] in (16, 17, 18))
    assert gap["role"] == "break", [(s["start_bar"], s["role"]) for s in changes_song["sections"]]


@pytest.fixture(scope="module")
def intro_song(tmp_path_factory):
    """24 bars at 128 BPM, bar 1 at 0.25 s: bars 1-4 at a tenth of the level (a quiet intro), bars 17-24 at 0.4 of
    the level with a 6 kHz+ hiss on top (a brighter part)."""
    from scipy.signal import butter, sosfilt
    y = make_track(BPM, 24, kick=(0, 4, 8, 12), snare=(4, 12)).astype(np.float64)
    t = np.arange(len(y)) / SR
    bar = np.floor((t - T0) / BAR) + 1
    y[bar <= 4] *= 0.1
    hiss = sosfilt(butter(4, 6000, btype="high", fs=SR, output="sos"), np.random.default_rng(1).standard_normal(len(y)))
    y[bar >= 17] = 0.4 * y[bar >= 17] + 0.03 * hiss[bar >= 17]
    path = write(tmp_path_factory.mktemp("intro") / "intro.wav", (0.8 * y / np.abs(y).max()).astype(np.float32))
    return analyze(path, bpm=BPM, first_beat=T0)


def _rows(doc, *bars):
    return [0] + [next(i for i, b in enumerate(doc["bars"]) if b["bar"] == bar) for bar in bars]


def test_loudest_first_section_with_a_quiet_intro_is_not_a_peak(intro_song):
    from songread.sections import describe
    secs = describe(intro_song, _rows(intro_song, 17))          # bars 0-16 (quiet intro inside), bars 17-24
    assert secs[0]["loudness_rel"] == 1.0
    assert secs[0]["role"] == "build", secs


def test_brighter_section_reads_higher(intro_song):
    from songread.sections import describe
    a, b = describe(intro_song, _rows(intro_song, 17))
    assert b["brightness"] - a["brightness"] >= 3.0, (a["brightness"], b["brightness"])   # dB


def test_song_md_asks_the_downbeat_question_when_flagged(changes_song):
    from songread.grid import downbeat_question
    doc = copy.deepcopy(changes_song)
    g = doc["grid"]
    assert g["downbeat_flagged"] is False and "Downbeat uncertain" not in songmd.render(doc)
    u = downbeat_question(g["bar1_s"], 1, g["beat_period"], "bar phase wins by 0.05 standard errors (< 0.3)")
    g["downbeat_flagged"], doc["unknowns"] = True, doc["unknowns"] + [u]
    text = songmd.render(doc)
    _check_md(text)
    grid = next(l for l in text.splitlines() if l.startswith("Grid:"))
    assert f"Downbeat uncertain: Is bar 1 at {g['bar1_s']:.2f} s or one beat later at {g['bar1_s'] + g['beat_period']:.2f} s" in grid
    assert text.count("Is bar 1 at") == 1


# --- schema, pickup bars, gated brightness (2.2) ------------------------------------------------------------------

@pytest.mark.parametrize("drop", ["clarity", "downbeat_margin", "downbeat_flagged", "check.verdict"])
def test_schema_requires_the_grid_verdicts(four_floor_song, drop):
    doc = copy.deepcopy(four_floor_song)
    if drop == "check.verdict":
        doc["grid"]["check"].pop("verdict")
    else:
        doc["grid"].pop(drop)
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_song_md_names_bars_before_bar_1_as_a_pickup(changes_song):
    doc = copy.deepcopy(changes_song)
    doc["sections"][0].update(start_bar=-2, end_bar=11, start_s=0.0)
    line = songmd.section_line(doc, doc["sections"][0])
    assert "pickup + bars 1–11" in line and "0:00–" in line and "-2" not in line, line
    doc["sections"][0].update(end_bar=0)
    assert "before bar 1" in songmd.section_line(doc, doc["sections"][0])


def test_brightness_is_null_where_the_high_band_is_near_silent(intro_song):
    from songread.sections import describe
    doc = copy.deepcopy(intro_song)
    rows = _rows(doc, 17)
    for r in doc["bars"][rows[1]:]:
        r["high_db"] = r["rms_db"] - 120.0                      # a high band far under every other bar's
    a, b = describe(doc, rows)
    assert b["brightness"] is None and a["brightness"] is not None
    assert "brightness –" in songmd.section_line(doc, dict(b, repeats_section=None))


# --- whole-bar guard, pickup in the arc (2.4) ----------------------------------------------------------------------

def phrase_unknowns(doc):
    return [u for u in doc["unknowns"] if u["what"].startswith("phrase start uncertain")]


def test_phrase_check_passes_when_changes_fall_on_bar_1s_phrase_lines(changes_wav):
    doc = analyze(changes_wav, bpm=BPM)                       # bar 1 found, not given
    assert abs(doc["grid"]["bar1_s"] - T0) < 0.02
    assert doc["grid"]["phrase_check"]["verdict"] == "ok" and not phrase_unknowns(doc)


def test_grid_one_whole_bar_off_is_flagged(changes_wav, monkeypatch):
    """The downbeat phase is right but bar 1 lands one bar late (the phrase phase is forced off by one bar): every
    check modulo one bar passes; the phrase check sees the changes on bars 8, 16, 24 and asks."""
    from songread import grid as gridmod
    monkeypatch.setattr(gridmod, "phrase_phase", lambda change, ph, meter, phrase=8: (1, []))
    doc = analyze(changes_wav, bpm=BPM)
    g = doc["grid"]
    assert abs(g["bar1_s"] - (T0 + BAR)) < 0.02 and g["check"]["verdict"] == "ok"
    assert g["phrase_check"]["verdict"] == "flagged" and g["phrase_check"]["offset_bars"] == -1
    (u,) = phrase_unknowns(doc)
    assert u["question"] == f"Does the first phrase start at bar 1 ({g['bar1_s']:.2f} s) or one bar earlier ({g['bar1_s'] - BAR:.2f} s)?"
    assert u["question"] in songmd.render(doc)


def test_phrase_check_asks_one_bar_later(changes_song):
    from songread.sections import phrase_check
    doc = copy.deepcopy(changes_song)
    for r in doc["bars"]:
        r["bar"] += 1                                          # the changes now sit on bars 10, 18, 26
    check, u = phrase_check(doc)
    assert check["verdict"] == "flagged" and check["offset_bars"] == 1
    assert u["question"] == f"Does the first phrase start at bar 1 ({T0:.2f} s) or one bar later ({T0 + BAR:.2f} s)?"


def test_given_bar_1_is_not_phrase_checked(changes_song):
    assert changes_song["grid"]["phrase_check"] is None and not phrase_unknowns(changes_song)


def test_arc_never_prints_negative_bars(changes_song):
    from songread.sections import arc
    doc = copy.deepcopy(changes_song)
    secs = copy.deepcopy(doc["sections"])
    peak = max(secs, key=lambda s: s["loudness_rel"])
    peak.update(start_bar=-3, end_bar=24, start_s=0.0, end_s=56.0)
    summary = arc(doc, secs)["summary"]
    assert "peak at 0:00–0:56 (pickup + bars 1–24)" in summary and "-3" not in summary, summary
    doc["sections"], doc["arc"] = secs, arc(doc, secs)
    assert not re.search(r"bars -\d", songmd.render(doc))
